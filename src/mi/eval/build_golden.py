"""Build the golden set: fixed copies of public originals plus DRAFT labels taken from current output.

    python -m mi.eval.build_golden --state-dir COPY_OF_STATE [--extra-state OTHER_STATE ...] [--force]

States are opened read-only. Labels start as "draft"; a person confirms them in labels.json (see REVIEW.md).
With --force an existing labels.json is rebuilt, but documents with any confirmed label are kept as they are.
"""

from __future__ import annotations

import argparse
import json
import shutil
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

from mi.core.config import load_settings
from mi.eval import GOLDEN_DIR, LABELS, ReadOnlyStore, options, publication_date
from mi.eval.metrics import keywords
from mi.reference.registry import load_reference

QUOTAS = {"distractor": 5, "pdf_report": 10, "html_article": 15}
EXTENSIONS = {"application/pdf": ".pdf", "text/html": ".html", "application/xhtml+xml": ".html"}
TRACKED = {"benchmark", "competitor"}


def _kind(doc, version, published, roles, age_days):
    """pdf_report | html_article | distractor, and the reasons a document looks like a distractor."""
    notes = []
    if doc.get("validation") != "accept":
        notes.append(f"pipeline_{doc.get('validation') or doc.get('status')}")
    if not any(roles.get(eid) in TRACKED for eid in doc.get("entity_ids") or []):
        notes.append("no_tracked_company")
    if (doc.get("publisher") or "").strip() and doc.get("value_type") == "parent":
        notes.append("parent_bank_publisher")
    html = EXTENSIONS.get(version.get("mime_type")) == ".html"
    if html and published and len(published) == 10:
        seen = (version.get("fetched_at") or "")[:10]
        if seen and (datetime.fromisoformat(seen) - datetime.fromisoformat(published)).days > age_days:
            notes.append(f"older_than_{age_days}_days")
    strong = [n for n in notes if n != "parent_bank_publisher"]
    return ("distractor" if strong else "html_article" if html else "pdf_report"), notes


def _figures(store, doc, roles):
    rows = []
    for row in store.records("figure_decisions"):
        if (row.get("document_id") != doc["id"] or row.get("file_version_id") != doc["file_version_id"]
                or row.get("decision") == "excluded" or roles.get(row.get("company_id")) not in TRACKED):
            continue
        rows.append({"company_id": row["company_id"], "metric": row.get("metric"),
                     "period_end": row.get("period_end"), "value": row.get("value"), "unit": row.get("unit"),
                     "raw_value": row.get("raw_value"), "raw_unit": row.get("raw_unit"),
                     "display_text": row.get("display_text"), "quote": row.get("source_wording"),
                     "page": row.get("page"), "pipeline_decision": row.get("decision")})
    return rows


def _insights(store, doc):
    rows = []
    for row in store.records("research_insights"):
        if (row.get("document_id") != doc["id"] or row.get("file_version_id") != doc["file_version_id"]
                or row.get("status") == "excluded"):
            continue
        source = row.get("source") or {}
        rows.append({"company_id": row.get("company_id"), "headline": row.get("headline"),
                     "summary": row.get("summary"), "keywords": keywords(row.get("headline") or ""),
                     "quote": source.get("quote"), "page": source.get("page"),
                     "pipeline_status": row.get("status")})
    return rows


