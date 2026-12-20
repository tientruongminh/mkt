"""Infer document-level subject coverage from chunk-level evidence."""

from collections import Counter

from mi.core.status import EntityRole


def detect(ctx, doc, evidence):
    entities = Counter(chunk["inherited_entity_id"] for chunk in evidence["chunks"]
                       if chunk["inherited_entity_id"] and len(chunk["text"]) >= 25)
    subjects = [key for key, count in entities.most_common()
                if ctx.reference.entities[key].role in {EntityRole.BENCHMARK, EntityRole.COMPETITOR}]
    subject_hint = doc.claimed.get("company_id") or doc.claimed.get("entity")
    if subject_hint == "other":
        subject_hint = None
    # A parent bank's report covers its finance arm in a few passages (MBB report: 1959 MB vs 3 Mcredit).
    # Those passages are still useful (FE CREDIT results in VPBank's report); the caller sends only them on.
    ratio = float(ctx.settings.get("validation", {}).get("parent_dominance_ratio", 5))
    parent_of = {key: getattr(ctx.reference.entities[key], "parent", None) for key in subjects}
    parent_dominated = [key for key in subjects if parent_of[key] in entities
                        and entities[parent_of[key]] >= ratio * max(1, entities[key])]
    return {"subject_ids": subjects, "focus_entity_confirmed": not subject_hint or subject_hint in subjects,
            "mention_counts": dict(entities), "parent_dominated": parent_dominated}
