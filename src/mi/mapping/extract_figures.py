"""Map public evidence to proposed figures. M9 decides what the evidence supports."""

from __future__ import annotations

from dataclasses import asdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from math import isfinite
import json
from urllib.error import URLError

from mi.core.llm import DataPolicyError
from mi.core.models import CandidateFigure
from mi.core.status import EntityScope, PeriodType, SourceType, ValueType
from mi.mapping.numbers import QUALIFIERS, parse
from mi.mapping.records import stable_id
from mi.reference.entities import folded

PROMPT = "mapping.figures.v1"
INSTRUCTIONS = """
Read the chunk, including its structured row, column, units, and footnote. Return {"figures": [...]}.
Figures are optional. Extract only material, explicitly disclosed numeric values for the supplied
indicators. Treat the list as possible labels, not a checklist. Return {"figures": []} when the
passage only describes a trend, ranking, plan or qualitative development. Copy a numeric value
from the evidence itself, never a date, page number or rank standing in for a metric value.
Each figure must have metric (supplied ID), company_id (the proposed target from entities),
subject_id (the actual subject from entities, or null), entity_scope (standalone, consolidated,
bank_only, sector, or unknown), definition_id (source definition), basis (source portfolio),
raw_value (exact numeric token or range without unit), raw_unit (e.g. VND trillion, %,
or null), raw_qualifier (exact wording or symbol, or null), display_text (exact source wording
including the value and any adjacent unit/qualifier), quote (verbatim continuous span of chunk.text),
quote_start (zero-based character offset if that quote occurs more than once, else optional),
period_type (FY, 1H, Q, YTD, CAGR, or null), period_start and period_end (ISO dates where known),
period_evidence (verbatim period wording), comparison_basis (YoY, YTD, QoQ, CAGR, or null),
comparison_evidence (verbatim wording). Use null for unknown context. Retain explicit numeric
conflicts and numeric variant metrics for verification when relevant. Never compute a change
from balances, infer a company from the publisher, turn a plan into a result, or use focus_period as proof.
Use the supplied entities as the candidate shortlist for this passage. Pick the company named
as the owner of the figure in its clause or table row and include that wording in the quote.
For example, a clause about VietCredit's NPL belongs to VietCredit; a separate industry
median is not VietCredit's figure. VPBank consolidated figures are not FE CREDIT figures.
When multiple companies are mentioned, ground each proposal in its own clause or row.
If the available text cannot identify the subject, leave subject_id null for review.
When a sentence states the period before the number, quote the sentence including that period,
and copy that wording to period_evidence. If the period is in a structured column or period label,
copy that label to period_evidence. Record a source definition for each explicit disclosure.
For loan_growth use definition_id loan_growth for an explicitly reported change in the loan book
or customer credit. Preserve the portfolio wording in basis and the source's comparison wording
in comparison_evidence.
If given, document_subject_hint supplies a possible company_id for OCR evidence. Leave subject_id null
unless the evidence itself supports assigning a subject to the figure.
For gross_loans use definition_id gross_loans for explicit gross wording, customer_loans for explicit
loans to customers in a titled financial disclosure, and loan_balance_unspecified otherwise.
For NPL use definition_id npl_ratio for standard wording, problem_loans for problem loans, or
adjusted_npl for adjusted NPL. Keep the quote short enough to bind the claim to its own number.
Separately, list in "other_metrics" up to 3 material financial metrics the passage discloses as numbers
that are NOT among the supplied indicators (for example ROAA, ROAE, market share, cost-to-income ratio,
NIM, charter capital). Each item: metric_name (short standard English name), company_id (from entities,
or null), raw_value, raw_unit, quote (verbatim span of chunk.text with the value). Return [] if none.
"""


def _enum(cls, value, default=None):
    try:
        return cls(value)
    except ValueError:
        return default


def _iso_date(value):
    if value:
        try:
            return date.fromisoformat(value).isoformat() if len(value) == 10 else None
        except ValueError:
            pass
    return None


