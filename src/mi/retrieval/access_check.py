"""Access policy for archive files and public URLs."""

from mi.intake.source_registry import lookup


def check(ctx, doc) -> tuple[bool, str]:
    if doc.claimed.get("original_path"):
        return True, "local_original"
    if (doc.claimed.get("status") == "failed" and not doc.claimed.get("retry_remote")
            and not ctx.store.get_record("retrieval_refresh", doc.id)):
        return False, doc.claimed.get("error") or "archived_retrieval_failed"
    if doc.is_internal or not doc.url:
        return False, "local_file_required"
    source = lookup(ctx, doc.url)
    if source is not None and source.access != "free":
        return False, "source_access_restricted"
    citation = ctx.store.get_record("web_search_sources", doc.url)
    if source is None and doc.how_found != "manifest" and not citation:
        return False, "source_not_registered"
    return True, "public_url"
