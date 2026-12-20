"""Select evidence with entity context and bilingual indicator wording."""

import re

from mi.mapping.records import get_chunks
from mi.reference.entities import contains_term, find_mentions, folded


def match(ctx, chunk):
    text = " ".join(filter(None, [*chunk.section_path, chunk.row_label, chunk.column_label, chunk.text]))
    entities = find_mentions(text, ctx.reference.entities)
    if chunk.inherited_entity_id in ctx.reference.entities and chunk.inherited_entity_id not in entities:
        entities.append(chunk.inherited_entity_id)
    text = folded(" ".join(filter(None, [text, chunk.footnote])))
    indicators = [i.id for i in ctx.reference.indicators.values()
                  if any(contains_term(text, term)
                         for term in [i.label_vi, i.label_en, *i.synonyms_vi, *i.synonyms_en, *i.matching_terms])]
    return entities, indicators


_NUMBER = re.compile(r"\d[\d.,]*\s*(?:%|ty|tỷ|trieu|triệu|nghin|nghìn|billion|million|trillion|bn|tn)?", re.I)


def _weight(ctx, chunk, extra=None):
    """Passages with several indicator words and numbers, or table rows, come first."""
    _, indicators = match(ctx, chunk)
    indicators = set(indicators) | set((extra or {}).get(chunk.id, []))
    numbers = len(_NUMBER.findall(chunk.text or ""))
    return (len(indicators) * 3 + min(numbers, 10) + (4 if chunk.kind == "table" else 0))


def cap(ctx, chunks, limit, extra=None):
    if limit <= 0 or len(chunks) <= limit:
        return chunks
    keep = set(id(chunk) for chunk in sorted(chunks, key=lambda c: -_weight(ctx, c, extra))[:limit])
    return [chunk for chunk in chunks if id(chunk) in keep]


def fallback(ctx, doc, chunks, limit=10):
    """No passage names both a company and an indicator. When the document has one known company,
    send the best passages with indicator wording and a number, marked with that company as a hint."""
    if len(doc.entity_ids) != 1 or limit <= 0:
        return []
    pool = [chunk for chunk in chunks if match(ctx, chunk)[1] and _NUMBER.search(chunk.text or "")]
    return sorted(pool, key=lambda c: -_weight(ctx, c))[:limit]


def select(ctx, doc, chunks=None, *, ocr_subjects=None):
    chunks = get_chunks(ctx, doc) if chunks is None else chunks
    selected = []
    for chunk in chunks:
        if chunk.document_id != doc.id:
            raise ValueError("chunk belongs to a different document")
        entities, indicators = match(ctx, chunk)
        has_ocr_context = chunk.extraction_method == "ocr" and chunk.page_no in (ocr_subjects or {})
        if indicators and (entities or has_ocr_context):
            selected.append(chunk)
            continue
        reason = "entity_unresolved" if not entities else "no_indicator_wording"
        ctx.log.record("mapping", chunk.id, "filtered", reason, document_id=doc.id)
    return selected
