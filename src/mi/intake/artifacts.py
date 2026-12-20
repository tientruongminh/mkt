"""Artifact serialization over the shared object store."""

import json
from dataclasses import asdict, is_dataclass
from datetime import datetime
from hashlib import sha256


def json_default(value):
    if isinstance(value, datetime):
        return value.isoformat()
    if is_dataclass(value):
        return asdict(value)
    raise TypeError(f"Cannot serialize {type(value).__name__}")


def json_bytes(value):
    return json.dumps(value, default=json_default, ensure_ascii=False,
                      separators=(",", ":")).encode("utf-8")


def put_once(store, key, data):
    if not store.exists(key):
        try:
            store.put(key, data)
        except (FileExistsError, ValueError):
            if not store.exists(key):
                raise


def current(ctx, doc):
    version = ctx.store.get_record("file_versions", doc.file_version_id)
    if version is None:
        raise ValueError(f"No file version for {doc.id}")
    return version


def save_evidence(ctx, doc, version, payload):
    data = json_bytes(payload)
    key = f"evidence/{version['version_id']}/{sha256(data).hexdigest()}.json"
    put_once(ctx.objects, key, data)
    version["evidence_key"] = key
    ctx.store.put_record("file_versions", doc.file_version_id, version)


def load_evidence(ctx, doc):
    return json.loads(ctx.objects.get(current(ctx, doc)["evidence_key"]))
