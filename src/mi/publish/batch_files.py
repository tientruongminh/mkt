"""Immutable Parquet releases and commit markers for the read API."""

from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
from urllib.parse import urlsplit
from uuid import uuid4

import pymupdf
import pyarrow as pa
import pyarrow.parquet as pq

from mi.core.storage import encode
from mi.publish.ui_contract import validate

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
_GAP_REASONS = {"not_searched", "not_accessible", "under_review", "no_disclosure_found", "not_yet_due"}


class StorageError(RuntimeError):
    pass


def _hash(data):
    return sha256(data).hexdigest()


class LocalFiles:
    """Filesystem adapter for local acceptance. Uses a write-once atomic link."""

    def __init__(self, root):
        self.root = Path(root)

    def get(self, name):
        return (self.root / name).read_bytes()

    def exists(self, name):
        return (self.root / name).exists()

    def put(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(data)

    def promote(self, source, destination):
        target = self.root / destination
        target.parent.mkdir(parents=True, exist_ok=True)
        os.link(self.root / source, target)
        (self.root / source).unlink()

    def markers(self):
        return [p.stem for p in (self.root / "v1/commits").glob("*.json") if p.is_file()]


class HdfsFiles:
    """Use the existing Hadoop client configuration and authenticated identity."""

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

    def _mkdir_parent(self, name):
        self._run("-mkdir", "-p", self._path(str(PurePosixPath(name).parent)))

    def get(self, name):
        return self._run("-cat", self._path(name)).stdout

    def exists(self, name):
        result = self._run("-test", "-e", self._path(name), check=False)
        if result.returncode == 1 and not result.stderr:
            return False
        if result.returncode:
            raise StorageError("HDFS existence check failed")
        return True

    def put(self, name, data):
        self._mkdir_parent(name)
        self._run("-put", "-", self._path(name), data=data)

    def promote(self, source, destination):
        self._mkdir_parent(destination)
        if self.exists(destination):
            raise FileExistsError(destination)
        try:
            self._run("-mv", self._path(source), self._path(destination))
        except StorageError:
            if self.exists(destination):
                raise FileExistsError(destination) from None
            raise

    def markers(self):
        path = "v1/commits"
        if not self.exists(path):
            return []
        listing = self._run("-ls", "-C", self._path(path)).stdout.decode("utf-8")
        return [PurePosixPath(line.strip()).stem for line in listing.splitlines()
                if line.strip().endswith(".json")]


def pdf_key(digest):
    if not _HASH.fullmatch(digest):
        raise ValueError("invalid PDF SHA-256")
    return f"v1/originals/sha256/{digest}.pdf"


def _marker_key(batch_id):
    if not _ID.fullmatch(batch_id):
        raise KeyError(batch_id)
    return f"v1/commits/{batch_id}.json"


def _publish_file(files, name, data):
    pending = f"v1/pending/{uuid4().hex}"
    files.put(pending, data)
    files.promote(pending, name)


def _rows(edition, load_original, fixture_ids):
    tables = edition["tables"]
    validate(tables)
    companies = {row["id"]: row["name"] for row in tables["companies"]}
    docs = {row["id"]: row for row in tables["docs"]}
    evidence = {row["obs_id"]: row for row in tables["lineage"]}
    output = {name: [] for name in SCHEMAS}
    output["companies"] = [{"id": key, "name": label} for key, label in sorted(companies.items())]
    versions, originals, populated = {}, {}, set()

    for row in tables["obs"]:
        if not _ID.fullmatch(row["id"]):
            raise ValueError("invalid observation ID")
        loc = evidence[row["id"]]
        doc = docs[loc["file_version_id"]]
        digest = loc["sha256"]
        pdf_key(digest)
        url = urlsplit(doc["url"])
        if not doc["pdf"] or type(loc["page"]) is not int or url.scheme not in {"https", "http"} or not url.netloc:
            raise ValueError("v1 requires a source PDF with a 1-based page and an HTTP(S) source")
        if digest not in originals:
            data = load_original(loc)
            if _hash(data) != digest:
                raise ValueError("original PDF SHA-256 mismatch")
            with pymupdf.open(stream=data, filetype="pdf") as pdf:
                originals[digest] = data, pdf.page_count
        _, pages = originals[digest]
        if not any(page.get("page") == loc["page"] for page in doc["pages"]) or not 1 <= loc["page"] <= pages:
            raise ValueError("evidence page is outside its declared PDF version")
        file_version = {
            "file_version_id": doc["id"], "document_id": loc["document_id"],
            "sha256": digest, "title": doc["title"], "publisher": doc["publisher"],
            "original_url": doc["url"], "page_count": pages,
        }
        if versions.setdefault(doc["id"], file_version) != file_version:
            raise ValueError("conflicting metadata for a document version")
        key = (row["company"], loc["metric"], row["period"])
        if key in populated or key[0] not in companies or not loc["decision_id"]:
            raise ValueError("invalid or duplicate observation cell")
        populated.add(key)
        output["observations"].append({
            "id": row["id"], "company_id": key[0], "indicator_id": key[1], "period": key[2],
            "value": row["num"], "display": row["display"], "unit": loc["unit"], "qualifier": loc.get("qualifier"),
            "status": "test_fixture" if row["id"] in fixture_ids else "approved",
        })
        output["lineage"].append({
            "observation_id": row["id"], "file_version_id": doc["id"], "page": loc["page"],
            "quote": row["quote"], "chunk_id": loc["chunk_id"], "decision_id": loc["decision_id"],
        })
    output["documents"] = list(versions.values())
    insight_ids = set()
    for row in tables.get("insights", []):
        if (not _ID.fullmatch(row["id"]) or row["id"] in insight_ids or row["company_id"] not in companies
                or row["status"] != "approved" or not row.get("reviewer") or not row.get("review_id")):
            raise ValueError("insight must have a unique ID, company and approval")
        insight_ids.add(row["id"])
        digest = row["sha256"]
        pdf_key(digest)
        if digest not in originals:
            data = load_original(row)
            if _hash(data) != digest:
                raise ValueError("insight PDF SHA-256 mismatch")
            with pymupdf.open(stream=data, filetype="pdf") as pdf:
                originals[digest] = data, pdf.page_count
        if type(row["page"]) is not int or not 1 <= row["page"] <= originals[digest][1] or not row["quote"]:
            raise ValueError("insight requires an original PDF page and quote")
        output["insights"].append({key: row.get(key) for key in SCHEMAS["insights"].names})
    if fixture_ids - {row["id"] for row in output["observations"]}:
        raise ValueError("unknown test observation ID")
    for row in tables["empty_cells"]:
        key = row["company"], row["metric"], row["period"]
        if key in populated or key[0] not in companies or row["reason"] not in _GAP_REASONS:
            raise ValueError("invalid or duplicate empty cell")
        populated.add(key)
        output["empty_cells"].append(
            dict(zip(_CELL_FIELDS, key)) | {"reason": row["reason"]}
        )
    if not output["insights"]:
        del output["insights"]
    return output, originals


def publish(files, edition, load_original, *, fixture_ids=frozenset()):
    """Write a public batch, then expose it by promoting one immutable commit marker."""
    if not isinstance(files, LocalFiles) and (
        fixture_ids or any((row.get("reviewer") or "").startswith("fixture")
                           for row in edition["tables"].get("insights", []))
    ):
        raise ValueError("test fixtures belong in an isolated local acceptance store")
    batch = edition["batch"]
    batch_id = batch["id"]
    if batch_id == "latest":
        raise ValueError("latest is a reserved API alias")
    dest = _marker_key(batch_id)
    completed = datetime.fromisoformat(batch["completed_at"])
    if completed.tzinfo is None:
        raise ValueError("batch completion time must include its timezone")
    rows, originals = _rows(edition, load_original, fixture_ids)
    completed_at = completed.astimezone(timezone.utc).isoformat()
    identity = _hash(encode({"completed_at": completed_at, "tables": rows}).encode("utf-8"))

    def existing():
        marker = read_marker(files, batch_id)
        if marker["identity"] != identity:
            raise ValueError("batch ID already has different content")
        return marker

    if files.exists(dest):
        return existing()

    for digest, (data, _) in originals.items():
        name = pdf_key(digest)
        if not files.exists(name):
            try:
                _publish_file(files, name, data)
            except FileExistsError:
                pass
        if _hash(files.get(name)) != digest:
            raise StorageError("stored PDF SHA-256 mismatch")

    release = uuid4().hex
    manifest = {}
    for name, values in rows.items():
        blob = pa.BufferOutputStream()
        pq.write_table(pa.Table.from_pylist(values, schema=SCHEMAS[name]), blob, compression="snappy")
        data = blob.getvalue().to_pybytes()
        key = f"v1/releases/{release}/{name}/part-0.parquet"
        files.put(key, data)
        digest = _hash(data)
        if _hash(files.get(key)) != digest:
            raise StorageError(f"stored table checksum mismatch: {name}")
        manifest[name] = {"sha256": digest, "rows": len(values)}
    marker = {"schema_version": VERSION, "batch_id": batch_id, "completed_at": completed_at,
              "release": release, "identity": identity, "tables": manifest}
    try:
        _publish_file(files, dest, encode(marker).encode("utf-8"))
    except FileExistsError:
        return existing()
    return marker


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


def main():
    """Publish an existing pipeline export to HDFS or an explicit local Parquet store."""
    import argparse

    from mi.pipeline import build_context
    from mi.publish import gitlab_trigger

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--edition", required=True, type=Path)
    parser.add_argument("--state-dir", required=True, type=Path)
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--hdfs-root")
    target.add_argument("--local-root", type=Path)
    args = parser.parse_args()
    hdfs_root = args.hdfs_root or os.getenv("MI_HADOOP_ROOT")
    if not args.local_root and not hdfs_root:
        parser.error("--local-root, --hdfs-root or MI_HADOOP_ROOT is required")
    pages_trigger = gitlab_trigger.configuration() if not args.local_root else None
    files = LocalFiles(args.local_root) if args.local_root else HdfsFiles(hdfs_root)
    edition = json.loads(args.edition.read_text(encoding="utf-8"))
    ctx = build_context(False, state_dir=args.state_dir)
    try:
        from mi.publish.sink import read_batch

        edition["tables"].setdefault("insights", [])
        if read_batch(ctx, edition["batch"]["id"]) != edition:
            raise ValueError("edition must match a completed publication in the pipeline state")
        for row in edition["tables"]["lineage"]:
            decision = ctx.store.get_record("verification_decisions", row["obs_id"])
            if (not decision or decision["decision"] != "approved" or decision["id"] != row["decision_id"]
                    or not decision["reviewer"] or decision["reviewer"].startswith("fixture")):
                raise ValueError("HDFS delivery requires a current approved decision for every observation")
        for row in edition["tables"]["insights"]:
            decision = ctx.store.get_record("insight_decisions", row["id"])
            if (not decision or decision["status"] != "approved" or decision["review_id"] != row["review_id"]
                    or decision["reviewer"].startswith("fixture")):
                raise ValueError("HDFS delivery requires a current analyst approval for every insight")
        marker = publish(files, edition, lambda row: ctx.objects.get(row["object_key"]))
        print(encode(marker))
    finally:
        ctx.store.close()
    if pages_trigger:
        pipeline_id = gitlab_trigger.trigger(pages_trigger, marker["batch_id"])
        print(f"GitLab Pages pipeline {pipeline_id} triggered for {marker['batch_id']}")


if __name__ == "__main__":
    main()
