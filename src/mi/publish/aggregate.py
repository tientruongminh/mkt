"""Select one approved disclosed figure per company, indicator and period."""

from collections import defaultdict
from datetime import date
from hashlib import sha256
from math import isfinite

from mi.core.status import DocStatus, ValueType
from mi.core.storage import encode

_DECISIONS = {"approved", "under_review", "excluded"}
_PUBLISHABLE_TYPES = {ValueType.AUDITED, ValueType.COMPANY, ValueType.PARENT, ValueType.RATING}


def _text(value: str) -> str:
    return " ".join(value.split())


def _evidence(ctx, fact, documents, verified_objects):
    fact_id = fact["id"]
    for field in ("chunk_id", "document_id", "file_version_id", "definition_id", "basis", "entity_scope",
                  "period_type", "period_end", "unit", "display_text", "source_wording", "dictionary_version"):
        if not fact.get(field):
            raise ValueError(f"{fact_id}: approved fact is missing {field}")
    if fact["entity_scope"] == "unknown" or fact["period_type"] == "CAGR":
        raise ValueError(f"{fact_id}: unresolved scope or ineligible period")
    if fact.get("derived_from") or fact["value_type"] not in _PUBLISHABLE_TYPES:
        raise ValueError(f"{fact_id}: this value type cannot be published in the public pilot")
    end = date.fromisoformat(fact["period_end"])
    if fact.get("period_start") and date.fromisoformat(fact["period_start"]) > end:
        raise ValueError(f"{fact_id}: period start follows period end")
    value = fact.get("value")
    interval = fact.get("range")
    numeric = lambda n: type(n) in (int, float) and isfinite(n)
    if interval is not None:
        if (fact.get("qualifier") != "range" or value is not None or len(interval) != 2
                or not all(numeric(n) for n in interval) or interval[0] > interval[1]):
            raise ValueError(f"{fact_id}: invalid reported range")
    elif not numeric(value):
        raise ValueError(f"{fact_id}: a finite reported value or range is required")
    word = _text(fact["source_wording"])
    if not word or not fact["display_text"].strip():
        raise ValueError(f"{fact_id}: missing source wording or display value")

    doc = documents.get(fact["document_id"])
    version = ctx.store.get_record("file_versions", fact["file_version_id"])
    chunk = ctx.store.get_record("chunks", fact["chunk_id"])
    if doc is None or doc.status not in {DocStatus.VERIFIED, DocStatus.PUBLISHED}:
        raise ValueError(f"{fact_id}: document has no verification checkpoint")
    if not version or version["document_id"] != doc.id:
        raise ValueError(f"{fact_id}: file version does not belong to document {doc.id}")
    if (not chunk or chunk.get("is_internal") or chunk["document_id"] != doc.id
            or chunk["file_version_id"] != fact["file_version_id"]
            or word not in _text(chunk["text"])):
        raise ValueError(f"{fact_id}: quote does not resolve to the stated evidence and file version")
    start, stop = fact.get("quote_start"), fact.get("quote_end")
    if start is not None or stop is not None:
        if (type(start) is not int or type(stop) is not int or not 0 <= start < stop <= len(chunk["text"])
                or chunk["text"][start:stop] != fact["source_wording"]):
            raise ValueError(f"{fact_id}: quote offsets do not match the evidence")
    if chunk.get("inherited_entity_id") and chunk["inherited_entity_id"] != fact["company_id"]:
        raise ValueError(f"{fact_id}: evidence belongs to another legal entity")
    page = fact.get("page")
    if version["mime_type"] == "application/pdf":
        if type(page) is not int or not (1 <= page <= version["page_count"]) or page != chunk.get("page_no"):
            raise ValueError(f"{fact_id}: invalid or mismatched 1-based PDF page")
    elif not fact.get("anchor") or fact["anchor"] != (chunk.get("web_anchor") or chunk.get("anchor")):
        raise ValueError(f"{fact_id}: web evidence requires a matching anchor")
    if not version.get("final_url") and not doc.url:
        raise ValueError(f"{fact_id}: missing source URL")
    object_key = version["object_key"]
    if object_key not in verified_objects:
        if not ctx.objects.exists(object_key):
            raise ValueError(f"{fact_id}: the original is missing")
        verified_objects[object_key] = sha256(ctx.objects.get(object_key)).hexdigest()
    if verified_objects[object_key] != version["sha256"]:
        raise ValueError(f"{fact_id}: original SHA-256 mismatch")
    return doc, version


