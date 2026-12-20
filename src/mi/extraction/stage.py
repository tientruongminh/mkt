"""M5 extraction stage producing a version-linked evidence artifact."""

from dataclasses import fields
import time

import pymupdf

from mi.core.models import Chunk
from mi.core.stage import Stage
from mi.core.status import DocStatus
from mi.extraction import chunker, text_extract
from mi.intake.artifacts import current, save_evidence
from mi.mapping.records import put_chunks
from mi.reference.entities import folded


class ExtractionStage(Stage):
    name = "extraction"
    module = "M5"
    consumes = DocStatus.FETCHED
    produces = DocStatus.EXTRACTED
    calls = ["text_extract.extract_pages", "ocr.ocr_page", "chunker.chunk"]

    def process(self, ctx, doc):
        catalog = chunker.entity_catalog(ctx)
        publisher = folded(doc.claimed.get("publisher") or doc.publisher or "")
        publisher_id = next((key for key, pattern in catalog.items()
                             if pattern.fullmatch(publisher)), None)
        version = current(ctx, doc)
        if version.get("evidence_key") and not version.get("extraction_error"):
            ctx.log.record(self.name, doc.id, "unchanged", "existing version evidence reused",
                           evidence_key=version["evidence_key"])
            return DocStatus.EXTRACTED
        pages, chunks = [], []
        started, chunking = time.monotonic(), 0.0
        text_extract.STATS.clear()
        try:
            for extracted in text_extract.extract_pages(ctx, doc):
                page = extracted["page"]
                mark = time.monotonic()
                evidence = chunker.chunk(ctx, doc, version["version_id"], extracted, catalog, publisher_id)
                chunking += time.monotonic() - mark
                page["warnings"] = list(dict.fromkeys(extracted["warnings"] + [
                    warning for item in evidence for warning in item["warnings"]]))
                page["extraction_method"] = extracted["method"]
                page["file_version_id"] = doc.file_version_id
                pages.append(page)
                chunks.extend(evidence)
        except (pymupdf.FileDataError, RuntimeError) as exc:
            version["extraction_error"] = str(exc)
            ctx.log.record(self.name, doc.id, "extraction_error", str(exc))
        else:
            version.pop("extraction_error", None)
            contract_fields = {field.name for field in fields(Chunk)}
            put_chunks(ctx, doc, [Chunk(**{k: v for k, v in row.items() if k in contract_fields})
                                  for row in chunks])
            for row in chunks:
                ctx.store.put_record("chunks", row["id"], row)
        save_evidence(ctx, doc, version, {"pages": pages, "chunks": chunks})
        stats = text_extract.STATS
        # One line per document, so the slow file and the slow part (OCR, vision, chunking) show in the log.
        print(f"  extraction  LINKS    document={doc.id} pages={len(pages)} chunks={len(chunks)} "
              f"ocr_pages={stats.get('ocr_pages', 0)} vision_pages={stats.get('vision_pages', 0)} "
              f"text_pdf={'yes' if stats.get('born_digital') else 'no'} chunking={chunking:.1f}s "
              f"seconds={time.monotonic() - started:.1f}", flush=True)
        ctx.log.record(self.name, doc.id, "extracted", "evidence stored",
                       pages=len(pages), chunks=len(chunks), evidence_key=version["evidence_key"])
        return DocStatus.EXTRACTED
