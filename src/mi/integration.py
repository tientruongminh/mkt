"""Connect the retrieval/extraction and verification artifacts to the local pilot."""

from datetime import date, datetime

from mi.core.models import VerifiedFact
from mi.core.status import DocStatus, FigureDecision, SourceType, ValueType
from mi.mapping.records import get_facts, key, read_batch
from mi.verify.review_queue import decide


def _source_kind(ctx, doc):
    if doc.is_internal:
        return ValueType.INTERNAL
    target = ctx.reference.entities.get(doc.claimed.get("company_id"))
    if target is None and len(doc.entity_ids) == 1:
        target = ctx.reference.entities.get(doc.entity_ids[0])
    publisher = (doc.publisher or "").casefold()
    known = {
        SourceType.AUDITED_FS: ValueType.AUDITED,
        SourceType.RATING_REPORT: ValueType.RATING,
        SourceType.BROKER_RESEARCH: ValueType.ANALYST,
        SourceType.NEWS: ValueType.PRESS,
    }
    if doc.source_type in known:
        return known[doc.source_type]
    if target:
        parent = ctx.reference.entities.get(target.parent)
        for entity, value_type in ((target, ValueType.COMPANY), (parent, ValueType.PARENT)):
            if entity and any(name and name.casefold() == publisher
                              for name in (entity.name, entity.legal_name_vi, *entity.aliases)):
                return value_type
    return ValueType.UNVERIFIED


def _period(candidate):
    if not candidate["period_end"] or not candidate["period_type"]:
        return None
    try:
        end = date.fromisoformat(candidate["period_end"])
    except ValueError:
        return None
    kind = candidate["period_type"]
    if kind == "Q":
        kind = f"Q{(end.month - 1) // 3 + 1}"
    elif kind == "YTD":
        return f"YTD {end:%Y-%m}"
    return f"{kind}{end.year}"


def _save_figure(ctx, candidate, fact):
    chunk = ctx.store.get_record("chunks", candidate["chunk_id"]) or {}
    row = candidate | {
        "period": _period(candidate), "decision": fact.decision, "reason": fact.note or
        "; ".join(fact.reasons) or "mechanical verification",
        "reviewer": fact.reviewer, "decision_id": fact.id, "dictionary_version": fact.dictionary_version,
        "anchor": chunk.get("web_anchor") or chunk.get("anchor"),
    }
    if candidate.get("range_end") is not None:
        row |= {"range": [candidate["value"], candidate["range_end"]], "value": None}
    ctx.store.put_record("figure_decisions", candidate["id"], row)
    ctx.store.put_record("verification_decisions", candidate["id"], fact)


def checkpoint(ctx, stage, doc):
    if stage == "validation" and (doc.value_type is None or (
            doc.value_type == ValueType.UNVERIFIED and doc.claimed.get("company_id") == "other")):
        doc.value_type = _source_kind(ctx, doc)
    if stage != "verify" or not ctx.objects.exists(key(ctx, doc, "decisions")):
        return
    candidates = {row["id"]: row for row in read_batch(ctx, doc, "candidates")}
    for fact in get_facts(ctx, doc):
        if ctx.store.get_record("verification_decisions", fact.candidate_id) is None:
            candidate = candidates[fact.candidate_id]
            ctx.store.put_record("candidates", fact.candidate_id, candidate)
            _save_figure(ctx, candidate, fact)


def revise(ctx, candidate_id, decision_id, outcome, reviewer, note, *, actor_kind="human"):
    with ctx.store.transaction():
        current = ctx.store.get_record("verification_decisions", candidate_id)
        if current is None or current["id"] != decision_id:
            raise ValueError("candidate has no matching current decision")
        candidate = ctx.store.get_record("candidates", candidate_id)
        doc = ctx.store.get_document(candidate["document_id"])
        if doc.file_version_id != candidate["file_version_id"] or doc.status not in {
            DocStatus.VERIFIED, DocStatus.PUBLISHED,
        }:
            raise ValueError("candidate does not belong to the currently verified document version")
        current["checked_on"] = datetime.fromisoformat(current["checked_on"])
        updated = decide(VerifiedFact(**current), FigureDecision(outcome), reviewer=reviewer, note=note)
        _save_figure(ctx, candidate, updated)
        ctx.log.record("verify", candidate_id, outcome, note, actor=f"{actor_kind}:{reviewer}",
                       decision_id=updated.id, previous_decision_id=decision_id)
    return updated

