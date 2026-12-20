"""M4 retrieval stage with document-level failure records."""

from urllib.error import HTTPError, URLError

import pymupdf

from mi.core.stage import Stage
from mi.core.status import DocStatus
from mi.core.models import utcnow
from mi.retrieval import access_check, fetcher
from mi.collector import history


class RetrievalStage(Stage):
    name = "retrieval"
    module = "M4"
    consumes = DocStatus.QUEUED
    produces = DocStatus.FETCHED
    calls = ["access_check.check", "fetcher.download"]

    def process(self, ctx, doc):
        ok, reason = access_check.check(ctx, doc)
        if ok:
            try:
                version, changed = fetcher.download(ctx, doc)
            except HTTPError as exc:
                reason = f"http_{exc.code}"
            except (URLError, OSError, ValueError, pymupdf.FileDataError) as exc:
                reason = f"{type(exc).__name__}: {exc}"
            else:
                ctx.store.put_record("retrieval_results", doc.id, {
                    "document_id": doc.id, "outcome": "fetched", "url": doc.url,
                    "version_id": version["version_id"], "attempted_at": utcnow(),
                })
                ctx.log.record(self.name, doc.id, "fetched" if changed else "unchanged",
                               "verified original", version_id=version["version_id"],
                               url=doc.url)
                refresh = ctx.store.get_record("retrieval_refresh", doc.id) or {}
                prior = refresh.get("status")
                ctx.store.put_record("retrieval_refresh", doc.id, {})
                if not changed and prior and prior != DocStatus.NOT_ACCESSIBLE:
                    return DocStatus(prior)
                if version.get("duplicate_of_document_id"):
                    doc.reason_codes = ["duplicate_content"]
                    return DocStatus.REJECTED
                doc.validation, doc.reason_codes = None, []
                return DocStatus.FETCHED
        ctx.store.put_record("retrieval_results", doc.id, {
            "document_id": doc.id, "outcome": "not_accessible", "url": doc.url,
            "error": reason, "attempted_at": utcnow(),
        })
        ctx.log.record(self.name, doc.id, "not_accessible", reason, url=doc.url)
        history.checked(ctx, doc.url, 'error', error=reason) if doc.url else None
        refresh = ctx.store.get_record("retrieval_refresh", doc.id) or {}
        ctx.store.put_record("retrieval_refresh", doc.id, {})
        if doc.file_version_id and refresh.get("status"):
            return DocStatus(refresh["status"])
        return DocStatus.NOT_ACCESSIBLE
