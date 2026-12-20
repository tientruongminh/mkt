"""Export Package A acceptance evidence from a local pilot run."""

import argparse
import csv
import json
from pathlib import Path

from mi.core.storage import SqliteMetadataStore, LocalObjectStore, encode


def export(state_dir, output):
    if not (state_dir / "metadata.sqlite3").is_file():
        raise FileNotFoundError(f"Missing pilot database in {state_dir}")
    output.mkdir(parents=True, exist_ok=True)
    store = SqliteMetadataStore(state_dir / "metadata.sqlite3")
    objects = LocalObjectStore(state_dir / "originals")
    summary, samples, search = [], {}, {}
    try:
        for doc in sorted(store.all_documents(), key=lambda doc: doc.claimed.get("id", doc.id)):
            source_id = doc.claimed.get("id", doc.id)
            receipt = store.get_record("retrieval_results", doc.id) or {}
            item = {"source_id": source_id, "document_id": doc.id, "status": doc.status.value,
                    "version_id": doc.file_version_id, "url": doc.url, "final_url": None,
                    "publisher": doc.publisher or doc.claimed.get("publisher"),
                    "period_hint": doc.period or doc.claimed.get("focus_period"),
                    "pages": 0, "ocr_pages": 0, "review_pages": 0, "chunks": 0,
                    "sha256": None, "reasons": receipt.get("error")}
            search[source_id] = receipt
            if doc.file_version_id:
                version = store.get_record("file_versions", doc.file_version_id)
                validation = version.get("validation", {})
                checks = validation.get("readability", {})
                item.update(final_url=version["final_url"], pages=version["page_count"],
                            sha256=version["sha256"], ocr_pages=len(checks.get("ocr_pages", [])),
                            review_pages=len(checks.get("review_pages", [])),
                            reasons="; ".join(validation.get("reasons", [])))
                if version.get("evidence_key"):
                    evidence = json.loads(objects.get(version["evidence_key"]))
                    item["chunks"] = len(evidence["chunks"])
                    selected = []
                    for chunk in evidence["chunks"]:
                        text = chunk["text"]
                        if source_id == "FE02" and chunk["page_no"] == 94 and (
                                ("10.3%" in text and "62 trillion" in text) or
                                ("consolidated" in text.lower() and "18.2%" in text)):
                            selected.append(chunk)
                        if source_id == "HD03" and chunk["page_no"] == 29 and (
                                chunk["kind"] == "chart" or chunk["kind"] == "note"):
                            selected.append(chunk)
                        if source_id == "HC02" and chunk["page_no"] == 2 and (
                                chunk["kind"] == "table" or "375.269" in text):
                            selected.append(chunk)
                    if selected:
                        samples[source_id] = {"version": version, "chunks": selected}
            summary.append(item)
        if not summary:
            raise ValueError("No documents to export")
        with (output / "manifest_results.csv").open("w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(summary[0]))
            writer.writeheader()
            writer.writerows(summary)
        audit = {
            "runs": sorted(store.records("runs"), key=lambda row: row["started_at"]),
            "stages": sorted(store.records("stage_results"), key=lambda row: row["finished_at"]),
            "retrieval_results": search,
            "search_attempts": store.records("search_attempts"),
        }
        for name, value in (("evidence_samples.json", samples), ("run_log.json", audit)):
            (output / name).write_text(json.dumps(json.loads(encode(value)), indent=2, ensure_ascii=False) + "\n",
                                       encoding="utf-8")
    finally:
        store.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    export(args.state_dir, args.output)


if __name__ == "__main__":
    main()