def candidates(store, roles, age_days):
    """Golden entries for every public, non-duplicate document with a stored original."""
    history = {row.get("url"): row for row in store.records("source_history")}
    entries = []
    for doc in store.records("documents"):
        version = store.get_record("file_versions", doc.get("file_version_id") or "") or {}
        ext = EXTENSIONS.get(version.get("mime_type"))
        if (not ext or doc.get("is_internal") or doc.get("how_found") == "internal"
                or "duplicate_content" in (doc.get("reason_codes") or [])
                or version.get("duplicate_of_document_id")):
            continue
        original = store.object_path(version["object_key"])
        if not original.is_file():
            continue
        published = publication_date(doc, history.get(doc.get("url")))
        kind, notes = _kind(doc, version, published, roles, age_days)
        claimed = {k: v for k, v in (doc.get("claimed") or {}).items() if k != "original_path"}
        entries.append({
            "id": doc["id"], "status": "draft", "figures_status": "draft", "insights_status": "draft",
            "kind": kind, "notes": notes, "file": f"docs/{doc['id']}{ext}", "sha256": version["sha256"],
            "mime_type": version["mime_type"], "url": doc.get("url"), "final_url": version.get("final_url"),
            "title": doc.get("title") or claimed.get("title"), "publisher": doc.get("publisher"),
            "how_found": doc.get("how_found"), "submitted_by": doc.get("submitted_by"), "claimed": claimed,
            "file_version_id": doc["file_version_id"], "source_state": store.root.name,
            "labels": {"companies": list(doc.get("entity_ids") or []), "published_at": published,
                       "relevant": doc.get("validation") == "accept"},
            "figures": _figures(store, doc, roles), "insights": _insights(store, doc),
            "_original": str(original),
        })
    return entries


def select(entries, maximum):
    """Distractors, reports and articles up to their quotas, then any remaining document."""
    chosen, seen = [], set()
    for kind, quota in QUOTAS.items():
        for entry in [e for e in entries if e["kind"] == kind][:quota]:
            if entry["sha256"] not in seen:
                seen.add(entry["sha256"])
                chosen.append(entry)
    for entry in entries:
        if len(chosen) >= maximum:
            break
        if entry["sha256"] not in seen:
            seen.add(entry["sha256"])
            chosen.append(entry)
    return chosen[:maximum]


def copy_original(entry, root):
    target = root / entry["file"]
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file() and sha256(target.read_bytes()).hexdigest() == entry["sha256"]:
        return
    shutil.copyfile(entry.pop("_original"), target)
    if sha256(target.read_bytes()).hexdigest() != entry["sha256"]:
        raise ValueError(f"original bytes differ for {entry['id']}")


def _cell(value, size=70):
    text = "" if value is None else str(value)
    text = text.replace("|", "/").replace("\n", " ").strip()
    return text if len(text) <= size else text[:size - 1] + "…"


def review_markdown(labels):
    docs = labels["documents"]
    kinds = Counter(d["kind"] for d in docs)
    lines = [
        "# Golden set — label review",
        "",
        f"Built {labels['created_at']} from {', '.join(labels['source_states'])}. "
        f"{len(docs)} documents: " + ", ".join(f"{k}={v}" for k, v in sorted(kinds.items())) + ".",
        "",
        "All labels below are **drafts copied from the pipeline's current output**, so a baseline on drafts",
        "only measures drift from today's behaviour. Confirm them to measure real precision/recall.",
        "",
        "## How to confirm",
        "",
        "Edit `labels.json` (this file is regenerated and only for reading):",
        "",
        "1. For each document check `labels.companies` (main tracked lenders the document is about),",
        "   `labels.published_at` (YYYY-MM-DD, or YYYY-MM when only the month is known, or null) and",
        "   `labels.relevant` (true = useful public evidence about a tracked lender). Then set",
        '   `"status": "confirmed"`.',
        "2. Delete wrong rows from `figures`, add missed ones (company_id, metric, period_end, value or",
        '   raw_value, quote), then set `"figures_status": "confirmed"`. An empty confirmed list means',
        "   the document has no figure worth extracting.",
        "3. Same for `insights` (company_id, headline or keywords, quote) and `insights_status`.",
        "",
        "`python -m mi.eval` scores confirmed labels only; add `--include-draft` to score drafts too.",
        "Rebuilding with `python -m mi.eval.build_golden --force` keeps every document with a confirmed label.",
        "",
        "## Documents",
        "",
        "| # | id | kind | title | URL | companies | published | relevant | figures | insights | notes |",
        "|---|----|------|-------|-----|-----------|-----------|----------|---------|----------|-------|",
    ]
    for index, doc in enumerate(docs, 1):
        label = doc["labels"]
        lines.append(" | ".join([
            f"| {index}", f"`{doc['id'][4:16]}`", doc["kind"], _cell(doc.get("title"), 45),
            _cell(doc.get("url") or "(local upload)", 80), ",".join(label["companies"]) or "-",
            label["published_at"] or "-", "yes" if label["relevant"] else "no", str(len(doc["figures"])),
            str(len(doc["insights"])), ", ".join(doc["notes"]) + " |"]))
    lines += ["", "## Draft figures and insights per document", ""]
    for doc in docs:
        if not doc["figures"] and not doc["insights"]:
            continue
        lines.append(f"### `{doc['id']}` — {_cell(doc.get('title'), 90)}")
        lines.append("")
        for row in doc["figures"]:
            lines.append(f"- figure: {row['company_id']} · {row['metric']} · {row['period_end'] or 'period?'} · "
                         f"{_cell(row['display_text'], 80)} (p{row['page']})")
        for row in doc["insights"]:
            lines.append(f"- insight: {row['company_id']} · {_cell(row['headline'], 100)} (p{row['page']})")
        lines.append("")
    return "\n".join(lines) + "\n"


