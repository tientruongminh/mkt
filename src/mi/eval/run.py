"""Run the pipeline stages on the golden set in a throw-away state and score them against labels.json.

    python -m mi.eval [--state-dir S ...] [--stage extraction,validation,mapping,insights]
                      [--include-draft] [--ai-budget N] [--work-dir DIR] [--keep]

--state-dir names states whose cached model answers are copied in (read-only), so mapping and insights
replay earlier answers instead of paying again. When extraction is not among the scored stages, the stored
evidence of the same file versions is reused too, which skips the slow PDF/OCR step. A request with no cached answer is only sent while
--ai-budget lasts (default 0); after that it gets an empty answer and is counted as a cache miss,
which lowers recall: the table says so.
"""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
import threading
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from time import perf_counter

from mi.core.llm import WebSearchError
from mi.core.models import Document
from mi.eval import GOLDEN_DIR, LABELS, RESULTS_DIR, ReadOnlyStore, options, publication_date
from mi.eval import metrics
from mi.mapping.records import get_chunks

STAGES = ("extraction", "validation", "mapping", "insights")
TRACKED = {"benchmark", "competitor"}
ACCEPTED = {"accepted", "mapped", "verified", "published"}


class BudgetLLM:
    """Pass at most `budget` uncached model requests through; answer the rest with an empty list."""

    def __init__(self, inner, budget: int) -> None:
        self.inner, self.budget = inner, budget
        self.calls, self.misses = Counter(), Counter()
        self.missed = {}                       # prompt kind -> document IDs with an unanswered request
        self._lock = threading.Lock()

    @staticmethod
    def _document(inputs):
        chunk = inputs.get("chunk") or (inputs.get("evidence") or [{}])[0]
        return chunk.get("document_id") or str(chunk.get("chunk_id") or "")[:28]

    def complete(self, prompt_id, inputs, *, contains_internal_data):
        with self._lock:
            allowed = sum(self.calls.values()) < self.budget
            (self.calls if allowed else self.misses)[prompt_id] += 1
            if not allowed:
                kind = "mapping" if prompt_id.startswith("mapping") else "insights"
                self.missed.setdefault(kind, set()).add(self._document(inputs))
        if allowed:
            return self.inner.complete(prompt_id, inputs, contains_internal_data=contains_internal_data)
        return {"figures": [], "other_metrics": [], "insights": []}

    def search_web(self, query, instruction=None):
        raise WebSearchError("web search is disabled during evaluation")


def _wanted(status, include_draft):
    return status == "confirmed" or include_draft and status == "draft"


def copy_caches(ctx, states, entries):
    """Earlier model answers for the golden documents: mapping responses and insight batches."""
    from mi import research_insights

    versions = {e["id"]: e["file_version_id"] for e in entries}
    folders = {"mapping_responses": "mi-evidence/model-responses",
               "insight_responses": getattr(research_insights, "RESPONSES", None)}
    copied = Counter()
    for state in states:
        for label, folder in folders.items():
            if not folder:
                continue
            source = Path(state) / "originals" / Path(*folder.split("/"))
            target = Path(ctx.settings["storage"]["directory"]) / "originals" / Path(*folder.split("/"))
            for path in source.rglob("*.json") if source.is_dir() else []:
                destination = target / path.relative_to(source)
                if not destination.exists():
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(path, destination)
                    copied[label] += 1
        store = ReadOnlyStore(state)
        try:
            # Batch keys are not stored inside the rows, so read the keys with the rows.
            rows = store._db.execute("""
                SELECT key, payload FROM records WHERE revision IN (
                    SELECT max(revision) FROM records WHERE collection = 'research_insight_runs' GROUP BY key)
            """).fetchall()
            for key, payload in rows:
                run = json.loads(payload)
                if versions.get(run.get("document_id")) != run.get("file_version_id"):
                    continue
                if ctx.store.get_record("research_insight_runs", key) is None:
                    for insight_id in run.get("ids") or []:
                        row = store.get_record("research_insights", insight_id)
                        if row:
                            # Score the machine's card, not a later human decision.
                            row = {k: v for k, v in row.items() if k not in {
                                "reviewer", "reviewed_at", "review_reason", "approval_mode"}}
                            ctx.store.put_record("research_insights", insight_id, row | {"status": "under_review"})
                    ctx.store.put_record("research_insight_runs", key, run)
                    copied["insight_batches"] += 1
        finally:
            store.close()
    return dict(copied)


