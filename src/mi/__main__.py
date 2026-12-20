"""Command line. Cron calls `run` and `collect`; the rest are for people.

    python -m mi stages                      show stages and the sub-module functions each one calls
    python -m mi check-config                load config files and run consistency checks
    python -m mi run [--demo] [--stage NAME] dry-run (default): wiring only, no module logic
    python -m mi run --real                  process or resume the local pilot
    python -m mi collect [--real]            collector (M12), separate job from the main run
    python -m mi export                      read the completed edition as JSON
    python -m mi freeze                      freeze selected observations in a Brief

Exit codes (for cron monitoring): 0 = ok, 1 = a stage or the collector failed or is not designed yet,
3 = another run of the same job is still running (this start was skipped).

`run` and `collect` take a lock (var/<job>.lock) so a slow run is never overlapped by the next cron start.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from contextlib import ExitStack
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import perf_counter

from mi import insights, pipeline
from mi.integration import revise
from mi.collector import runner
from mi.core.config import load_settings
from mi.core.models import utcnow
from mi.core.runlock import EXIT_LOCKED, RunLockedError, run_lock
from mi.core.storage import encode
from mi.core.stubs import NotDesignedError
from mi.intake.baseline_loader import load_baseline
from mi.publish import sink, snapshot
from mi.validation import ocr_review


def _lock_hours() -> float:
    return float(load_settings().get("runtime", {}).get("lock_max_age_hours", 12))


def _cmd_stages(_: argparse.Namespace) -> int:
    for i, stage in enumerate(pipeline.STAGES, 1):
        consumes = stage.consumes.value
        produces = stage.produces.value if stage.produces else "(unchanged)"
        print(f"{i}. [{stage.module}] {stage.name}: {consumes} -> {produces}")
        for call in stage.calls:
            print(f"      - {call}")
    print("*. [M12] collector (separate job): " + " -> ".join(runner.CALLS))
    return 0


def _cmd_check_config(_: argparse.Namespace) -> int:
    ctx = pipeline.build_context()
    ref = ctx.reference
    ctx.store.close()
    print(f"benchmark: {ref.benchmark().name}")
    print(f"active competitors: {', '.join(e.name for e in ref.competitors())}")
    print(f"topics: {', '.join(ref.topics)}")
    print(f"indicators: {len(ref.indicators)} | profiles: {len(ref.profiles)} | sources: {len(ref.sources)}")
    print("config OK")
    return 0


def _cmd_run(args: argparse.Namespace, ctx) -> int:
    if args.manifest:
        with ctx.store.transaction():
            count = load_baseline(ctx, args.manifest, source_ids=args.source)
        print(f"manifest submitted {count} link(s)")
    if args.demo:
        doc = pipeline.seed_demo_document(ctx)
        print(f"demo document submitted: {doc.id}")
    mode = "REAL" if args.real else "DRY-RUN"
    print(f"run {ctx.run_id} ({mode})", flush=True)
    started = perf_counter()

    def announce(name):
        nonlocal started
        started = perf_counter()
        print(f"  {name:<11} START", flush=True)

    def report(r):
        elapsed = perf_counter() - started
        if r.error:
            print(f"  {r.stage:<11} STOPPED  {elapsed:.1f}s  {r.error}", flush=True)
        else:
            moved = ", ".join(f"{k}:{v}" for k, v in r.moved.items()) or "-"
            print(f"  {r.stage:<11} DONE     {elapsed:.1f}s  seen={r.seen:<3} moved={moved}", flush=True)

    if args.stage:
        announce(args.stage)
        result = pipeline.run_stage(ctx, args.stage)
        report(result)
        results = [result]
    else:
        results = pipeline.run_all(ctx, on_start=announce, on_result=report)
    print(f"decision log entries: {len(ctx.log.entries())}", flush=True)
    return 1 if any(r.error for r in results) else 0


def _cmd_collect(args: argparse.Namespace, ctx) -> int:
    started = perf_counter()
    print("  collection  START    searching public reports and articles", flush=True)

    def show_link(url):
        print(f"  collection  LINK     {url}", flush=True)

    def show_search(stats):
        print(f"  collection  LINKS    observed={stats['observed']} already_downloaded={stats['known']} "
              f"pages_failed={stats['pages_failed']}", flush=True)

    n = runner.run_collector(ctx, args.limit, on_link=show_link, on_search=show_search)
    print(f"  collection  DONE     {perf_counter() - started:.1f}s  collector submitted {n} link(s)", flush=True)
    return 0


def _run_summary(ctx, before: dict, funnel: dict | None = None) -> dict:
    """What this run added, the first reason found when it added no figure, and the run's funnel."""
    stage = lambda name: (ctx.store.get_record("stage_results", f"{ctx.run_id}:{name}") or {}).get("moved") or {}
    stats = [row for row in ctx.store.records("mapping_stats") if row.get("run_id") == ctx.run_id]
    summary = {
        "documents": stage("extraction").get("extracted", 0),
        "new_figures": len(ctx.store.records("figure_decisions")) - before["figures"],
        "new_insights": len(ctx.store.records("research_insights")) - before["insights"],
        "passages_sent": sum(row["sent"] for row in stats),
    }
    if summary["new_figures"] <= 0:
        validation = stage("validation")
        summary["reason"] = ("no_new_documents" if not summary["documents"] and not stats
                             else "subject_unconfirmed" if not stats and validation.get("held")
                             else "not_readable" if not stats and validation.get("rejected")
                             else "no_new_documents" if not stats
                             else "no_matching_passages" if not summary["passages_sent"]
                             else "no_figures_proposed")
    if funnel is not None:
        summary["funnel"] = funnel
    return summary


