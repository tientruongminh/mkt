"""Read committed Market Intelligence v1 Parquet releases."""

from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
from urllib.parse import urlsplit

import pyarrow as pa
import pyarrow.parquet as pq


VERSION = 1

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}")

_HASH = re.compile(r"[0-9a-f]{64}")

_CELL_FIELDS = dict.fromkeys(("company_id", "indicator_id", "period"), pa.string())

SCHEMAS = {
    "observations": pa.schema([("id", pa.string()), *_CELL_FIELDS.items(), ("value", pa.float64()),
                               ("display", pa.string()), ("unit", pa.string()), ("qualifier", pa.string()),
                               ("status", pa.string())]),
    "documents": pa.schema([("file_version_id", pa.string()), ("document_id", pa.string()),
                            ("sha256", pa.string()), ("title", pa.string()), ("publisher", pa.string()),
                            ("original_url", pa.string()), ("page_count", pa.int32())]),
    "lineage": pa.schema([("observation_id", pa.string()), ("file_version_id", pa.string()),
                          ("page", pa.int32()), ("quote", pa.string()), ("chunk_id", pa.string()),
                          ("decision_id", pa.string())]),
    "empty_cells": pa.schema([*_CELL_FIELDS.items(), ("reason", pa.string())]),
    "companies": pa.schema([("id", pa.string()), ("name", pa.string())]),
    "insights": pa.schema([("id", pa.string()), ("company_id", pa.string()), ("topic_id", pa.string()),
                           ("topic_label", pa.string()), ("report_period", pa.string()), ("summary", pa.string()),
                           ("quote", pa.string()), ("page", pa.int32()), ("document_id", pa.string()),
                           ("file_version_id", pa.string()), ("sha256", pa.string()), ("title", pa.string()),
                           ("publisher", pa.string()), ("review_id", pa.string())]),
}

class StorageError(RuntimeError):
    pass

def _hash(data):
    return sha256(data).hexdigest()

class LocalFiles:
    def __init__(self, root):
        self.root = Path(root)

    def get(self, name):
        return (self.root / name).read_bytes()

    def exists(self, name):
        return (self.root / name).exists()

    def markers(self):
        return [p.stem for p in (self.root / "v1/commits").glob("*.json") if p.is_file()]

    def children(self, name):
        path = self.root / name
        return [p.relative_to(self.root).as_posix() for p in path.iterdir()] if path.exists() else []

class HdfsFiles:
    def __init__(self, root):
        uri = urlsplit(root)
        parts = uri.path.strip("/").split("/")
        if (uri.scheme != "hdfs" or not re.fullmatch(r"[A-Za-z0-9_.-]+(?::[0-9]+)?", uri.netloc)
                or any(p in {".", ".."} or not re.fullmatch(r"[A-Za-z0-9_.-]+", p) for p in parts)
                or uri.query or uri.fragment):
            raise ValueError("HDFS root must be an explicit hdfs://nameservice/path URI")
        self.root = root.rstrip("/")

    @staticmethod
    def _run(*args, data=None, check=True):
        result = subprocess.run(["hdfs", "dfs", *args], input=data, capture_output=True, timeout=90)
        if check and result.returncode:
            raise StorageError(f"HDFS {args[0]} failed (exit {result.returncode})")
        return result

    def _path(self, name):
        return self.root + "/" + name

    def get(self, name):
        return self._run("-cat", self._path(name)).stdout

    def exists(self, name):
        result = self._run("-test", "-e", self._path(name), check=False)
        if result.returncode == 1 and not result.stderr:
            return False
        if result.returncode:
            raise StorageError("HDFS existence check failed")
        return True

    def markers(self):
        path = "v1/commits"
        if not self.exists(path):
            return []
        listing = self._run("-ls", "-C", self._path(path)).stdout.decode("utf-8")
        return [PurePosixPath(line.strip()).stem for line in listing.splitlines()
                if line.strip().endswith(".json")]

    def children(self, name):
        if not self.exists(name):
            return []
        lines = self._run('-ls', '-C', self._path(name)).stdout.decode('utf-8').splitlines()
        return [name + '/' + PurePosixPath(line.strip()).name for line in lines if line.strip()]

def pdf_key(digest):
    if not _HASH.fullmatch(digest):
        raise ValueError("invalid PDF SHA-256")
    return f"v1/originals/sha256/{digest}.pdf"

def _marker_key(batch_id):
    if not _ID.fullmatch(batch_id):
        raise KeyError(batch_id)
    return f"v1/commits/{batch_id}.json"

def read_marker(files, batch_id):
    key = _marker_key(batch_id)
    if not files.exists(key):
        raise KeyError(batch_id)
    marker = json.loads(files.get(key))
    if (marker["schema_version"] != VERSION or marker["batch_id"] != batch_id
            or not re.fullmatch(r"[0-9a-f]{32}", marker["release"])
            or set(marker["tables"]) | {"insights"} != set(SCHEMAS)):
        raise StorageError("invalid commit marker")
    return marker

def latest_marker(files):
    markers = (read_marker(files, batch_id) for batch_id in files.markers() if _ID.fullmatch(batch_id))
    return max(markers, key=lambda m: (datetime.fromisoformat(m["completed_at"]), m["batch_id"]), default=None)

def read_table(files, marker, name):
    expected = marker["tables"][name]
    data = files.get(f"v1/releases/{marker['release']}/{name}/part-0.parquet")
    if _hash(data) != expected["sha256"]:
        raise StorageError(f"table checksum mismatch: {name}")
    table = pq.read_table(pa.BufferReader(data))
    if table.schema != SCHEMAS[name] or table.num_rows != expected["rows"]:
        raise StorageError(f"table schema or count mismatch: {name}")
    return table.to_pylist()
