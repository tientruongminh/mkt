"""Run M12 independently and submit discoveries through M3."""

from __future__ import annotations

from collections.abc import Callable
from hashlib import sha256

from mi.collector import researcher, watchlist, history
from mi.core.models import utcnow
from mi.core.status import DocStatus
from mi.coverage.gaps import collector_gaps, record_search
from mi.intake import intake

CALLS = ["watchlist.load_watchlist", "researcher.search", "intake.submit"]
_REFRESHABLE = {DocStatus.ACCEPTED, DocStatus.HELD, DocStatus.REJECTED,
                DocStatus.NOT_ACCESSIBLE, DocStatus.MAPPED, DocStatus.VERIFIED, DocStatus.PUBLISHED}


def _scope(row):
    return tuple(row.get(key) for key in ("company_id", "report_type", "period"))


def _attempt(ctx, scope, sources, searched_at):
    company, kind, period = scope
    key = sha256(":".join(scope).encode()).hexdigest()[:20]
    record_search(ctx, {"id": f"{ctx.run_id}:{key}", "run_id": ctx.run_id,
                        "searched_at": searched_at, "company_id": company,
                        "report_type": kind, "period": period, "sources": sources})


def _submit_links(ctx, links):
    submitted, results = 0, {}
    fields = ("url", "title", "company_id", "report_type", "period", "language", "source_id", "discovery_url")
    for item in links:
        if not isinstance(item, dict) or not isinstance(item.get("url"), str):
            ctx.log.record("collector", ctx.run_id, "invalid_link", "missing URL")
            continue
        if any(item.get(key) is not None and not isinstance(item[key], str) for key in fields):
            ctx.log.record("collector", ctx.run_id, "invalid_link", "expected public text fields")
            continue
        try:
            url = intake.normalise_url(item["url"])
        except ValueError as exc:
            ctx.log.record("collector", ctx.run_id, "invalid_link", str(exc))
            continue
        if url in results:
            continue
        claims = {key: item[key] for key in fields if item.get(key)}
        doc = intake.submit(ctx, item["url"], how_found=f"collector:{ctx.run_id}",
                            submitted_by="collector", claimed=claims)
        if doc.how_found == f"collector:{ctx.run_id}":
            submitted += 1
        elif doc.status in _REFRESHABLE and not doc.claimed.get("original_path"):
            ctx.store.put_record("retrieval_refresh", doc.id, {"status": doc.status.value})
            ctx.store.set_status(doc.id, DocStatus.QUEUED)
        results[url] = claims | {"document_id": doc.id}
    return submitted, results


def backfill_pdf_dates(ctx):
    """Dates for PDFs read before PDF dates were kept (page 1-2 text, metadata, Last-Modified).

    At most published_dates.pdf_backfill_limit files per run; each file is tried once.
    """
    options = ctx.settings.get("collector", {}).get("published_dates", {})
    cap = max(0, int(options.get("pdf_backfill_limit", 20)))
    if options.get("enabled", True) is False or not cap:
        return 0
    import pymupdf
    from mi.collector.published import from_http_header, record
    from mi.extraction.text_extract import pdf_date

    tried = found = 0
    for doc in ctx.store.all_documents():
        if tried >= cap:
            break
        if not doc.url or doc.is_internal or not doc.file_version_id:
            continue
        version = ctx.store.get_record("file_versions", doc.file_version_id) or {}
        row = ctx.store.get_record("source_history", doc.url) or {}
        meta = row.get("metadata") or {}
        if (version.get("mime_type") != "application/pdf" or meta.get("pdf_date_checked")
                or (row.get("published_at") and meta.get("published_source", "page") in {"page", "url", "pdf_text"})):
            continue
        tried += 1
        try:
            with pymupdf.open(stream=ctx.objects.get(version["object_key"]), filetype="pdf") as pdf:
                date = pdf_date(pdf)
        except Exception:                # unreadable original: keep the link without a date
            date = None
        date = date or from_http_header(version.get("http_last_modified"))
        found += record(ctx, doc.url, date)
        row = ctx.store.get_record("source_history", doc.url) or history.observe(ctx, {"url": doc.url})
        ctx.store.put_record("source_history", doc.url, dict(
            row, metadata=dict(row.get("metadata") or {}, pdf_date_checked=utcnow().isoformat())))
    if tried:
        print(f"  collection  PDFDATE  checked={tried} dated={found}", flush=True)
    return found