def _cmd_sync(args: argparse.Namespace, ctx) -> int:
    before = {"figures": len(ctx.store.records("figure_decisions")),
              "insights": len(ctx.store.records("research_insights"))}
    if args.local_document:
        from mi.intake.intake import submit

        path = args.local_document.resolve(strict=True)
        if not path.is_file() or path.suffix.lower() not in {".pdf", ".html", ".htm"}:
            raise ValueError("expected a local public PDF or HTML document")
        print("  upload      START", flush=True)
        with ctx.store.transaction():
            submit(ctx, None, how_found="public_upload", submitted_by="local",
                   claimed={"original_path": str(path), "title": path.stem})
        print(f"  upload      DONE     {path.name}", flush=True)
    elif args.resume:
        print("  collection  DONE     resumed=1", flush=True)
    else:
        _cmd_collect(args, ctx)
    result = _cmd_run(args, ctx)
    if result or ctx.dry_run:
        return result
    from mi.research_insights import run

    print("  insights    START", flush=True)
    counts = run(ctx, on_progress=lambda counts: print(
        "  insights    LINKS    " + " ".join(f"{key}={value}" for key, value in counts.items()), flush=True))
    print("  insights    DONE     " + " ".join(f"{key}={value}" for key, value in counts.items()), flush=True)
    from mi.funnel import record as record_funnel

    funnel = record_funnel(ctx)  # logs and returns None on failure; never stops the run
    if args.state_dir is not None:
        # The demo server prints this after the UI export, as the last line of the run.
        summary = _run_summary(ctx, before, funnel) | {"run_id": ctx.run_id}
        Path(args.state_dir, "run_summary.json").write_text(json.dumps(summary), encoding="utf-8")
    return 0


JOBS = {"run": _cmd_run, "collect": _cmd_collect, "sync": _cmd_sync}


