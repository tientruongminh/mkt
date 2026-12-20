"""Record analyst confirmation of the exact OCR evidence for a held PDF."""

from hashlib import sha256
import json

from mi.core.models import utcnow
from mi.core.status import DocStatus, ValidationOutcome
from mi.intake.artifacts import current
from mi.validation import dedup, validator

_HOLD = ["ocr_only_requires_review"]


def _id(doc, version):
    payload = json.dumps([doc.id, doc.file_version_id, version.get("evidence_key")])
    return sha256(payload.encode("utf-8")).hexdigest()


def approval_for(ctx, doc, version):
    return ctx.store.get_record("ocr_reviews", _id(doc, version))


def _document(ctx, source):
    matches = [doc for doc in ctx.store.all_documents()
               if source in (doc.id, doc.claimed.get("id"))]
    if len(matches) != 1:
        raise ValueError(f"{source}: expected a single document ID or manifest source ID")
    return matches[0]


def _held(doc):
    return doc.status == DocStatus.HELD and doc.validation == ValidationOutcome.HOLD and doc.reason_codes == _HOLD


def _entry(doc, version):
    validation = version.get("validation", {})
    return {
        "source_id": doc.claimed.get("id") or doc.id,
        "document_id": doc.id, "file_version_id": doc.file_version_id,
        "review_id": _id(doc, version), "status": doc.status.value, "title": doc.title,
        "source_url": version.get("final_url") or doc.url, "original_path": doc.claimed.get("original_path"),
        "sha256": version["sha256"], "evidence_key": version.get("evidence_key"),
        "ocr_pages": validation.get("readability", {}).get("ocr_pages", []),
        "reasons": doc.reason_codes,
    }


def queue(ctx, source=None):
    if source is not None:
        doc = _document(ctx, source)
        if not _held(doc):
            raise ValueError(f"{source}: document is not held for OCR confirmation")
        version = current(ctx, doc)
        pages = _pages(ctx, version)
        return _entry(doc, version) | {"pages": [
            {key: page.get(key) for key in ("page_no", "printed_label", "ocr", "warnings", "text")}
            for page in pages
        ]}
    return [_entry(doc, current(ctx, doc)) for doc in ctx.store.documents_with_status(DocStatus.HELD)
            if _held(doc)]


def _pages(ctx, version):
    evidence_key = version.get("evidence_key")
    if version["mime_type"] != "application/pdf" or not evidence_key or not ctx.objects.exists(evidence_key):
        raise ValueError("a PDF with saved OCR evidence is required")
    return json.loads(ctx.objects.get(evidence_key))["pages"]


def approve(ctx, source, review_id, reviewer, reason):
    reviewer, reason = reviewer.strip(), reason.strip()
    if not reviewer or not reason:
        raise ValueError("reviewer and reason are required")
    with ctx.store.transaction():
        doc = _document(ctx, source)
        version = current(ctx, doc)
        if review_id != _id(doc, version):
            raise ValueError(f"{source}: OCR evidence changed. Read the current queue entry before confirming.")
        existing = approval_for(ctx, doc, version)
        if existing:
            if (existing["reviewer"], existing["reason"]) != (reviewer, reason):
                raise ValueError(f"{source}: this OCR evidence already has a recorded confirmation")
            return existing
        if not _held(doc):
            raise ValueError(f"{source}: document is not held for OCR confirmation")
        if not ctx.objects.exists(version["object_key"]):
            raise ValueError(f"{source}: the archived PDF is missing")
        pages = [page["page_no"] for page in _pages(ctx, version)
                 if page["ocr"] and any(ch.isalnum() for ch in page["text"])]
        validation = version["validation"]
        if not pages or validation.get("reasons") != _HOLD:
            raise ValueError(f"{source}: no readable OCR is available for the pending confirmation")
        review = {
            "id": review_id, "source_id": doc.claimed.get("id") or doc.id,
            "document_id": doc.id, "file_version_id": doc.file_version_id, "evidence_key": version["evidence_key"],
            "reviewer": reviewer, "reason": reason, "reviewed_at": utcnow().isoformat(), "ocr_pages": pages,
        }
        results = validation | {"dedup": dedup.check(ctx, doc)}
        outcome, reasons = validator.decide(ctx, doc, results, ocr_review=review)
        if outcome != ValidationOutcome.ACCEPT:
            raise ValueError(f"{source}: {'; '.join(reasons)}")
        version["validation"] = results | {
            "outcome": outcome.value, "reasons": reasons, "ocr_review_id": review_id,
        }
        doc.status, doc.validation, doc.reason_codes = DocStatus.ACCEPTED, outcome, reasons
        ctx.store.put_record("ocr_reviews", review_id, review)
        ctx.store.put_record("file_versions", doc.file_version_id, version)
        ctx.store.save_document(doc)
        ctx.store.put_record("checkpoints", f"validation:{doc.id}", {
            "stage": "validation", "document_id": doc.id, "run_id": ctx.run_id,
            "status": doc.status.value, "completed_at": review["reviewed_at"], "ocr_review_id": review_id,
        })
        ctx.log.record("validation", doc.id, "ocr_confirmed", reason, actor=f"human:{reviewer}",
                       review_id=review_id, file_version_id=doc.file_version_id, previous=DocStatus.HELD.value)
        return review
