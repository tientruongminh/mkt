"""M2 - Dictionary level 1: topics and indicators (what).

Purpose: one definition per indicator, shared by all competitors.
Input:   config/indicators.yaml (topic ids match the UI prototype)
Output:  Topic and Indicator objects.

RESEARCH TODO
- Owner-approved definition, unit, stock/flow, period type for every indicator.
- VI/EN wordings and synonyms (e.g. "nợ xấu", "nợ nhóm 3-5", "NPL").
- Definition variants (Circular 31 groups 3-5, FiinRatings appendix, VIS "problem loans").
- Governance: proposal -> owner approval -> new version with effective date (never silent changes).
"""

from __future__ import annotations

from typing import Any

from mi.core.models import Indicator, Topic
from mi.core.stubs import not_designed


def load_topics(raw: dict[str, Any]) -> dict[str, Topic]:
    topics: dict[str, Topic] = {}
    for row in raw.get("topics", []):
        topics[row["id"]] = Topic(
            id=row["id"],
            label_en=row["label_en"],
            label_vi=row["label_vi"],
            indicator_ids=list(row.get("indicators") or []),
            rules=[(r[0], r[1]) for r in row.get("rules") or []],
        )
    return topics


def load_indicators(raw: dict[str, Any]) -> dict[str, Indicator]:
    indicators: dict[str, Indicator] = {}
    for row in raw.get("indicators", []):
        indicators[row["id"]] = Indicator(
            id=row["id"],
            topic_id=row["topic"],
            label_en=row["label_en"],
            label_vi=row["label_vi"],
            unit=str(row["unit"]),
            measure=row["measure"],
            status=row.get("status", "draft"),
            definition=row.get("definition", "TBD"),
            synonyms_vi=list(row.get("synonyms_vi") or []),
            synonyms_en=list(row.get("synonyms_en") or []),
            time_basis=row.get("time_basis"),
            comparability=row.get("comparability"),
            exclusions_and_review=row.get("exclusions_and_review"),
            source_examples=row.get("source_examples"),
            matching_terms=list(row.get("matching_terms") or []),
        )
    return indicators


def propose_change(indicator_id: str, proposal: dict[str, Any]) -> None:
    raise not_designed("reference.indicators", "dictionary change proposal and versioning")
