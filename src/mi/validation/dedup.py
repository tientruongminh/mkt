"""Find another document already accepted with the same original bytes."""

from mi.core.status import DocStatus
from mi.intake.artifacts import current


def check(ctx, doc):
    key = current(ctx, doc)["version_id"].rsplit("-", 1)[-1]
    for other in ctx.store.all_documents():
        if other.id == doc.id or other.is_internal != doc.is_internal or other.status not in {
            DocStatus.ACCEPTED, DocStatus.MAPPED, DocStatus.VERIFIED, DocStatus.PUBLISHED,
        }:
            continue
        if (other.file_version_id or "").endswith("-" + key):
            return {"duplicate_of": other.id}
    return {"duplicate_of": None}
