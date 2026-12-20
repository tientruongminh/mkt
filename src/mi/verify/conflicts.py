"""Flag multiple disclosures for analyst review without picking a preferred source."""

from collections import defaultdict

from mi.core.status import DocStatus
from mi.mapping.records import key
from mi.verify.checks import run_checks


def detect(ctx, checked):
    groups = defaultdict(list)
    current_ids = {f.id for f, _ in checked}
    doc_ids = {f.document_id for f, _ in checked}
    historical = []
    for doc in ctx.store.all_documents():
        if doc.id not in doc_ids and doc.status in {DocStatus.MAPPED, DocStatus.VERIFIED, DocStatus.PUBLISHED}:
            if ctx.objects.exists(key(ctx, doc, "candidates")):
                historical.extend(run_checks(ctx, doc))
    for figure, checks in [*checked, *historical]:
        if checks["outcome"] == "Exclude" or figure.value is None or not figure.period_end:
            continue
        cell = (figure.company_id, figure.metric, figure.period_type, figure.period_end,
                figure.comparison_basis, figure.entity_scope)
        groups[cell].append(figure)
    conflicts = []
    for group in groups.values():
        values = {(f.value, f.range_end, f.qualifier) for f in group}
        if len(values) > 1 and current_ids.intersection(f.id for f in group):
            conflicts.append({
                "candidate_ids": sorted(f.id for f in group),
                "underlying_source_ids": sorted({f.underlying_document_id or f.document_id for f in group}),
                "reason": "different_disclosures_check_definition_rounding_or_restatement",
            })
    return conflicts
