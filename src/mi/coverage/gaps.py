"""Calculate expected-report gaps and the reasons for empty UI cells."""

from collections import defaultdict
from datetime import datetime
import re

from mi.core.models import utcnow
from mi.core.status import DocStatus, EmptyCellReason as Reason

_CHECKED = {DocStatus.ACCEPTED, DocStatus.MAPPED, DocStatus.VERIFIED, DocStatus.PUBLISHED}


def document_key(doc):
    kind = doc.claimed.get("type") or doc.claimed.get("report_type") or doc.source_type
    period = doc.period or doc.claimed.get("focus_period") or doc.claimed.get("period")
    primary = doc.claimed.get("company_id") or doc.claimed.get("entity")
    companies = [primary] if primary else doc.entity_ids
    return [(company, kind, period) for company in companies if company and kind and period]


def _attempts(ctx):
    latest = {}
    for attempt in ctx.store.records("search_attempts"):
        stamp = datetime.fromisoformat(attempt["searched_at"])
        if stamp.tzinfo is None:
            raise ValueError("searched_at must include a timezone")
        for source in attempt["sources"]:
            key = (attempt["company_id"], attempt["report_type"], attempt["period"], source["id"])
            current = (stamp, attempt["id"], source)
            if key not in latest or current[:2] > latest[key][:2]:
                latest[key] = current
    return {key: value[2] for key, value in latest.items()}


def _reason(row, observed, latest, metric=None):
    key = row["company_id"], row["report_type"], row["period"]
    checks = [latest.get((*key, source), {}) for source in row["required_sources"]]
    outcomes = {check.get("outcome") for check in checks}
    if DocStatus.HELD in observed:
        return Reason.UNDER_REVIEW
    if DocStatus.NOT_ACCESSIBLE in observed or "not_accessible" in outcomes or "error" in outcomes:
        return Reason.NOT_ACCESSIBLE
    if row.get("due_on") and utcnow().date() < row["due_on"] and not observed and "found" not in outcomes:
        return Reason.NOT_YET_DUE
    if metric is not None:
        negative = all(
            check.get("outcome") == "not_found"
            or (check.get("outcome") == "found" and metric in check.get("no_disclosure_metrics", []))
            for check in checks
        )
        if checks and negative and (not (_CHECKED & observed) or "found" in outcomes):
            return Reason.NO_DISCLOSURE_FOUND
    elif checks and outcomes == {"not_found"}:
        return Reason.NO_DISCLOSURE_FOUND
    if "found" in outcomes or observed & {DocStatus.SUBMITTED, DocStatus.QUEUED, DocStatus.FETCHED,
                                         DocStatus.EXTRACTED, DocStatus.MAPPED}:
        return Reason.UNDER_REVIEW
    return Reason.NOT_SEARCHED


def compare(ctx, expected: list[dict]) -> list[dict]:
    observed = defaultdict(set)
    failures = defaultdict(list)
    for doc in ctx.store.all_documents():
        if not doc.is_internal:
            for key in document_key(doc):
                observed[key].add(doc.status)
                if doc.status == DocStatus.NOT_ACCESSIBLE:
                    failure = ctx.store.get_record("retrieval_results", doc.id) or {}
                    failures[key].append({"document_id": doc.id, "url": doc.url, "error": failure.get("error")})
    latest = _attempts(ctx)
    output = []
    for row in expected:
        key = row["company_id"], row["report_type"], row["period"]
        if observed[key] & _CHECKED:
            continue
        gap = {k: row[k] for k in ("company_id", "report_type", "period", "required_sources")}
        output.append(gap | {"reason": _reason(row, observed[key], latest).value,
                             "retrieval_failures": failures[key]})
    return output


def send_to_collector(ctx, gaps: list[dict]) -> None:
    ctx.store.put_record("coverage", "collector_gaps", gaps)


def collector_gaps(ctx) -> list[dict]:
    return ctx.store.get_record("coverage", "collector_gaps") or []


def empty_cells(ctx, cells: list[dict], facts: list[dict], expected: list[dict]) -> list[dict]:
    companies = sorted({ctx.reference.benchmark().id, *(entity.id for entity in ctx.reference.competitors())})
    periods = set(ctx.settings.get("coverage", {}).get("periods", []))
    published = {(cell["company"], cell["metric"], cell["period"]) for cell in cells}
    periods.update(period for _, _, period in published)
    periods.update(row["period"] for row in expected)
    reports = defaultdict(list)
    for row in expected:
        reports[row["company_id"], row["period"]].append(row)
    observed = defaultdict(set)
    general = defaultdict(set)
    for doc in ctx.store.all_documents():
        if not doc.is_internal:
            for key in document_key(doc):
                observed[key].add(doc.status)
                general[key[0], key[2]].add(doc.status)
    attempts = _attempts(ctx)
    review = {(row["company_id"], row["metric"], row["period"]) for row in facts
              if row["decision"] == "under_review"}
    periods.update(key[2] for key in review if key[2])
    periods.update(period for _, period in general)
    first_year = int(ctx.settings.get("project", {}).get("period_from", "FY2023")[2:])
    periods = {period for period in periods if (year := re.search(r"20\d{2}", period))
               and int(year[0]) >= first_year}
    rows = []
    for company in companies:
        for metric in sorted(ctx.reference.indicators):
            for period in sorted(periods):
                key = company, metric, period
                if key in published:
                    continue
                required = reports[company, period]
                reasons = {
                    _reason(row, observed[company, row["report_type"], period], attempts, metric)
                    for row in required
                }
                observed_pair = general[company, period]
                if key in review or Reason.UNDER_REVIEW in reasons or DocStatus.HELD in observed_pair:
                    reason = Reason.UNDER_REVIEW
                elif Reason.NOT_ACCESSIBLE in reasons or DocStatus.NOT_ACCESSIBLE in observed_pair:
                    reason = Reason.NOT_ACCESSIBLE
                elif reasons in ({Reason.NO_DISCLOSURE_FOUND}, {Reason.NOT_YET_DUE}):
                    reason = next(iter(reasons))
                else:
                    reason = Reason.NOT_SEARCHED
                rows.append({"company": company, "metric": metric, "period": period, "reason": reason.value})
    return rows


def record_search(ctx, attempt: dict) -> None:
    """Store the collector's source-by-source result with a stable attempt ID."""
    ctx.store.put_record("search_attempts", attempt["id"], attempt)