def _proposal(ctx, doc, item, row):
    if not isinstance(row, dict):
        raise ValueError("figure proposal must be an object")
    chunk = item["chunk"]
    for field in ("quote", "raw_value", "raw_unit", "raw_qualifier", "display_text", "definition_id",
                  "basis", "period_start", "period_end", "period_evidence", "comparison_evidence",
                  "comparison_basis", "subject_id"):
        if row.get(field) is not None and not isinstance(row[field], str):
            raise ValueError(f"figure field {field} must be text or null")
    metric, company = row.get("metric"), row.get("company_id")
    if not isinstance(metric, str) or metric not in item["indicators"]:
        raise ValueError(f"proposal metric {metric!r} was outside the prefilter for {doc.id} p{chunk.page_no}")
    # A test of attribution can nominate a monitored subsidiary even on a parent-only chunk.
    if not isinstance(company, str) or company not in ctx.reference.entities:
        raise ValueError("unknown proposal company")
    quote = row.get("quote") or ""
    offset = row.get("quote_start")
    if offset is None and quote and chunk.text.count(quote) == 1:
        offset = chunk.text.index(quote)
    offset = offset if type(offset) is int and offset >= 0 else None

    raw, raw_unit = row.get("raw_value"), row.get("raw_unit")
    value = unit = upper = None
    if raw and raw_unit and "unit_conflict" not in chunk.warnings:
        try:
            value, unit, upper = parse(raw, raw_unit, chunk.language or doc.language)
            if not isfinite(value) or upper is not None and not isfinite(upper):
                value = unit = upper = None
        except (ValueError, ArithmeticError):
            pass
    qualifier_token = row.get("raw_qualifier")
    qualifier = "range" if upper is not None else QUALIFIERS.get(folded(qualifier_token or ""))
    source_type = doc.source_type
    value_type = doc.value_type or {
        SourceType.AUDITED_FS: ValueType.AUDITED,
        SourceType.RATING_REPORT: ValueType.RATING,
        SourceType.BROKER_RESEARCH: ValueType.ANALYST,
        SourceType.NEWS: ValueType.PRESS,
    }.get(source_type, ValueType.UNVERIFIED)
    if doc.is_internal or chunk.is_internal:
        value_type = ValueType.INTERNAL
    version = ctx.reference.dictionary_version
    file_version = chunk.file_version_id or doc.file_version_id
    return CandidateFigure(
        id=stable_id(file_version, chunk.id, version, company, metric, quote, offset, raw,
                     row.get("period_end"), row.get("comparison_basis")),
        chunk_id=chunk.id, document_id=doc.id, company_id=company,
        entity_scope=_enum(EntityScope, row.get("entity_scope"), EntityScope.UNKNOWN),
        metric=metric, definition_id=row.get("definition_id"), basis=row.get("basis"),
        period_type=_enum(PeriodType, row.get("period_type")), period_end=_iso_date(row.get("period_end")),
        value=value, unit=unit, display_text=row.get("display_text") or "",
        qualifier=qualifier, source_wording=quote, value_type=value_type,
        page=chunk.page_no, section=" / ".join(chunk.section_path) or chunk.web_anchor,
        underlying_document_id=doc.underlying_id,
        dictionary_version=version, file_version_id=file_version, source_url=doc.url,
        publisher=doc.publisher, subject_id=row.get("subject_id"), period_start=_iso_date(row.get("period_start")),
        comparison_basis=row.get("comparison_basis"), period_evidence=row.get("period_evidence"),
        comparison_evidence=row.get("comparison_evidence"), raw_value=raw, raw_unit=raw_unit,
        raw_qualifier=qualifier_token, range_end=upper, quote_start=offset,
        quote_end=offset + len(quote) if offset is not None else None,
    )


