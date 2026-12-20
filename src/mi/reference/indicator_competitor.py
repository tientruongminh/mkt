"""M2 - Dictionary level 2: Indicator x Competitor profiles.

Purpose: for each topic, how each competitor discloses it (where, which scope, comparable with HCVN or not).
Input:   config/indicator_competitor.yaml (topic first, then entity)
Output:  IndicatorCompetitorProfile objects; also the source of the UI `comparable` block.

RESEARCH TODO
- Fill usual_sources and expected_scope per competitor from the baseline.
- Agree the list of `disclosed` values (via_parent, estimate_only, lagging, reference, ...).
- Rules that turn a profile into a comparability flag (today copied by hand from the prototype).
"""

from __future__ import annotations

from typing import Any

from mi.core.models import IndicatorCompetitorProfile
from mi.core.status import Comparability, EntityScope


def load_profiles(raw: dict[str, Any]) -> list[IndicatorCompetitorProfile]:
    profiles: list[IndicatorCompetitorProfile] = []
    for topic_id, by_entity in (raw.get("profiles") or {}).items():
        for entity_id, row in (by_entity or {}).items():
            comp = row.get("comparability") or [None, None, None]
            profiles.append(IndicatorCompetitorProfile(
                topic_id=topic_id,
                entity_id=entity_id,
                disclosed=row.get("disclosed", "unknown"),
                comparability=Comparability(comp[0]) if comp[0] else None,
                comparability_label=comp[1],
                comparability_note=comp[2],
                usual_sources=row.get("usual_sources", "TBD"),
                expected_scope=EntityScope(row.get("expected_scope", "unknown")),
            ))
    return profiles
