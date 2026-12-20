"""M2 - Reference bundle loaded once per run, plus consistency checks of the config files."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from mi.core.config import load_yaml
from mi.core.models import Entity, Indicator, IndicatorCompetitorProfile, Source, Topic
from mi.core.status import EntityRole, SourceType
from mi.reference.entities import load_entities
from mi.reference.indicator_competitor import load_profiles
from mi.reference.indicators import load_indicators, load_topics


@dataclass
class Reference:
    entities: dict[str, Entity]
    topics: dict[str, Topic]
    indicators: dict[str, Indicator]
    profiles: list[IndicatorCompetitorProfile]
    sources: list[Source]
    dictionary_version: str = "unversioned"

    def competitors(self, active_only: bool = True) -> list[Entity]:
        return [e for e in self.entities.values()
                if e.role == EntityRole.COMPETITOR and (e.active or not active_only)]

    def benchmark(self) -> Entity:
        return next(e for e in self.entities.values() if e.role == EntityRole.BENCHMARK)

    def check(self) -> list[str]:
        """Referential checks between config files. Returns a list of problems (empty = OK)."""
        problems: list[str] = []
        benchmarks = [e for e in self.entities.values() if e.role == EntityRole.BENCHMARK]
        if len(benchmarks) != 1:
            problems.append(f"expected exactly one benchmark entity, found {len(benchmarks)}")
        for e in self.entities.values():
            if e.role == EntityRole.COMPETITOR and e.parent and e.parent not in self.entities:
                problems.append(f"entity {e.id}: parent '{e.parent}' is not a registered entity")
        for t in self.topics.values():
            for ind in t.indicator_ids:
                if ind not in self.indicators:
                    problems.append(f"topic {t.id}: unknown indicator '{ind}'")
        for ind in self.indicators.values():
            if ind.topic_id not in self.topics:
                problems.append(f"indicator {ind.id}: unknown topic '{ind.topic_id}'")
        for p in self.profiles:
            if p.topic_id not in self.topics:
                problems.append(f"profile: unknown topic '{p.topic_id}'")
            if p.entity_id not in self.entities:
                problems.append(f"profile {p.topic_id}: unknown entity '{p.entity_id}'")
        return problems


def load_reference(config_dir: Path | None = None) -> Reference:
    sources_raw = load_yaml("sources.yaml", config_dir).get("sources", [])
    dictionary = load_yaml("indicators.yaml", config_dir)
    return Reference(
        entities=load_entities(load_yaml("entities.yaml", config_dir)),
        topics=load_topics(dictionary),
        indicators=load_indicators(dictionary),
        profiles=load_profiles(load_yaml("indicator_competitor.yaml", config_dir)),
        sources=[Source(domain=s["domain"], publisher=s["publisher"],
                        source_type=SourceType(s["source_type"]), access=s["access"]) for s in sources_raw],
        dictionary_version=dictionary.get("version", "unversioned"),
    )