def reuse_extraction(ctx, states, entries):
    """Copy each golden version's stored evidence and chunks so extraction is skipped (it is not scored)."""
    from mi.mapping.records import stable_id

    root = Path(ctx.settings["storage"]["directory"]) / "originals"
    reused = 0
    for state in states:
        store = ReadOnlyStore(state)
        try:
            for entry in entries:
                version_id = entry["file_version_id"]
                version = store.get_record("file_versions", version_id) or {}
                chunks = f"mi-evidence/chunks/{stable_id(entry['id'], version_id, None)}.json"
                keys = [version.get("evidence_key"), chunks]
                if (ctx.store.get_record("file_versions", version_id) is not None or version.get("extraction_error")
                        or not all(key and store.object_path(key).is_file() for key in keys)):
                    continue
                for key in keys:
                    target = root / Path(*key.split("/"))
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(store.object_path(key), target)
                # Retrieval keeps an existing version record, so extraction then reuses its evidence.
                ctx.store.put_record("file_versions", version_id, {k: v for k, v in version.items() if k not in {
                    "validation", "duplicate_of_document_id", "previous_version_id"}})
                reused += 1
        finally:
            store.close()
    return reused


def seed(ctx, entries):
    """Submit each golden original as an archived file, keeping the claimed URL and company."""
    notes = {}
    for entry in entries:
        path = GOLDEN_DIR / entry["file"]
        if sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
            raise ValueError(f"golden file changed: {entry['file']}")
        claimed = dict(entry.get("claimed") or {}) | {"original_path": str(path.resolve())}
        if entry.get("final_url"):
            claimed.setdefault("final_url", entry["final_url"])
        how_found = entry.get("how_found") or "eval"
        if entry["mime_type"] != "application/pdf" and how_found != "public_upload":
            # The fetcher only treats an archived file as HTML for a public upload.
            how_found, notes[entry["id"]] = "public_upload", "how_found_set_to_public_upload"
        doc = Document(id=entry["id"], url=entry.get("url"), how_found=how_found,
                       submitted_by=entry.get("submitted_by") or "eval", claimed=claimed)
        ctx.store.add_document(doc)
        ctx.log.record("intake", doc.id, "submitted", "golden set", actor="eval")
    return notes


def run_stages(ctx, wanted):
    from mi import pipeline

    names = ["intake", "retrieval", "extraction", "validation"]
    if "mapping" in wanted:
        names += ["mapping", "verify"]
    timings = {}
    for name in names:
        started = perf_counter()
        result = pipeline.run_stage(ctx, name)
        timings[name] = round(perf_counter() - started, 1)
        moved = ", ".join(f"{k}:{v}" for k, v in result.moved.items()) or "-"
        tag = "STOPPED" if result.error else "DONE"
        print(f"  {name:<11} {tag:<8} {timings[name]}s  seen={result.seen} moved={moved}"
              + (f"  {result.error}" if result.error else ""), flush=True)
    if "insights" in wanted:
        from mi.research_insights import run

        started = perf_counter()
        counts = run(ctx)
        timings["insights"] = round(perf_counter() - started, 1)
        print(f"  {'insights':<11} {'DONE':<8} {timings['insights']}s  "
              + " ".join(f"{k}={v}" for k, v in counts.items()), flush=True)
    return timings


def _auto_review(ctx):
    try:
        from mi.auto_review import run

        return run(ctx)
    except Exception as exc:  # scoring must not depend on the reviewer module
        return {"error": f"{type(exc).__name__}: {exc}"}


