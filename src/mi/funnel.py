"""Per-run funnel: how many links, documents, figures and insights each step kept, and the top reasons why not.

Read-only over the records a run already writes; `record` stores the result in collection run_funnel.

    python -m mi.funnel --state-dir S [--run-id ID] [--write]
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from mi.core.models import utcnow

AUTO_REVIEWER = "auto-review-v1"


def _top(counter: Counter, limit: int) -> list[list]:
    return [[reason, count] for reason, count in counter.most_common(limit)]


def _stage(store, run_id, name):
    return (store.get_record("stage_results", f"{run_id}:{name}") or {}).get("moved") or {}


def _links(store, run_id, decisions, limit):
    search = next((d for d in decisions if d.get("stage") == "collector" and d.get("item_id") == run_id
                   and d.get("action") == "search_complete"), None)
    detail = (search or {}).get("detail") or {}
    by_source = {}
    for page in detail.get("pages") or []:
        url = str(page.get("url") or "")
        source = page.get("source") or ("web_search" if url.startswith("web_search:") else "pages")
        row = by_source.setdefault(source, {"pages": 0, "links": 0, "errors": 0})
        row["pages"] += 1
        row["links"] += int(page.get("links_found") or 0)
        row["errors"] += page.get("outcome") == "error"
    queries = [q for q in store.records("web_search_queries") if q.get("run_id") == run_id]
    errors = Counter(d.get("reason") for d in decisions if d.get("stage") == "collector"
                     and d.get("item_id") == run_id and d.get("action") in {"search_error", "invalid_link"})
    return {**(detail.get("stats") or {}), "by_source": by_source,
            "web_search": {"queries": len(queries), "cached": sum(bool(q.get("cached")) for q in queries),
                           "errors": sum(q.get("outcome") == "error" for q in queries),
                           "links": sum(int(q.get("links_found") or 0) for q in queries)},
            "selected": len(detail.get("discovered") or []), "submitted": detail.get("submitted", 0),
            "search_ran": search is not None, "top_errors": _top(errors, limit)}


def build(store, run_id: str, *, limit: int = 5) -> dict:
    """Funnel of one run from stored records; never writes."""
    run = store.get_record("runs", run_id) or {}
    start, end = str(run.get("started_at") or ""), str(run.get("finished_at") or "")
    if start and not end:
        # A run that never finished ends where the next run started; the current run has no end yet.
        later = sorted(str(r.get("started_at")) for r in store.records("runs") if str(r.get("started_at")) > start)
        end = later[0] if later else ""

    def during(stamp):
        stamp = str(stamp or "")
        return bool(stamp and start) and stamp >= start and (not end or stamp <= end)

    decisions = store.records("decisions")
    checkpoints = [row for row in store.records("checkpoints") if row.get("run_id") == run_id]
    docs = {doc.id: doc for doc in store.all_documents()}
    touched = lambda stage: [docs[r["document_id"]] for r in checkpoints
                             if r.get("stage") == stage and r.get("document_id") in docs]

    failures = Counter()
    for doc in touched("retrieval"):
        result = store.get_record("retrieval_results", doc.id) or {}
        if result.get("outcome") == "not_accessible":
            failures[str(result.get("error") or "unknown").split(":")[0]] += 1
    retrieval = _stage(store, run_id, "retrieval")

    validated = touched("validation")
    reasons = {outcome: Counter() for outcome in ("accept", "hold", "reject")}
    validation = Counter()
    for doc in validated:
        outcome = doc.validation.value if doc.validation else None
        if outcome in reasons:
            validation[outcome] += 1
            reasons[outcome].update(doc.reason_codes or ["none"])

    stats = [row for row in store.records("mapping_stats") if row.get("run_id") == run_id]
    verified = {doc.id: doc.file_version_id for doc in touched("verify")}
    checks = {row.get("candidate_id"): row for row in store.records("verification_decisions")}
    outcomes, figure_reasons = Counter(), Counter()
    for row in store.records("figure_decisions"):
        if verified.get(row.get("document_id")) != row.get("file_version_id"):
            continue
        check = checks.get(row.get("id")) or {}
        outcomes[(check.get("checks") or {}).get("outcome") or row.get("decision") or "unknown"] += 1
        figure_reasons.update(check.get("reasons") or [])

    batches = [row for row in store.records("research_insight_runs") if during(row.get("finished_at"))]
    insight_reasons = Counter()
    for row in batches:
        insight_reasons.update(row.get("rejected_reasons") or {})
    errors = [row for row in store.records("research_insight_errors") if during(row.get("attempted_at"))]
    auto_insights = sum(row.get("approval_mode") == "automatic" and during(row.get("reviewed_at"))
                        for row in store.records("research_insights"))
    auto_figures = sum(d.get("stage") == "verify" and d.get("action") == "approved"
                       and str(d.get("actor") or "").endswith(AUTO_REVIEWER) and during(d.get("at"))
                       for d in decisions)
    return {
        "run_id": run_id, "computed_at": utcnow().isoformat(), "job": run.get("job"),
        "links": _links(store, run_id, decisions, limit),
        "retrieval": {"fetched": retrieval.get("fetched", 0), "not_accessible": retrieval.get("not_accessible", 0),
                      "duplicate": retrieval.get("rejected", 0), "top_errors": _top(failures, limit)},
        "validation": {**{outcome: validation[outcome] for outcome in reasons},
                       "top_reasons": {outcome: _top(counter, limit) for outcome, counter in reasons.items()
                                       if counter}},
        "mapping": {"documents": len(stats), "chunks_matched": sum(int(r.get("matched") or 0) for r in stats),
                    "chunks_sent": sum(int(r.get("sent") or 0) for r in stats)},
        "figures": {"candidate": outcomes.get("Candidate", 0), "review": outcomes.get("Review", 0),
                    "exclude": outcomes.get("Exclude", 0), "top_reasons": _top(figure_reasons, limit)},
        "insights": {"batches": len(batches), "created": sum(len(r.get("ids") or []) for r in batches),
                     "rejected": sum(int(r.get("rejected") or 0) for r in batches), "failed": len(errors),
                     "top_reasons": _top(insight_reasons, limit)},
        "auto_approved": {"figures": auto_figures, "insights": auto_insights},
    }


def line(funnel: dict) -> str:
    links, v, f, i = funnel["links"], funnel["validation"], funnel["figures"], funnel["insights"]
    return (f"  {'funnel':<11} {'DONE':<8} links={links.get('observed', 0)} selected={links['selected']} "
            f"fetched={funnel['retrieval']['fetched']} failed={funnel['retrieval']['not_accessible']} "
            f"accept={v['accept']} hold={v['hold']} reject={v['reject']} "
            f"candidate={f['candidate']} review={f['review']} exclude={f['exclude']} "
            f"insights={i['created']} insights_rejected={i['rejected']} "
            f"auto_approved={funnel['auto_approved']['figures']}+{funnel['auto_approved']['insights']}")


def record(ctx, run_id: str | None = None) -> dict | None:
    """Build, store and print the funnel; a failure is logged and never stops the run."""
    run_id = run_id or ctx.run_id
    try:
        limit = int((ctx.settings.get("funnel") or {}).get("top_reasons", 5))
        funnel = build(ctx.store, run_id, limit=limit)
        ctx.store.put_record("run_funnel", run_id, funnel)
        print(line(funnel), flush=True)
        return funnel
    except Exception as exc:
        reason = f"{type(exc).__name__}: {exc}"
        try:
            ctx.log.record("funnel", run_id, "failed", reason)
        except Exception:
            pass
        print(f"  {'funnel':<11} {'ERROR':<8} {reason}", flush=True)
        return None


def main(argv=None):
    from mi.pipeline import build_context

    parser = argparse.ArgumentParser(prog="mi.funnel", description=__doc__)
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--run-id", help="default: the latest run")
    parser.add_argument("--write", action="store_true", help="also store it in run_funnel")
    args = parser.parse_args(argv)
    ctx = build_context(dry_run=False, state_dir=args.state_dir)
    try:
        run_id = args.run_id or max(ctx.store.records("runs"), key=lambda r: str(r.get("started_at")))["id"]
        funnel = record(ctx, run_id) if args.write else build(ctx.store, run_id)
        print(json.dumps(funnel, ensure_ascii=False, indent=1))
        return 0 if funnel else 1
    finally:
        ctx.store.close()


if __name__ == "__main__":
    raise SystemExit(main())
