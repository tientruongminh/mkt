"""M6 validation stage with auditable document-level outcomes."""

from mi.core.stage import Stage
from mi.core.status import DocStatus, ValidationOutcome
from mi.intake.artifacts import current, load_evidence
from mi.validation import dedup, doc_classify, entity_role, ocr_review, readability, validator

_OUTCOME_TO_STATUS = {
    ValidationOutcome.ACCEPT: DocStatus.ACCEPTED,
    ValidationOutcome.HOLD: DocStatus.HELD,
    ValidationOutcome.REJECT: DocStatus.REJECTED,
}


class ValidationStage(Stage):
    name = "validation"
    module = "M6"
    consumes = DocStatus.EXTRACTED
    produces = DocStatus.ACCEPTED
    calls = ["dedup.check", "readability.check", "doc_classify.classify", "entity_role.detect", "validator.decide"]

    def process(self, ctx, doc):
        evidence = load_evidence(ctx, doc)
        results = {
            "dedup": dedup.check(ctx, doc),
            "readability": readability.check(evidence),
            "classification": doc_classify.classify(ctx, doc),
            "entity_role": entity_role.detect(ctx, doc, evidence),
        }
        doc.entity_ids = results["entity_role"]["subject_ids"]
        version = current(ctx, doc)
        approval = ocr_review.approval_for(ctx, doc, version)
        outcome, reasons = validator.decide(ctx, doc, results, ocr_review=approval)
        doc.validation, doc.reason_codes = outcome, reasons
        version["validation"] = {"outcome": outcome.value, "reasons": reasons, **results}
        if approval:
            version["validation"]["ocr_review_id"] = approval["id"]
        ctx.store.put_record("file_versions", doc.file_version_id, version)
        ctx.log.record(self.name, doc.id, outcome.value, ",".join(reasons))
        return _OUTCOME_TO_STATUS[outcome]
