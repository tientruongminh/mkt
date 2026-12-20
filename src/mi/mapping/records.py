"""Immutable stage batches over C's object-store interface."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from datetime import datetime

from mi.core.models import Chunk, VerifiedFact


def _json_default(value):
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(type(value).__name__)


def stable_id(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode("utf-8")).hexdigest()


def key(ctx, doc, batch: str) -> str:
    version = None if batch == "chunks" else ctx.reference.dictionary_version
    return f"mi-evidence/{batch}/{stable_id(doc.id, doc.file_version_id, version)}.json"


def write_batch(ctx, doc, batch: str, rows: list[dict]) -> None:
    path = key(ctx, doc, batch)
    payload = json.dumps(rows, ensure_ascii=False, default=_json_default, sort_keys=True).encode("utf-8")
    if not ctx.objects.exists(path):
        try:
            ctx.objects.put(path, payload)
            return
        except (ValueError, FileExistsError):
            if not ctx.objects.exists(path):
                raise
    if ctx.objects.get(path) != payload:
        raise ValueError(f"immutable {batch} batch differs for {doc.id}")


def read_batch(ctx, doc, batch: str) -> list[dict]:
    return json.loads(ctx.objects.get(key(ctx, doc, batch)))


def put_chunks(ctx, doc, chunks: list[Chunk]) -> None:
    """A can use this adapter until C supplies store.list_chunks(document_id, version_id)."""
    write_batch(ctx, doc, "chunks", [asdict(chunk) for chunk in chunks])


def get_chunks(ctx, doc) -> list[Chunk]:
    reader = getattr(ctx.store, "list_chunks", None)
    if reader is not None:
        return list(reader(doc.id, doc.file_version_id))
    return [Chunk(**row) for row in read_batch(ctx, doc, "chunks")]


def get_facts(ctx, doc) -> list[VerifiedFact]:
    facts = []
    for row in read_batch(ctx, doc, "decisions"):
        row["checked_on"] = datetime.fromisoformat(row["checked_on"])
        facts.append(VerifiedFact(**row))
    return facts
