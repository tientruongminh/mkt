"""Preserve source metadata and identify which fields came from intake."""

from mi.core.status import SourceType
from mi.intake.source_registry import lookup


def classify(ctx, doc):
    claims = doc.claimed
    source = lookup(ctx, doc.url or "")
    declared_type = claims.get("type") or claims.get("report_type")
    doc.title = claims.get("title") or doc.title
    doc.publisher = claims.get("publisher") or (source.publisher if source else doc.publisher)
    doc.language = claims.get("language") or doc.language
    doc.published = claims.get("published") or claims.get("publication_date") or doc.published
    doc.period = claims.get("focus_period") or claims.get("period") or doc.period
    if declared_type in SourceType._value2member_map_:
        doc.source_type = SourceType(declared_type)
    elif source:
        doc.source_type = source.source_type
    return {"report_type": declared_type or doc.source_type, "focus_period": doc.period,
            "focus_period_basis": "intake_hint" if doc.period else None}
