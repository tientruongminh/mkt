"""Append-only audit trail shared by the CLI jobs."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import uuid4

from mi.core.models import Decision
from mi.core.storage import MetadataStore


class DecisionLog:
    def __init__(self, store: MetadataStore | None = None) -> None:
        self.store = store
        self._entries: list[Decision] = []

    def record(self, stage: str, item_id: str, action: str, reason: str,
               actor: str = "code", **detail: Any) -> Decision:
        entry = Decision(stage=stage, item_id=item_id, action=action, reason=reason, actor=actor, detail=detail)
        if self.store is None:
            self._entries.append(entry)
        else:
            self.store.put_record("decisions", uuid4().hex, entry)
        return entry

    def entries(self, item_id: str | None = None) -> list[Decision]:
        entries = self._entries
        if self.store is not None:
            entries = [Decision(**(row | {"at": datetime.fromisoformat(row["at"])}))
                       for row in self.store.records("decisions")]
        return sorted((e for e in entries if item_id is None or e.item_id == item_id), key=lambda e: e.at)
