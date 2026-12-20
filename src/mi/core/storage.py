"""Local pilot storage and the interfaces used by the pipeline stages."""

from __future__ import annotations

import json
import os
import re
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict, is_dataclass
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, ContextManager, Protocol

from mi.core.config import PROJECT_ROOT
from mi.core.models import Document
from mi.core.status import DocStatus, SourceType, ValidationOutcome, ValueType
from mi.core.stubs import not_designed


def _json_default(value):
    if is_dataclass(value):
        return asdict(value)
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"cannot store {type(value).__name__}")


def encode(value) -> str:
    return json.dumps(value, default=_json_default, ensure_ascii=False, sort_keys=True, allow_nan=False)


class ObjectStore(Protocol):
    def put(self, key: str, data: bytes) -> None: ...
    def get(self, key: str) -> bytes: ...
    def exists(self, key: str) -> bool: ...


class MetadataStore(Protocol):
    def close(self) -> None: ...
    def add_document(self, doc: Document) -> None: ...
    def save_document(self, doc: Document) -> None: ...
    def get_document(self, doc_id: str) -> Document: ...
    def documents_with_status(self, status: DocStatus) -> list[Document]: ...
    def set_status(self, doc_id: str, status: DocStatus) -> None: ...
    def all_documents(self) -> list[Document]: ...
    def transaction(self) -> ContextManager[None]: ...
    def put_record(self, collection: str, key: str, value: Any) -> None: ...
    def get_record(self, collection: str, key: str) -> Any: ...
    def records(self, collection: str) -> list[Any]: ...
    def history(self, collection: str, key: str) -> list[Any]: ...


class InMemoryObjectStore:
    """Write-once: an existing key cannot be overwritten."""

    def __init__(self) -> None:
        self._objects: dict[str, bytes] = {}

    def put(self, key: str, data: bytes) -> None:
        if key in self._objects:
            raise ValueError(f"object '{key}' already exists; originals are write-once")
        self._objects[key] = data

    def get(self, key: str) -> bytes:
        return self._objects[key]

    def exists(self, key: str) -> bool:
        return key in self._objects


class LocalObjectStore:
    """Publish complete original files with an atomic, write-once hard link."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        parts = key.split("/")
        if any(not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", p) or p.endswith(".") for p in parts):
            raise ValueError(f"invalid original key: {key!r}")
        return self.root.joinpath(*parts)

    def put(self, key: str, data: bytes) -> None:
        target = self._path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=target.parent, delete=False) as file:
            temporary = Path(file.name)
        try:
            with temporary.open("wb") as file:
                file.write(data)
                file.flush()
                os.fsync(file.fileno())
            os.link(temporary, target)
        except FileExistsError as exc:
            raise ValueError(f"object '{key}' already exists; originals are write-once") from exc
        finally:
            temporary.unlink(missing_ok=True)

    def get(self, key: str) -> bytes:
        try:
            return self._path(key).read_bytes()
        except FileNotFoundError as exc:
            raise KeyError(key) from exc

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()


class SqliteMetadataStore:
    """Append changed values and expose their latest revision by stable key."""

    def __init__(self, path: Path | str) -> None:
        self._db = sqlite3.connect(path, timeout=30, isolation_level=None)
        self._db.execute("""
            CREATE TABLE IF NOT EXISTS records (
                revision INTEGER PRIMARY KEY, collection TEXT NOT NULL, key TEXT NOT NULL,
                payload TEXT NOT NULL, recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        self._db.execute("CREATE INDEX IF NOT EXISTS by_key ON records(collection, key, revision)")

    def close(self) -> None:
        self._db.close()

    @contextmanager
    def transaction(self):
        if self._db.in_transaction:
            yield
            return
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self._db.commit()
        except BaseException:
            self._db.rollback()
            raise

    def put_record(self, collection: str, key: str, value: Any) -> None:
        payload = encode(value)
        self._db.execute("""
            INSERT INTO records(collection, key, payload)
            SELECT ?, ?, ? WHERE ? IS NOT (
                SELECT payload FROM records WHERE collection = ? AND key = ?
                ORDER BY revision DESC LIMIT 1
            )
        """, (collection, key, payload, payload, collection, key))

    def get_record(self, collection: str, key: str) -> Any:
        row = self._db.execute("""
            SELECT payload FROM records WHERE collection = ? AND key = ? ORDER BY revision DESC LIMIT 1
        """, (collection, key)).fetchone()
        return json.loads(row[0]) if row else None

    def records(self, collection: str) -> list[Any]:
        rows = self._db.execute("""
            SELECT payload FROM records WHERE revision IN (
                SELECT max(revision) FROM records WHERE collection = ? GROUP BY key
            ) ORDER BY key
        """, (collection,))
        return [json.loads(row[0]) for row in rows]

    def history(self, collection: str, key: str) -> list[Any]:
        rows = self._db.execute("""
            SELECT payload FROM records WHERE collection = ? AND key = ? ORDER BY revision
        """, (collection, key))
        return [json.loads(row[0]) for row in rows]

    @staticmethod
    def _decode_doc(data: dict) -> Document:
        data["created_at"] = datetime.fromisoformat(data["created_at"])
        for field, enum in (("status", DocStatus), ("source_type", SourceType),
                            ("value_type", ValueType), ("validation", ValidationOutcome)):
            if data.get(field) is not None:
                data[field] = enum(data[field])
        return Document(**data)

    def add_document(self, doc: Document) -> None:
        with self.transaction():
            if self.get_record("documents", doc.id) is not None:
                raise ValueError(f"document '{doc.id}' already exists")
            self.save_document(doc)

    def save_document(self, doc: Document) -> None:
        self.put_record("documents", doc.id, doc)

    def get_document(self, doc_id: str) -> Document:
        data = self.get_record("documents", doc_id)
        if data is None:
            raise KeyError(doc_id)
        return self._decode_doc(data)

    def documents_with_status(self, status: DocStatus) -> list[Document]:
        return [doc for doc in self.all_documents() if doc.status == status]

    def set_status(self, doc_id: str, status: DocStatus) -> None:
        with self.transaction():
            doc = self.get_document(doc_id)
            doc.status = status
            self.save_document(doc)

    def all_documents(self) -> list[Document]:
        return [self._decode_doc(row) for row in self.records("documents")]


class InMemoryMetadataStore(SqliteMetadataStore):
    def __init__(self) -> None:
        super().__init__(":memory:")


class HdfsObjectStore:
    def __init__(self, settings: dict[str, Any]) -> None:
        raise not_designed("core.storage", "HDFS object store")


class HiveMetadataStore:
    def __init__(self, settings: dict[str, Any]) -> None:
        raise not_designed("core.storage", "Hive / Impala metadata store")


def build_stores(settings: dict[str, Any]) -> tuple[MetadataStore, ObjectStore]:
    config = settings.get("storage", {})
    backend = config.get("backend", "memory")
    if backend == "memory":
        return InMemoryMetadataStore(), InMemoryObjectStore()
    if backend == "local":
        root = PROJECT_ROOT / config.get("directory", "var/pilot")
        root.mkdir(parents=True, exist_ok=True)
        return SqliteMetadataStore(root / "metadata.sqlite3"), LocalObjectStore(root / "originals")
    if backend == "hadoop":
        return HiveMetadataStore(settings), HdfsObjectStore(settings)
    raise ValueError(f"unknown storage backend: {backend}")