def score(ctx, entries, wanted, include_draft, opts, missed=None):
    """Metrics over wanted labels; documents with an unanswered model request are left out of that metric."""
    missed = missed or {}
    roles = {eid: e.role.value for eid, e in ctx.reference.entities.items()}
    figures_by_doc, insights_by_doc = {}, {}
    for row in ctx.store.records("figure_decisions"):
        if row.get("decision") != "excluded" and roles.get(row.get("company_id")) in TRACKED:
            figures_by_doc.setdefault(row["document_id"], []).append(row)
    for row in ctx.store.records("research_insights"):
        if row.get("status") != "excluded":
            insights_by_doc.setdefault(row["document_id"], []).append(row)
    tolerance, quote_overlap, keyword_hit = (float(opts[k]) for k in ("value_tolerance", "quote_overlap",
                                                                        "keyword_hit"))
    company_pairs, relevance_pairs, dates = [], [], []
    totals = {"figures": Counter(), "insights": Counter()}
    quotes = Counter()
    details = []
    for entry in entries:
        doc = ctx.store.get_document(entry["id"])
        row = {"id": doc.id, "kind": entry["kind"], "status": doc.status.value,
               "validation": doc.validation.value if doc.validation else None, "reasons": doc.reason_codes}
        try:
            chunks = get_chunks(ctx, doc) if doc.file_version_id else []
        except (KeyError, FileNotFoundError, ValueError):
            chunks = []
        row["chunks"] = len(chunks)
        if _wanted(entry.get("status"), include_draft):
            predicted = set(doc.entity_ids)
            expected = set(entry["labels"]["companies"])
            company_pairs.append((predicted, expected))
            accepted = doc.status.value in ACCEPTED
            relevance_pairs.append((accepted, bool(entry["labels"]["relevant"])))
            date = publication_date({"published": doc.published, "claimed": doc.claimed, "url": doc.url})
            dates.append(metrics.same_date(date, entry["labels"]["published_at"]))
            row |= {"companies": sorted(predicted), "expected_companies": sorted(expected),
                    "accepted": accepted, "published_at": date,
                    "expected_published_at": entry["labels"]["published_at"]}
        labelled = []
        for kind, stage, found, matches in (
                ("figures", "mapping", figures_by_doc, lambda p, e: metrics.figure_matches(p, e, tolerance)),
                ("insights", "insights", insights_by_doc,
                 lambda p, e: metrics.insight_matches(p, e, quote_overlap, keyword_hit))):
            if not _wanted(entry.get(f"{kind}_status"), include_draft):
                continue
            labelled += entry[kind]
            if stage not in wanted:
                continue
            if doc.id in missed.get(stage, ()):
                row[kind] = "skipped: no cached model answer"
                totals[kind]["skipped"] += 1
                continue
            predicted = found.get(doc.id, [])
            hits = metrics.match_one_to_one(predicted, entry[kind], matches)
            row[kind] = {"tp": hits, "predicted": len(predicted), "expected": len(entry[kind])}
            totals[kind].update(row[kind])
        labelled_quotes = [item["quote"] for item in labelled if item.get("quote")]
        if labelled_quotes:
            index = metrics.QuoteIndex([chunk.text for chunk in chunks])
            kept = sum(quote in index for quote in labelled_quotes)
            quotes["found"] += kept
            quotes["expected"] += len(labelled_quotes)
            row["quotes"] = {"found": kept, "expected": len(labelled_quotes)}
        details.append(row)
    result = {
        "documents": len(entries),
        "extraction": {"extracted": sum(d["chunks"] > 0 for d in details), "chunks": sum(d["chunks"] for d in details),
                       "quote_recall": round(quotes["found"] / quotes["expected"], 3) if quotes["expected"] else None,
                       **quotes},
        "companies": metrics.companies(company_pairs),
        "published_date": {"correct": sum(dates), "labelled": len(dates),
                           "accuracy": round(sum(dates) / len(dates), 3) if dates else None},
        "relevance": metrics.relevance(relevance_pairs),
        "validation": dict(Counter(d["validation"] or d["status"] for d in details)),
    }
    for kind, stage in (("figures", "mapping"), ("insights", "insights")):
        if stage in wanted:
            total = totals[kind]
            result[kind] = metrics.pr(total["tp"], total["predicted"], total["expected"]) | {
                "skipped_documents": total["skipped"]}
    return result, details


def _fmt_pr(row):
    if not row:
        return "-"
    p = "-" if row["precision"] is None else f"{row['precision']:.2f}"
    r = "-" if row["recall"] is None else f"{row['recall']:.2f}"
    skipped = f" skipped_docs={row['skipped_documents']}" if row.get("skipped_documents") else ""
    return f"P={p} R={r}  (tp={row['tp']} predicted={row['predicted']} expected={row['expected']}){skipped}"


