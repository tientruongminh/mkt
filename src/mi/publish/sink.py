"""Publish and read immutable completed editions of the UI tables."""

from __future__ import annotations

from hashlib import sha256

from mi.core.models import utcnow
from mi.core.storage import encode
from mi.publish.ui_contract import TABLES, validate


def _write_table(ctx, batch_id, name, rows):
    ctx.store.put_record("publication_tables", f"{batch_id}:{name}", rows)


def write_tables(ctx, tables: dict[str, list[dict]]) -> dict:
    validate(tables)
    content = {name: tables[name] for name in sorted(tables)
               if name not in {"runs", "decision_log", "snapshots"} and (name != "insights" or tables[name])}
    fingerprint = sha256(encode(content).encode("utf-8")).hexdigest()
    batch_id = f"pilot-{fingerprint}"
    with ctx.store.transaction():
        batch = ctx.store.get_record("publication_batches", batch_id)
        if batch is None:
            for name in TABLES:
                _write_table(ctx, batch_id, name, tables.get(name, []))
            batch = {"id": batch_id, "completed_at": utcnow().isoformat(), "run_id": ctx.run_id,
                     "counts": {name: len(rows) for name, rows in tables.items()}}
            ctx.store.put_record("publication_batches", batch_id, batch)
        ctx.store.put_record("publication", "current", batch_id)
    return batch


def read_batch(ctx, batch_id: str | None = None) -> dict | None:
    if batch_id is None:
        batch_id = ctx.store.get_record("publication", "current")
    if batch_id is None:
        return None
    batch = ctx.store.get_record("publication_batches", batch_id)
    if batch is None:
        return None
    return {"batch": batch, "tables": {
        name: ctx.store.get_record("publication_tables", f"{batch_id}:{name}") or [] for name in TABLES
    }}
