"""Write one report for the web-v2 site.

    python -m mi.report --run-dir var/live/runs/<id> --out var/live/reports --kind week
    python -m mi.report --run-dir ... --out ... --period 2026-W52 --no-ai     # data only, no model calls

Reads the run's export and earlier reports; writes reports/<period>/report.json, audit.json and index.json.
Calls the hosted model only without --no-ai (about 7-9 calls for a week report; answers are cached).
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from mi.core.config import CONFIG_DIR, load_settings
from mi.report import score, export, quiz, writer
from mi.report.check import Audit
from mi.report.pack import build_pack, load_prior, load_run
from mi.report.periods import KINDS, parse, period_for

VN = timezone(timedelta(hours=7))


def log(line: str) -> None:
    print(line, flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--run-dir", type=Path, required=True, help="exported run folder (data/latest.json inside)")
    parser.add_argument("--out", type=Path, required=True, help="reports folder of the web-v2 site")
    parser.add_argument("--kind", choices=KINDS, default="week")
    parser.add_argument("--period", help="period id (2026-W52, 2026-12, 2026, 2026-12-21); default: latest complete")
    parser.add_argument("--today", help="YYYY-MM-DD, for tests; default: today in Vietnam")
    parser.add_argument("--no-ai", action="store_true", help="build from data only (no model calls)")
    parser.add_argument("--cache-dir", type=Path, help="model answers cache; default: <out>/../report-cache")
    parser.add_argument("--kit", type=Path, default=CONFIG_DIR / "kit.yaml")
    parser.add_argument("--workers", type=int, help="parallel model calls; default: runtime.llm_workers")
    parser.add_argument("--prior-dir", type=Path, action="append", default=[],
                        help="more report folders to read earlier reports from (e.g. the baseline shipped with the site)")
    args = parser.parse_args(argv)

    started = time.monotonic()
    today = datetime.fromisoformat(args.today).date() if args.today else datetime.now(VN).date()
    period = parse(args.period) if args.period else period_for(args.kind, today)
    log(f"  report      START    period={period.id} kind={period.kind} ai={'off' if args.no_ai else 'on'}")
    batch, history = load_run(args.run_dir)
    prior = load_prior([args.out] + args.prior_dir, before=period.id)
    pack = build_pack(batch, period, history=history, prior=prior)
    log(f"  report      LINKS    sources={pack.stats['sources']} facts={pack.stats['facts']} "
        f"new_facts={pack.stats['new_facts']} news={pack.stats['news']} prior_reports={len(prior)}")
    kit = yaml.safe_load(args.kit.read_text(encoding="utf-8")) if args.kit.is_file() else {}

    model = None
    if not args.no_ai:
        from mi.core.llm import LLMClient
        settings = load_settings()
        workers = args.workers or int((settings.get("runtime") or {}).get("llm_workers") or 4)
        cache = args.cache_dir or args.out.parent / "report-cache"
        model = writer.Model(LLMClient(settings), cache, workers=workers, log=log)

    written, audit, by_model = writer.write(pack, model, kit, today.isoformat(), log=log)
    items_audit = Audit()
    quiz_items, cards, quiz_by_model = quiz.generate(pack, model if by_model else None, written["stories"], items_audit)
    audit.events += items_audit.events
    index = export.read_index(args.out)
    report = export.compose(pack, written, quiz_items, cards, number=export.issue_number(index, period.id, period.kind),
                            published=today, written_by_model=by_model)
    report["quality"] = score.score_report(pack, report["stories"], kit)
    quality = report["quality"]
    log(f"  report      SCORE    average={quality['average']}/10 pass={'yes' if quality['pass'] else 'no'} "
        + " ".join(f"{key}={value}" for key, value in quality["criteria"].items()))
    meta = {"period": period.id, "by_model": by_model, "quiz_by_model": quiz_by_model,
            "calls": model.calls if model else 0, "cached": model.cached if model else 0,
            "failed": model.failed if model else 0, "seconds": round(time.monotonic() - started, 1),
            "stats": {k: v for k, v in pack.stats.items() if k != "quality"},
            "score": {"average": quality["average"], "pass": quality["pass"]}}
    entry = export.save(args.out, report, audit, meta)
    log(f"  report      DONE     id={period.id} number={entry['number']} stories={entry['counts']['stories']} "
        f"quiz={entry['counts']['quiz']} cards={entry['counts']['cards']} by_model={int(by_model)} "
        f"calls={meta['calls']} cached={meta['cached']} failed={meta['failed']} seconds={meta['seconds']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
