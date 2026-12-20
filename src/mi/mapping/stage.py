"""M8 - Mapping stage: ACCEPTED -> MAPPED."""

from dataclasses import asdict

from mi.core.stage import Stage
from mi.core.status import DocStatus, SourceType, ValueType
from mi.intake.artifacts import current
from mi.mapping import classify, dict_proposals, extract_figures, prefilter, triage
from mi.mapping.records import get_chunks, key, write_batch
from mi.validation.ocr_review import approval_for
from mi.validation.validator import PARENT_DOCUMENT


class MappingStage(Stage):
    name = "mapping"
    module = "M8"
    consumes = DocStatus.ACCEPTED
    produces = DocStatus.MAPPED
    calls = ["prefilter.select", "classify.classify", "extract_figures.extract", "dict_proposals.propose"]

    def process(self, ctx, doc):
        if ctx.objects.exists(key(ctx, doc, "candidates")):
            return DocStatus.MAPPED
        chunks = get_chunks(ctx, doc)
        internal = (doc.is_internal or doc.value_type == ValueType.INTERNAL or doc.source_type == SourceType.INTERNAL
                    or doc.how_found == "internal"
                    or any(chunk.is_internal for chunk in chunks))
        if internal and not callable(getattr(ctx.store, "propose_internal_figures", None)):
            ctx.log.record(self.name, doc.id, "pending", "local_mapper_required")
            return None
        ocr_subjects = {}
        if len(doc.entity_ids) == 1 and "ocr_confirmed" in doc.reason_codes:
            review = approval_for(ctx, doc, current(ctx, doc))
            if review:
                ocr_subjects = dict.fromkeys(review["ocr_pages"], doc.entity_ids[0])
        selected = prefilter.select(ctx, doc, chunks, ocr_subjects=ocr_subjects)
        if PARENT_DOCUMENT in doc.reason_codes:
            # A parent bank's report: map only passages naming the finance arm, not the bank's own figures.
            selected = [chunk for chunk in selected if set(prefilter.match(ctx, chunk)[0]) & set(doc.entity_ids)]
        settings = ctx.settings.get("mapping", {})
        hints, used_fallback, indicator_hints = {}, False, {}
        if not internal and PARENT_DOCUMENT not in doc.reason_codes:
            # AI second look at numeric passages whose wording the keyword list misses
            indicator_hints = triage.triage(ctx, doc, chunks, selected)
            if indicator_hints:
                extra = [chunk for chunk in chunks if chunk.id in indicator_hints]
                selected = selected + extra
                single = doc.entity_ids[0] if len(doc.entity_ids) == 1 else None
                hints = {chunk.id: single for chunk in extra if single and not prefilter.match(ctx, chunk)[0]}
        if not selected and not internal:
            selected = prefilter.fallback(ctx, doc, chunks, int(settings.get("fallback_chunks", 10)))
            hints = {chunk.id: doc.entity_ids[0] for chunk in selected}
            used_fallback = bool(selected)
        matched = len(selected)
        if not internal:
            selected = prefilter.cap(ctx, selected, int(settings.get("max_chunks_per_document", 40)), indicator_hints)
        print(f"  mapping     CHUNKS   document={doc.id} total={len(chunks)} matched={matched} "
              f"sent={len(selected)} fallback={int(used_fallback)} triaged={len(indicator_hints)}", flush=True)
        ctx.store.put_record("mapping_stats", doc.id, {
            "document_id": doc.id, "file_version_id": doc.file_version_id, "run_id": ctx.run_id,
            "chunks": len(chunks), "matched": matched, "sent": len(selected), "fallback": used_fallback})
        classified = classify.classify(ctx, selected, ocr_subjects=ocr_subjects, subject_hint_for=hints,
                                       indicator_hint_for=indicator_hints)
        figures = extract_figures.extract(ctx, classified, doc, internal=internal)
        dict_proposals.propose(ctx, figures)
        write_batch(ctx, doc, "candidates", [asdict(figure) for figure in figures])
        return DocStatus.MAPPED
