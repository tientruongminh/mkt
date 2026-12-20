"""Freeze selected observations and their source versions in a manual Brief."""

from __future__ import annotations

from uuid import uuid4

from mi.core.models import Snapshot
from mi.publish import editorial, sink


def freeze(ctx, label: str, created_by: str, obs_ids: list[str] | None = None) -> Snapshot:
    with ctx.store.transaction():
        edition = sink.read_batch(ctx)
        if edition is None:
            raise ValueError("a completed publication is required")
        content = editorial.load_editorial(ctx)
        selected = set(obs_ids if obs_ids is not None else content.get("obs_ids", []))
        if not label.strip() or not created_by.strip() or not selected:
            raise ValueError("label, author and selected observations are required")
        tables = edition["tables"]
        obs = [row for row in tables["obs"] if row["id"] in selected]
        if {row["id"] for row in obs} != selected:
            raise ValueError("selected observations must all belong to the completed edition")
        snapshot = Snapshot(id=f"brief-{uuid4().hex}", label=label, created_by=created_by,
                            payload={"batch": edition["batch"], "obs": obs,
                                     "docs": [row for row in tables["docs"] if row["id"] in {o["doc"] for o in obs}],
                                     "lineage": [row for row in tables["lineage"] if row["obs_id"] in selected]})
        ctx.store.put_record("snapshots", snapshot.id, snapshot)
    return snapshot