def _confirmed(entry):
    return "confirmed" in (entry.get("status"), entry.get("figures_status"), entry.get("insights_status"))


def build(states, maximum=30, force=False, root=GOLDEN_DIR):
    labels_path = root / LABELS.name
    previous = {}
    if labels_path.is_file():
        if not force:
            raise SystemExit(f"{labels_path} exists; pass --force to rebuild (confirmed documents are kept)")
        previous = {d["id"]: d for d in json.loads(labels_path.read_text(encoding="utf-8"))["documents"]
                    if _confirmed(d)}
    settings = load_settings()
    roles = {eid: e.role.value for eid, e in load_reference().entities.items()}
    entries = []
    for state in states:
        store = ReadOnlyStore(state)
        try:
            entries += candidates(store, roles, int(options(settings)["distractor_age_days"]))
        finally:
            store.close()
    chosen = [e for e in select(entries, maximum) if e["id"] not in previous]
    for entry in chosen:
        copy_original(entry, root)
        entry.pop("_original", None)
    documents = list(previous.values()) + chosen
    labels = {"version": 1, "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "source_states": sorted({Path(s).name for s in states}), "documents": documents}
    root.mkdir(parents=True, exist_ok=True)
    labels_path.write_text(json.dumps(labels, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (root / "REVIEW.md").write_text(review_markdown(labels), encoding="utf-8")
    return labels


def main(argv=None):
    parser = argparse.ArgumentParser(prog="mi.eval.build_golden", description=__doc__)
    parser.add_argument("--state-dir", type=Path, required=True, help="a copy of the pipeline state")
    parser.add_argument("--extra-state", type=Path, action="append", default=[],
                        help="another state, e.g. an upload run (repeatable)")
    parser.add_argument("--max-docs", type=int, default=30)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    labels = build([args.state_dir, *args.extra_state], args.max_docs, args.force)
    kinds = Counter(d["kind"] for d in labels["documents"])
    print(f"  golden      DONE     documents={len(labels['documents'])} "
          + " ".join(f"{k}={v}" for k, v in sorted(kinds.items()))
          + f" figures={sum(len(d['figures']) for d in labels['documents'])}"
          + f" insights={sum(len(d['insights']) for d in labels['documents'])}", flush=True)
    short = {k: q - kinds.get(k, 0) for k, q in QUOTAS.items() if kinds.get(k, 0) < q}
    if short:
        print("  golden      SHORT    " + " ".join(f"{k}={v}" for k, v in short.items())
              + " (not enough such documents in the given states)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