def _run_job(args: argparse.Namespace) -> int:
    ctx = pipeline.build_context(dry_run=not args.real, state_dir=args.state_dir)
    row = {"id": ctx.run_id, "job": args.command, "started_at": utcnow(), "result": "running"}
    if args.real:
        ctx.store.put_record("runs", ctx.run_id, row)
    result = 1
    try:
        result = args.func(args, ctx)
        return result
    except Exception as exc:
        ctx.log.record(args.command, ctx.run_id, "failed", str(exc) or type(exc).__name__)
        print(f"{args.command} STOPPED  {exc}", flush=True)
        return 1
    finally:
        if args.real:
            ctx.store.put_record("runs", ctx.run_id, row | {
                "finished_at": utcnow(), "result": "ok" if result == 0 else "failed", "exit_code": result,
            })
        ctx.store.close()


def _cmd_export(args: argparse.Namespace) -> int:
    ctx = pipeline.build_context(dry_run=False, state_dir=args.state_dir)
    try:
        edition = sink.read_batch(ctx, args.batch)
        if edition is None:
            print("no completed publication found", file=sys.stderr)
            return 1
        if args.output:
            payload = (encode(edition) + "\n").encode("utf-8")
            stream = NamedTemporaryFile(dir=args.output.parent, delete=False)
            pending = Path(stream.name)
            try:
                with stream:
                    stream.write(payload)
                os.replace(pending, args.output)
            finally:
                pending.unlink(missing_ok=True)
        else:
            print(encode(edition))
        return 0
    finally:
        ctx.store.close()


def _cmd_freeze(args: argparse.Namespace) -> int:
    ctx = pipeline.build_context(dry_run=False, state_dir=args.state_dir)
    try:
        brief = snapshot.freeze(ctx, args.label, args.by, args.obs)
        print(encode(brief))
        return 0
    finally:
        ctx.store.close()


def _cmd_decisions(args: argparse.Namespace) -> int:
    ctx = pipeline.build_context(dry_run=False, state_dir=args.state_dir)
    try:
        if args.command == "review":
            print(encode(revise(ctx, args.id, args.decision_id, args.outcome, args.by, args.reason)))
        else:
            print(encode(ctx.store.records("figure_decisions")))
        return 0
    finally:
        ctx.store.close()


def _cmd_ocr_review(args: argparse.Namespace) -> int:
    ctx = pipeline.build_context(dry_run=False, state_dir=args.state_dir)
    try:
        if args.command == "ocr-approve":
            result = ocr_review.approve(ctx, args.source, args.review_id, args.by, args.reason)
        else:
            result = ocr_review.queue(ctx, args.source)
        print(encode(result))
        return 0
    finally:
        ctx.store.close()


