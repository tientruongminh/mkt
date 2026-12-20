"""Build the evidence and dictionary input for candidate extraction."""

from dataclasses import asdict

from mi.mapping.prefilter import match


def classify(ctx, chunks, *, ocr_subjects=None, subject_hint_for=None):
    classified = []
    for chunk in chunks:
        entities, indicators = match(ctx, chunk)
        subject_hint = None
        if not entities and chunk.extraction_method == "ocr":
            subject_hint = (ocr_subjects or {}).get(chunk.page_no)
        if not entities and not subject_hint and subject_hint_for:
            subject_hint = subject_hint_for.get(chunk.id)
            if subject_hint:
                entities = [subject_hint]
        classified.append({
            "chunk": chunk,
            "entities": {eid: ctx.reference.entities[eid].name for eid in entities},
            "indicators": {iid: asdict(ctx.reference.indicators[iid]) for iid in indicators},
            "document_subject_hint": subject_hint,
        })
    return classified
