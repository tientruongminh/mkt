"""Evaluate each proposed figure against its original evidence and dictionary."""

from __future__ import annotations

import re
from datetime import date

from mi.core.models import CandidateFigure
from mi.core.status import EntityScope, ValueType
from mi.mapping.numbers import NUMBER_TOKEN, QUALIFIERS, parse
from mi.mapping.records import get_chunks, read_batch
from mi.reference.entities import find_mentions, folded

UNRELIABLE_METHODS = {"unknown", "manual_transcription", "ocr_unverified", "ocr_with_visual_transcription"}
_NPL_LABEL = re.compile(
    r"(?P<variant>\b(?:problem(?:atic)? loans?|adjusted (?:npl|non.performing loans?)|"
    r"no xau dieu chinh|special mention loans?|no nhom 2)\b)"
    r"|\b(?:npl|non.performing loans?|no xau)\b"
)


def _nonstandard_npl(figure, chunk):
    if not figure.raw_value:
        return False
    token = rf"(?<![\d.,]){re.escape(figure.raw_value)}(?!\d|[.,]\d)"
    amounts = list(re.finditer(token, figure.source_wording))
    if len(amounts) != 1:
        return False
    offset = figure.quote_start + amounts[0].start()
    # A short quote may start at the year or the number inside a comparison.
    # Read back to its label within the same sentence or table row.
    prefix = folded(re.split(r"[.;!?](?=\s)|\n", chunk.text[:offset])[-1])
    labels = list(_NPL_LABEL.finditer(prefix))
    if labels:
        label = labels[-1]
        tail = prefix[label.end():]
        if "%" in tail and not re.search(
            r"%\s*(?:\([^)]*$|(?:\([^)]*\)\s*)?(?:to|len|xuong)\s*$)", tail
        ):
            return False
        return label.group("variant") is not None
    row_labels = list(_NPL_LABEL.finditer(folded(chunk.row_label or "")))
    return len(row_labels) == 1 and row_labels[0].group("variant") is not None


def _position_ok(figure, chunk):
    if not figure.source_wording or chunk.document_id != figure.document_id:
        return False
    if not figure.file_version_id or figure.file_version_id != chunk.file_version_id:
        return False
    if figure.page != chunk.page_no or not ((chunk.page_no or 0) > 0 or chunk.web_anchor):
        return False
    if figure.quote_start is None or figure.quote_end is None:
        return False
    start, end = figure.quote_start, figure.quote_end
    return 0 <= start < end <= len(chunk.text) and chunk.text[start:end] == figure.source_wording


def _unit_ok(figure, chunk):
    # Accept source units surrounding their number (e.g. VND 62 trillion) or a structured unit label.
    raw = figure.raw_value
    if not raw or not figure.raw_unit:
        return False
    text = folded(figure.display_text)
    token = folded(raw)
    without_token = re.sub(rf"(?<![\d.,]){re.escape(token)}(?!\d|[.,]\d)", " ", text, count=1)
    unit = folded(figure.raw_unit)
    if without_token != text and re.search(rf"(?<!\w){re.escape(unit)}(?!\w)", folded(without_token)):
        return True
    label = folded(chunk.unit_label or "")
    return bool(re.search(rf"(?<!\w){re.escape(unit)}(?!\w)", label))


def _period_ok(figure, chunk):
    if not figure.period_type or not figure.period_end or not figure.period_evidence:
        return False
    label = folded(figure.period_evidence)
    context = folded(" ".join(filter(None, [figure.source_wording, chunk.period_label, chunk.column_label])))
    if label not in context:
        return False
    try:
        end = date.fromisoformat(figure.period_end)
        start = date.fromisoformat(figure.period_start) if figure.period_start else None
    except ValueError:
        return False
    if start and start > end:
        return False
    years = re.findall(r"(?<!\d)20\d{2}(?!\d)", label)
    if str(end.year) not in years and not re.search(rf"(?:q[1-4]|[1-4]q)[ -]?{end.year % 100:02}(?!\d)", label):
        return False
    if figure.period_type == "FY":
        return (end.month, end.day) == (12, 31) and (start is None or start == date(end.year, 1, 1))
    if figure.period_type == "Q":
        q = re.search(r"\bq([1-4])|\b([1-4])q", label)
        quarter_ends = [(3, 31), (6, 30), (9, 30), (12, 31)]
        return bool(q and (end.month, end.day) == quarter_ends[int(q[1] or q[2]) - 1])
    if figure.period_type == "1H":
        return (end.month, end.day) == (6, 30) and bool(re.search(r"\b(?:1h|h1|6m)\s*", label))
    return True


