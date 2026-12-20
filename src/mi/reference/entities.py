"""Entity registry and boundary-aware alias matching."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from mi.core.models import Entity
from mi.core.status import EntityRole


def load_entities(raw: dict[str, Any]) -> dict[str, Entity]:
    entities: dict[str, Entity] = {}
    for row in raw.get("entities", []):
        entity = Entity(
            id=row["id"], name=row["name"], role=EntityRole(row["role"]),
            tier=int(row.get("tier", 0)), active=bool(row.get("active", False)),
            legal_name_vi=row.get("legal_name_vi"), parent=row.get("parent"),
            aliases=list(row.get("aliases") or []),
        )
        if entity.id in entities:
            raise ValueError(f"duplicate entity id: {entity.id}")
        entities[entity.id] = entity
    return entities


def folded(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold().replace("đ", "d"))
    return " ".join("".join(ch for ch in text if not unicodedata.combining(ch)).split())


def contains_term(text: str, term: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(folded(term))}(?!\w)", text) is not None


def find_mentions(text: str, entities: dict[str, Entity]) -> list[str]:
    return list(mention_matches(folded(text), {eid: entity_pattern(entity) for eid, entity in entities.items()}))


def entity_pattern(entity: Entity) -> re.Pattern:
    aliases = {folded(alias) for alias in [entity.name, entity.legal_name_vi, *entity.aliases] if alias}
    terms = sorted(aliases, key=lambda alias: (-len(alias), alias))
    return re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, terms)) + r")(?!\w)")


def mention_matches(text: str, catalog: dict[str, re.Pattern]) -> dict[str, re.Match]:
    """Return entity matches in folded text, suppressing names nested in a longer alias."""
    matches = [(key, match) for key, pattern in catalog.items() for match in pattern.finditer(text)]
    found = {}
    for key, match in matches:
        if key not in found and not any(
            other_key != key and other.start() <= match.start() and other.end() >= match.end()
            and other.span() != match.span()
            for other_key, other in matches
        ):
            found[key] = match
    return found