def table(report):
    m = report["metrics"]
    lines = [f"  eval        RESULT   labels={'confirmed+draft' if report['include_draft'] else 'confirmed'} "
             f"documents={m['documents']} stages={','.join(report['stages'])}"]
    rows = [("company assignment", _fmt_pr(m["companies"])),
            ("published date correct", "-" if m["published_date"]["accuracy"] is None else
             f"{m['published_date']['accuracy']:.0%}  ({m['published_date']['correct']}/{m['published_date']['labelled']})"),
            ("relevant (accepted)", _fmt_pr(m["relevance"])),
            ("validation outcomes", " ".join(f"{k}={v}" for k, v in sorted(m["validation"].items()))),
            ("extraction", f"extracted={m['extraction']['extracted']} chunks={m['extraction']['chunks']} "
             + ("labelled quotes found=-" if m["extraction"]["quote_recall"] is None else
                f"labelled quotes found={m['extraction']['quote_recall']:.0%} "
                f"({m['extraction']['found']}/{m['extraction']['expected']})"))]
    if "figures" in m:
        rows.append(("figures (co+metric+period+value)", _fmt_pr(m["figures"])))
    if "insights" in m:
        rows.append(("insights (co + quote/keywords)", _fmt_pr(m["insights"])))
    if report.get("auto_review"):
        review = report["auto_review"]
        if "error" in review:
            rows.append(("auto-approved", review["error"]))
        else:
            for kind in ("figures", "insights"):
                done, held = review.get(f"{kind}_approved", 0), review.get(f"{kind}_held", 0)
                rows.append((f"auto-approved {kind}", f"{done / (done + held):.0%}  ({done}/{done + held})"
                             if done + held else "-  (0 under review)"))
    ai = report["ai"]
    rows.append(("model requests", f"sent={sum(ai['calls'].values())} cache_misses={sum(ai['misses'].values())}"
                 + ("  <- their documents are skipped in that score; --ai-budget N sends them"
                    if sum(ai["misses"].values()) else "")))
    width = max(len(name) for name, _ in rows)
    return "\n".join(lines + [f"    {name:<{width}}  {value}" for name, value in rows])


def evaluate(args):
    from mi.pipeline import build_context

    wanted = [s.strip() for s in args.stage.split(",") if s.strip()]
    unknown = set(wanted) - set(STAGES)
    if unknown:
        raise SystemExit(f"unknown stage(s): {', '.join(sorted(unknown))}. Known: {', '.join(STAGES)}")
    labels = json.loads(LABELS.read_text(encoding="utf-8"))
    entries = labels["documents"]
    if not any(_wanted(e.get(k), args.include_draft) for e in entries
               for k in ("status", "figures_status", "insights_status")):
        raise SystemExit("no confirmed labels yet: confirm some in labels.json or pass --include-draft")
    work = Path(args.work_dir) if args.work_dir else Path(tempfile.mkdtemp(prefix="mi-eval-"))
    if work.exists() and any(work.iterdir()):
        raise SystemExit(f"work directory is not empty: {work}")
    ctx = build_context(dry_run=False, state_dir=work)
    llm = BudgetLLM(ctx.llm, args.ai_budget)
    ctx.llm = llm
    try:
        copied = copy_caches(ctx, args.state_dir, entries)
        if "extraction" not in wanted:
            copied["extraction_reused"] = reuse_extraction(ctx, args.state_dir, entries)
        print(f"  eval        START    documents={len(entries)} work={work} "
              + " ".join(f"{k}={v}" for k, v in copied.items()), flush=True)
        notes = seed(ctx, entries)
        timings = run_stages(ctx, wanted)
        result, details = score(ctx, entries, wanted, args.include_draft, options(ctx.settings),
                                 llm.missed)
        review = _auto_review(ctx) if {"mapping", "insights"} & set(wanted) else None
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        report = {"timestamp": stamp, "run_id": ctx.run_id, "stages": wanted, "include_draft": args.include_draft,
                  "labels_sha256": sha256(LABELS.read_bytes()).hexdigest(),
                  "dictionary_version": ctx.reference.dictionary_version, "metrics": result,
                  "auto_review": review, "timings_s": timings, "caches_copied": copied,
                  "ai": {"budget": args.ai_budget, "calls": dict(llm.calls), "misses": dict(llm.misses),
                         "documents_missed": {k: sorted(v) for k, v in llm.missed.items()}},
                  "seed_notes": notes, "documents": details}
    finally:
        ctx.store.close()
        if not args.keep and not args.work_dir:
            shutil.rmtree(work, ignore_errors=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    output = RESULTS_DIR / f"{stamp}.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(table(report), flush=True)
    print(f"  eval        DONE     results={output}", flush=True)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog="mi.eval", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--state-dir", type=Path, action="append", default=[],
                        help="state whose cached model answers are reused (read-only, repeatable)")
    parser.add_argument("--stage", default=",".join(STAGES), help="comma list of " + ",".join(STAGES))
    parser.add_argument("--include-draft", action="store_true", help="score draft labels too")
    parser.add_argument("--ai-budget", type=int, default=0, help="uncached model requests allowed (default 0)")
    parser.add_argument("--work-dir", type=Path, help="empty directory for the throw-away state (kept)")
    parser.add_argument("--keep", action="store_true", help="keep the temporary state")
    args = parser.parse_args(argv)
    evaluate(args)
    return 0