def build_cells(ctx) -> tuple[list[dict], list[dict]]:
    """Read the latest decision for each figure, withhold conflicting approved values."""
    figures = ctx.store.records("figure_decisions")
    documents = {doc.id: doc for doc in ctx.store.all_documents()}
    eligible = {ctx.reference.benchmark().id, *(entity.id for entity in ctx.reference.competitors())}
    first_year = int(ctx.settings.get("project", {}).get("period_from", "FY2023")[2:])
    buckets = defaultdict(list)
    verified_objects = {}
    effective = []
    for fact in figures:
        if fact["decision"] not in _DECISIONS or not fact.get("reason"):
            raise ValueError(f"{fact['id']}: unknown decision or missing reason")
        doc = documents.get(fact.get("document_id"))
        if doc and (doc.is_internal or doc.value_type == ValueType.INTERNAL):
            continue
        recorded_version = fact.get("file_version_id")
        dictionary_version = fact.get("dictionary_version")
        if doc and ((recorded_version and recorded_version != doc.file_version_id)
                    or (dictionary_version and dictionary_version != ctx.reference.dictionary_version)):
            continue
        if fact["company_id"] not in eligible or fact["metric"] not in ctx.reference.indicators:
            if fact["decision"] == "approved":
                print(f"  publish     WITHHELD {fact['id']}: unknown pilot company or indicator", flush=True)
            continue
        effective.append(fact)
        if fact["decision"] != "approved":
            continue
        # One approved figure that fails a publication check is withheld for review; it must not
        # stop the whole publication (earlier, one web figure without an anchor did).
        try:
            if not fact.get("period") or not fact.get("period_end"):
                raise ValueError(f"{fact['id']}: missing reporting period")
            if date.fromisoformat(fact["period_end"]).year < first_year:
                continue
            doc, version = _evidence(ctx, fact, documents, verified_objects)
        except ValueError as exc:
            effective[-1] = fact | {"decision": "under_review", "reason": f"withheld at publication: {exc}"}
            print(f"  publish     WITHHELD {exc}", flush=True)
            continue
        buckets[fact["company_id"], fact["metric"], fact["period"]].append((fact, doc, version))

    cells = []
    for (company, metric, period), items in sorted(buckets.items()):
        compare_fields = ("value", "range", "unit", "qualifier", "entity_scope", "basis", "definition_id", "comparison_basis",
                          "period_start", "period_end", "period_type")
        signatures = {encode([fact.get(field) for field in compare_fields]) for fact, _, _ in items}
        if len(signatures) > 1:
            effective.append({"company_id": company, "metric": metric, "period": period,
                              "decision": "under_review", "reason": "conflicting approved disclosures",
                              "fact_ids": sorted(fact["id"] for fact, _, _ in items)})
            continue
        fact, doc, version = min(items, key=lambda item: item[0]["id"])
        loc = f"PDF p. {fact['page']}" if fact.get("page") else fact["anchor"]
        if fact.get("section"):
            loc += f" · {fact['section']}"
        cells.append({
            "id": fact["id"], "company": company, "metric": metric, "period": period,
            "sort": fact["period_end"][:7], "display": fact["display_text"], "num": fact.get("value"),
            "valueType": fact["value_type"], "doc": fact["file_version_id"],
            "scope": fact.get("scope_text") or fact["entity_scope"],
            "scopeShort": fact["entity_scope"], "definition": fact.get("definition") or fact["definition_id"],
            "loc": loc, "quote": fact["source_wording"], "_fact": fact, "_document": doc, "_version": version,
        })
    return cells, effective
