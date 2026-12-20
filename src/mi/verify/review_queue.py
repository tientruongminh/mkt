"""Create initial decisions and validate explicit analyst revisions."""

from dataclasses import asdict, replace

from mi.core.models import VerifiedFact, utcnow
from mi.core.status import FigureDecision
from mi.mapping.records import stable_id, write_batch


def route(ctx, doc, checked, conflicts):
    competing = {candidate_id: conflict["reason"] for conflict in conflicts
                 for candidate_id in conflict["candidate_ids"]}
    facts = []
    for figure, checks in checked:
        outcome = checks["outcome"]
        reasons = [value for check, value in checks.items() if check != "outcome"]
        if figure.id in competing:
            reasons.append(competing[figure.id])
        if outcome == "Exclude":
            decision = FigureDecision.EXCLUDED
        else:
            decision = FigureDecision.UNDER_REVIEW
            reasons.append("analyst_approval_required")
            if outcome == "Candidate" and figure.metric == "gross_loans" and figure.definition_id == "customer_loans":
                reasons.append("confirm_gross_net_and_portfolio")
            if figure.metric == "npl_ratio":
                reasons.append("confirm_source_definition_and_denominator")
            if figure.comparison_basis == "annual_series":
                reasons.append("confirm_growth_comparison_period")
        # Stable, replayable initial decision. A retry does not create a new analyst event.
        decision_id = stable_id(figure.id, decision, checks, reasons)
        facts.append(VerifiedFact(
            candidate_id=figure.id, verified=False, decision=decision, checks=checks,
            reasons=reasons, dictionary_version=figure.dictionary_version, id=decision_id,
            checked_on=utcnow(),
        ))
    write_batch(ctx, doc, "decisions", [asdict(fact) for fact in facts])
    for fact in facts:
        ctx.log.record("verify", fact.candidate_id, fact.decision.value, ", ".join(fact.reasons),
                       decision_id=fact.id, dictionary_version=fact.dictionary_version)
    return facts


def decide(fact, decision: FigureDecision, *, reviewer: str, note: str):
    """Return an append-only revision for C to persist against the current decision ID."""
    decision = FigureDecision(decision)
    if not reviewer.strip() or not note.strip():
        raise ValueError("analyst reviewer and reason are required")
    if decision == FigureDecision.APPROVED and fact.checks.get("outcome") != "Candidate":
        raise ValueError("correct evidence and re-run verification before approval")
    return replace(
        fact, id=stable_id(fact.id, decision, reviewer, note), previous_decision_id=fact.id,
        decision=decision, verified=decision == FigureDecision.APPROVED, reviewer=reviewer,
        note=note, checked_on=utcnow(), reasons=[note],
    )
