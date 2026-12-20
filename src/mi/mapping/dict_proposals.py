"""Log variants for dictionary-owner review."""

VARIANTS = {
    "problem_loans": "npl_ratio",
    "adjusted_npl": "npl_ratio",
    "charge_off_ratio": "write_offs",
    "credit_cost_ratio": "provision_expense",
}


def propose(ctx, candidates):
    for candidate in candidates:
        if candidate.definition_id in VARIANTS:
            ctx.log.record(
                "mapping", candidate.id, "dictionary_proposal", candidate.definition_id,
                metric=candidate.metric, evidence_id=candidate.chunk_id,
                dictionary_version=candidate.dictionary_version,
            )