def _cmd_insights(args: argparse.Namespace) -> int:
    ctx = pipeline.build_context(dry_run=False, state_dir=args.state_dir)
    try:
        if args.action == "generate":
            result = insights.generate(ctx, args.source)
        elif args.action == "review":
            result = insights.review(ctx, args.id, args.status, args.by, args.reason, args.summary)
        else:
            result = ctx.store.records("insight_decisions")
        print(encode(result))
        return 0
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    finally:
        ctx.store.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mi", description="Market Intelligence pilot pipeline")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("stages").set_defaults(func=_cmd_stages)
    sub.add_parser("check-config").set_defaults(func=_cmd_check_config)
    p_run = sub.add_parser("run")
    p_run.add_argument("--stage", help="run a single stage by name")
    p_run.add_argument("--demo", action="store_true", help="submit one fake document first")
    p_run.add_argument("--real", action="store_true", help="process documents and persist results")
    p_run.add_argument("--manifest", type=Path, help="submit a baseline manifest before processing")
    p_run.add_argument("--source", action="append", help="manifest source ID (repeatable)")
    p_run.set_defaults(func=_cmd_run)
    p_col = sub.add_parser("collect")
    p_col.add_argument("--real", action="store_true")
    p_col.add_argument("--limit", type=int, choices=range(1, 31))
    p_col.set_defaults(func=_cmd_collect)
    p_sync = sub.add_parser("sync", help="collect public reports and process them in one run")
    p_sync.add_argument("--limit", type=int, choices=range(1, 31))
    source = p_sync.add_mutually_exclusive_group()
    source.add_argument("--resume", action="store_true", help="resume existing documents after an interrupted run")
    source.add_argument("--local-document", type=Path, help="process a public PDF or HTML file without web search")
    p_sync.set_defaults(func=_cmd_sync, real=True, manifest=None, demo=False, stage=None)
    p_export = sub.add_parser("export")
    p_export.add_argument("--batch", help="read a specific completed batch")
    p_export.add_argument("--output", type=Path)
    p_export.set_defaults(func=_cmd_export)
    p_freeze = sub.add_parser("freeze")
    p_freeze.add_argument("--label", required=True)
    p_freeze.add_argument("--by", required=True)
    p_freeze.add_argument("--obs", nargs="+", required=True)
    p_freeze.set_defaults(func=_cmd_freeze)
    p_decisions = sub.add_parser("decisions")
    p_decisions.set_defaults(func=_cmd_decisions)
    p_review = sub.add_parser("review")
    p_review.add_argument("id", help="candidate ID")
    p_review.add_argument("decision_id", help="current decision ID from decisions")
    p_review.add_argument("outcome", choices=["approved", "under_review", "excluded"])
    p_review.add_argument("--by", required=True)
    p_review.add_argument("--reason", required=True)
    p_review.set_defaults(func=_cmd_decisions)
    p_ocr_queue = sub.add_parser("ocr-queue", help="show held PDFs or the OCR transcript for one source")
    p_ocr_queue.add_argument("source", nargs="?", help="document ID or manifest source ID")
    p_ocr_queue.set_defaults(func=_cmd_ocr_review)
    p_ocr_approve = sub.add_parser("ocr-approve", help="confirm a saved OCR transcript and release it to mapping")
    p_ocr_approve.add_argument("source", help="document ID or manifest source ID")
    p_ocr_approve.add_argument("review_id", help="ID from ocr-queue for this transcript")
    p_ocr_approve.add_argument("--by", required=True)
    p_ocr_approve.add_argument("--reason", required=True)
    p_ocr_approve.set_defaults(func=_cmd_ocr_review)
    p_insights = sub.add_parser("insights", help="generate, list, and review qualitative findings")
    p_insights.add_argument("--state-dir", type=Path, help="local SQLite and originals directory")
    p_insights.set_defaults(func=_cmd_insights)
    actions = p_insights.add_subparsers(dest="action", required=True)
    actions.add_parser("generate").add_argument("source")
    actions.add_parser("list")
    p_insight_review = actions.add_parser("review")
    p_insight_review.add_argument("id")
    p_insight_review.add_argument("status", choices=["approved", "excluded", "under_review"])
    p_insight_review.add_argument("--by", required=True)
    p_insight_review.add_argument("--reason", required=True)
    p_insight_review.add_argument("--summary", help="analyst-edited text, keeping the original quote")
    for command in (p_run, p_col, p_sync, p_export, p_freeze, p_decisions, p_review, p_ocr_queue, p_ocr_approve):
        command.add_argument("--state-dir", type=Path, help="local SQLite and originals directory")
    args = parser.parse_args(argv)
    if args.command == "run" and (args.real and args.demo or args.manifest and not args.real):
        parser.error("--demo is dry-run only and --manifest requires --real")
    if args.command == "run" and args.source and not args.manifest:
        parser.error("--source requires --manifest")
    if args.command in JOBS:
        try:
            with ExitStack() as locks:
                names = ("collect", "run") if args.command == "sync" else (args.command,)
                for name in names:
                    locks.enter_context(run_lock(name, args.state_dir, max_age_hours=_lock_hours()))
                return _run_job(args)
        except RunLockedError as exc:
            print(f"SKIPPED  {exc}")
            return EXIT_LOCKED
        except (ValueError, OSError, sqlite3.Error, NotDesignedError) as exc:
            print(f"{args.command} STOPPED  {exc}")
            return 1
    try:
        return args.func(args)
    except (ValueError, OSError, sqlite3.Error, NotDesignedError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