def extract(ctx, classified, doc, *, internal=False):
    candidates = {}
    conflicts = set()
    internal = (internal or doc.is_internal or doc.value_type == ValueType.INTERNAL or doc.source_type == SourceType.INTERNAL
                or doc.how_found == "internal"
                or any(item["chunk"].is_internal for item in classified))
    if not internal:
        # The numeric parser requires a numeric token. Qualitative passages remain
        # in the document store for the independent insight pass.
        classified = [item for item in classified if any(char.isdecimal() for char in item["chunk"].text)]

    def request(item):
        inputs = {
            "instructions": INSTRUCTIONS,
            "dictionary_version": ctx.reference.dictionary_version,
            "focus_period_hint": doc.period,
            "entities": item["entities"],
            "indicators": item["indicators"],
            "chunk": asdict(item["chunk"]),
        }
        if item.get("document_subject_hint"):
            inputs["document_subject_hint"] = item["document_subject_hint"]
        if internal:
            local = getattr(ctx.store, "propose_internal_figures", None)
            if local is None:
                raise DataPolicyError("no local mapper configured")
            response = local(doc, inputs)
        else:
            cache_key = f"mi-evidence/model-responses/{stable_id(PROMPT, inputs)}.json"
            if ctx.objects.exists(cache_key):
                response = json.loads(ctx.objects.get(cache_key))
            else:
                try:
                    response = ctx.llm.complete(PROMPT, inputs, contains_internal_data=False)
                except (TimeoutError, URLError):
                    response = ctx.llm.complete(PROMPT, inputs, contains_internal_data=False)
                if not isinstance(response.get("figures"), list):
                    raise ValueError(f"missing figures list for chunk {item['chunk'].id}")
                ctx.objects.put(cache_key, json.dumps(response, ensure_ascii=False).encode("utf-8"))
        rows = response.get("figures")
        if not isinstance(rows, list):
            raise ValueError(f"missing figures list for chunk {item['chunk'].id}")
        others = response.get("other_metrics")
        return item, rows, others if isinstance(others, list) else []

    def suggest(item, others):
        """Metrics outside the dictionary: kept as proposals for a person to follow or dismiss."""
        chunk = item["chunk"]
        for row in others[:3]:
            if not isinstance(row, dict):
                continue
            name, quote = row.get("metric_name"), row.get("quote")
            if (not isinstance(name, str) or not 2 <= len(name.strip()) <= 60
                    or not isinstance(quote, str) or not 5 <= len(quote) <= 700 or quote not in chunk.text):
                continue
            company = row.get("company_id") if row.get("company_id") in ctx.reference.entities else None
            ctx.store.put_record("metric_suggestions", stable_id(doc.file_version_id, chunk.id, folded(name), quote), {
                "document_id": doc.id, "file_version_id": doc.file_version_id, "chunk_id": chunk.id,
                "metric_name": name.strip(), "company_id": company,
                "raw_value": str(row.get("raw_value") or "")[:40], "raw_unit": str(row.get("raw_unit") or "")[:30],
                "quote": quote, "page": chunk.page_no, "title": doc.title or doc.claimed.get("title"),
            })

    def collect(responses):
        for index, (item, rows, others) in enumerate(responses, start=1):
            if not internal:
                suggest(item, others)
            for row in rows:
                if not internal and isinstance(row, dict) and row.get("raw_value") in (None, ""):
                    continue
                try:
                    candidate = _proposal(ctx, doc, item, row)
                except ValueError as exc:
                    ctx.store.put_record("mapping_proposal_errors", stable_id(doc.file_version_id, item["chunk"].id, row), {
                        "document_id": doc.id, "file_version_id": doc.file_version_id,
                        "chunk_id": item["chunk"].id, "status": "under_review",
                        "reason": str(exc), "proposal": row,
                    })
                    continue
                if candidate.id in conflicts:
                    continue
                previous = candidates.setdefault(candidate.id, candidate)
                if previous != candidate:
                    conflicts.add(candidate.id)
                    candidates.pop(candidate.id)
                    ctx.store.put_record("mapping_proposal_errors", candidate.id, {
                        "document_id": doc.id, "file_version_id": doc.file_version_id,
                        "chunk_id": candidate.chunk_id, "status": "under_review",
                        "reason": "conflicting_proposals", "proposals": [asdict(previous), asdict(candidate)],
                    })
            if not internal and (index % 10 == 0 or index == len(classified)):
                print(f"  mapping     LINKS    document={doc.id} chunks={index} total={len(classified)}", flush=True)

    if internal:
        collect(map(request, classified))
    else:
        workers = max(1, min(8, int(ctx.settings.get('runtime', {}).get('llm_workers', 4))))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            collect(pool.map(request, classified))
    return list(candidates.values())