def run_collector(ctx, limit=None, *, on_link: Callable[[str], None] | None = None,
                  on_search: Callable[[dict], None] | None = None) -> int:
    if ctx.dry_run:
        ctx.log.record("collector", f"run-{ctx.run_id}", "dry_run_pass", "skeleton: collector not run")
        return 0
    watch = watchlist.load_watchlist(ctx)
    gaps = [{key: row[key] for key in ("company_id", "report_type", "period", "required_sources", "reason")
             if key in row} for row in collector_gaps(ctx) if not row.get("is_internal")]
    scopes = {}
    for row in watch["expected_reports"] + gaps:
        scope = _scope(row)
        if all(isinstance(x, str) and x for x in scope):
            scopes.setdefault(scope, set()).update(row["required_sources"])
    searched_at = utcnow()
    backfill_pdf_dates(ctx)
    try:
        response = researcher.search(ctx, watch, gaps, limit or ctx.settings.get("collector", {}).get("max_documents", 3))
    except Exception as exc:
        for scope, sources in scopes.items():
            _attempt(ctx, scope, [{"id": source, "outcome": "error", "error": str(exc)}
                                  for source in sorted(sources)], searched_at)
        ctx.log.record("collector", ctx.run_id, "search_error", str(exc), watchlist=watch, gaps=gaps)
        raise
    with ctx.store.transaction():
        revisits = history.due(ctx)
        submitted, links = _submit_links(ctx, response["links"] + revisits)
        response["stats"]["rechecks"] = len(revisits)
        print(f"  collection  RECHECK  scheduled={len(revisits)}", flush=True)
        registry = {source["id"] for source in watch["sources"]}
        attempts = {scope: {source: {"id": source, "outcome": "unverified"} for source in sources}
                    for scope, sources in scopes.items()}
        for item in response.get("attempts", []):
            if not isinstance(item, dict) or not all(isinstance(x, str) and x for x in _scope(item)):
                continue
            scope = _scope(item)
            provided = item.get("sources", [])
            if not isinstance(provided, list):
                continue
            for source in provided:
                source_id = source.get("id") if isinstance(source, dict) else None
                if not isinstance(source_id, str) or source_id not in registry | scopes.get(scope, set()):
                    continue
                outcome = source.get("outcome")
                # The research response alone cannot establish a negative search result.
                reported_error = source.get("error")
                attempts.setdefault(scope, {})[source_id] = {
                    "id": source_id, "outcome": outcome if outcome in ("error", "not_accessible") else "unverified",
                    "reported_outcome": outcome if isinstance(outcome, str) else None,
                    "error": reported_error if isinstance(reported_error, str) else None,
                }
        for url, item in links.items():
            scope, source = _scope(item), item.get("source_id")
            if all(scope) and source in registry | scopes.get(scope, set()):
                attempts.setdefault(scope, {})[source] = {
                    "id": source, "outcome": "found", "url": url, "document_id": item["document_id"],
                }
        for scope, sources in attempts.items():
            _attempt(ctx, scope, [sources[key] for key in sorted(sources)], searched_at)
        ctx.log.record("collector", ctx.run_id, "search_complete", "publisher search processed",
                       searched_at=searched_at.isoformat(), watchlist=watch, gaps=gaps,
                       pages=response["pages"], stats=response["stats"], discovered=list(links.values()),
                       submitted=submitted)
    if on_search is not None:
        on_search(response["stats"])
    if on_link is not None:
        for url in links:
            on_link(url)
    return submitted
