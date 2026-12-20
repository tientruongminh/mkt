"""Choose document-level outcomes and retain reasons for follow-up."""

from mi.core.status import ValidationOutcome
from mi.intake.artifacts import current

PARENT_DOCUMENT = "parent_bank_document"


def decide(ctx, doc, results, *, ocr_review=None):
    readable = results["readability"]
    duplicate = results["dedup"]["duplicate_of"]
    if duplicate:
        doc.underlying_id = duplicate
        return ValidationOutcome.REJECT, ["exact_duplicate"]
    doc.underlying_id = None
    if current(ctx, doc).get("extraction_error"):
        return ValidationOutcome.HOLD, ["extraction_error"]
    if not readable["readable_pages"]:
        if readable["review_pages"]:
            return ValidationOutcome.HOLD, ["no_readable_evidence"]
        return ValidationOutcome.REJECT, ["empty_document"]
    if not readable["native_with_text"] and ocr_review is None:
        return ValidationOutcome.HOLD, ["ocr_only_requires_review"]
    if not doc.entity_ids or not results["entity_role"]["focus_entity_confirmed"]:
        return ValidationOutcome.HOLD, ["subject_requires_review"]
    reasons = ["readable_subject_confirmed"]
    if results["entity_role"].get("parent_dominated"):
        reasons.append(PARENT_DOCUMENT)       # mapping and insights read only the finance arm's passages
    if ocr_review is not None:
        reasons.append("ocr_confirmed")
    if readable["review_pages"]:
        reasons.append("pages_require_review")
    return ValidationOutcome.ACCEPT, reasons