def _comparison_ok(figure, chunk):
    cues = {
        "YoY": r"year.over.year|\byoy\b|(?:higher than in|compared to|so voi|so cung ky)[^.;]*\b20\d{2}\b|so voi cung ky",
        "YTD": r"beginning of (?:the )?year|dau nam|\bytd\b",
        "QoQ": r"quarter.over.quarter|previous quarter|quy truoc|\bqoq\b",
        "CAGR": r"\bcagr\b|compound annual growth rate",
    }
    pattern = cues.get(figure.comparison_basis)
    quote = folded(" ".join(filter(None, [figure.source_wording, chunk.column_label, chunk.footnote])))
    evidence = folded(figure.comparison_evidence or "")
    return bool(pattern and evidence and evidence in quote and re.search(pattern, evidence))


def assess(ctx, figure, chunk):
    if not _position_ok(figure, chunk):
        return {"outcome": "Review", "evidence": "quote_or_location_unresolved"}
    quote = folded(figure.source_wording)
    context = folded(" ".join(filter(None, [figure.source_wording, chunk.row_label, chunk.footnote])))
    label = folded(figure.display_text)
    raw = figure.raw_value
    raw_ok = bool(raw and re.search(rf"(?<![\d.,+−-]){re.escape(folded(raw))}(?!\d|[.,]\d)", label)
                  and figure.display_text in figure.source_wording)
    if raw and not raw_ok:
        return {"outcome": "Review", "value": "value_token_unresolved"}

    metric = figure.metric
    scope = figure.entity_scope
    reasons = {}
    mentions = find_mentions(figure.source_wording, ctx.reference.entities)
    subject = chunk.inherited_entity_id or (mentions[0] if len(mentions) == 1 else None)
    if chunk.entity_scope == EntityScope.SECTOR and re.search(r"industry median|trung vi nganh", quote):
        subject = "sector"
    elif chunk.inherited_entity_id and len(mentions) == 1 and mentions[0] != chunk.inherited_entity_id:
        return {"outcome": "Review", "subject": "conflicting_subject_context"}
    if subject and subject != figure.company_id:
        return {"outcome": "Exclude", "subject": f"source_subject_is_{subject}"}
    if metric == "npl_ratio" and _nonstandard_npl(figure, chunk):
        return {"outcome": "Exclude", "definition": "nonstandard_npl"}
    if metric == "pre_tax_profit" and re.search(r"loi nhuan sau thue|profit after tax|after.tax profit", context):
        return {"outcome": "Exclude", "definition": "after_tax_profit"}
    if metric == "write_offs" and raw_ok and figure.raw_unit == "%":
        return {"outcome": "Exclude", "unit": "write_off_rate_not_amount"}
    if metric == "provision_expense":
        if raw_ok and figure.raw_unit == "%":
            return {"outcome": "Exclude", "unit": "credit_cost_ratio_not_amount"}
        if not raw and not NUMBER_TOKEN.search(quote) and re.search(r"reduce provision|giam chi phi du phong", quote):
            return {"outcome": "Exclude", "value": "no_disclosed_amount"}
    if metric in {"loan_growth", "disbursement_growth"} and re.search(r"aims? to|targets?|muc tieu|ke hoach", quote):
        return {"outcome": "Exclude", "definition": "management_target"}
    if metric == "disbursement" and raw_ok and re.search(r"million customers|trieu khach hang", label):
        return {"outcome": "Exclude", "unit": "customer_count_not_amount"}
    if figure.derived_from or figure.value_type in {ValueType.DERIVED, ValueType.TARGET}:
        return {"outcome": "Exclude", "definition": "not_a_disclosed_result"}

    if subject is None or figure.subject_id != subject:
        reasons["subject"] = "subject_unresolved"
    entity = ctx.reference.entities[figure.company_id]
    explicit_subsidiary = (
        chunk.entity_scope is None and scope == EntityScope.STANDALONE
        and mentions == [figure.company_id] and subject == figure.company_id
        and not re.search(r"consolidated|hop nhat|bank.only", quote)
    )
    if (scope == EntityScope.UNKNOWN or (scope != chunk.entity_scope and not explicit_subsidiary)
            or (entity.parent and scope in {EntityScope.BANK_ONLY, EntityScope.SECTOR})):
        reasons["scope"] = "scope_unresolved"
    if figure.value is None or not raw_ok or not _unit_ok(figure, chunk):
        reasons["unit"] = "value_or_unit_unresolved"
    elif ctx.reference.indicators[metric].unit != figure.unit:
        reasons["unit"] = "incompatible_unit"
    else:
        try:
            parsed = parse(raw, figure.raw_unit, chunk.language or ctx.store.get_document(figure.document_id).language)
        except (ValueError, ArithmeticError):
            parsed = None
        if parsed != (figure.value, figure.unit, figure.range_end):
            reasons["value"] = "normalization_mismatch"
        if metric == "npl_ratio" and not 0 <= figure.value <= (figure.range_end or figure.value) <= 100:
            reasons["value"] = "ratio_out_of_range"

    qualifier = folded(figure.raw_qualifier or "")
    if qualifier:
        if qualifier not in label or QUALIFIERS.get(qualifier) != figure.qualifier:
            reasons["qualifier"] = "qualifier_unresolved"
    elif raw and figure.qualifier != "range":
        # Flag an omitted bound next to the amount, allowing common unit prefixes.
        bounds = "|".join(re.escape(token) for token in sorted(QUALIFIERS, key=len, reverse=True))
        if re.search(rf"(?<!\w)(?:{bounds})\s*(?:vnd\s*)?{re.escape(folded(raw))}(?!\d)", quote):
            reasons["qualifier"] = "source_qualifier_omitted"

    if not _period_ok(figure, chunk):
        reasons["period"] = "source_period_unresolved"
    if metric in {"loan_growth", "disbursement_growth"}:
        if figure.period_type == "CAGR" or figure.comparison_basis == "CAGR":
            reasons["comparison"] = "cagr_separate_from_period_growth"
        elif (figure.comparison_basis == "annual_series" and chunk.column_label
              and re.fullmatch(r"20\d{2} 20\d{2}", chunk.column_label)):
            # The source provides the growth rate in a series of annual columns.
            # The grouping is evidence of context; its benchmark still needs confirmation.
            pass
        elif not _comparison_ok(figure, chunk):
            reasons["comparison"] = "growth_basis_unresolved"
    if metric == "gross_loans":
        if not re.search(r"gross (?:customer )?loans|du no gop", context):
            if figure.definition_id == "customer_loans" and "cho vay khach hang" in context:
                # Candidate at mapping, but the analyst must still confirm the gross basis.
                pass
            else:
                reasons["definition"] = "gross_net_or_portfolio_unresolved"
    if not figure.definition_id:
        reasons["definition"] = "source_definition_unresolved"
    if chunk.kind in {"table", "chart"} and not (
        chunk.row_label and chunk.column_label and chunk.unit_label
    ):
        reasons["structure"] = "unresolved_row_column_or_units"
    if chunk.extraction_method in UNRELIABLE_METHODS or (
        chunk.extraction_method == "ocr" and "ocr_confirmed" not in chunk.warnings
    ):
        reasons["extraction"] = "transcription_or_ocr_requires_review"
    for warning in chunk.warnings:
        if warning != "ocr_confirmed":
            reasons[f"evidence_{warning}"] = warning
    return {"outcome": "Review" if reasons else "Candidate", **reasons}


def run_checks(ctx, doc):
    chunks = {chunk.id: chunk for chunk in get_chunks(ctx, doc)}
    checked = []
    for row in read_batch(ctx, doc, "candidates"):
        figure = CandidateFigure(**row)
        chunk = chunks.get(figure.chunk_id)
        checks = assess(ctx, figure, chunk) if chunk else {
            "outcome": "Review", "evidence": "missing_chunk",
        }
        checked.append((figure, checks))
    return checked
