"""Demo scorecard: read-only quality, API and latency figures from a state directory; never calls a model.

    python -m mi.eval.scorecard --state-dir var/live/state [--runs 5] [--out scorecard.json]

Content checks are rules over the stored insight cards and their source passages. API figures come from
llm_calls.jsonl (written by LLMClient since metrics were added); run and stage timings from the run logs.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sqlite3
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from mi.core.config import PROJECT_ROOT
from mi.reference.entities import folded

TRACKED = ("hc", "fe", "hds", "mc")
# Target per check: (threshold, higher_is_better). Shown as PASS/WARN beside each figure.
TARGETS = {
    "grounded": (0.95, True), "numbers_supported": (0.95, True), "company_named": (0.90, True),
    "vietnamese": (0.95, True), "duplicate_cards": (0.05, False), "dated": (0.80, True),
    "stale_news": (0.10, False), "validator_pass": (0.70, True), "api_success": (0.98, True),
    "api_retry": (0.05, False), "truncated": (0.01, False), "cache_hit": (0.50, True),
}
VI = re.compile(r"[àáảãạăằắẳẵặâầấẩẫậđèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ]", re.I)
NUMBER = re.compile(r"\d+(?:[.,/]\d+)*")
STAGE = re.compile(r"^\s+(\w[\w-]*)\s+DONE\s+([\d.]+)s\b")
LINKS = re.compile(r"insights\s+DONE\s+documents=\d+ batches=(\d+) cached=(\d+) revalidated=(\d+) stale=(\d+)")


def _current(db, collection):
    query = ("select key, payload, recorded_at from records r where collection=? and revision="
             "(select max(revision) from records where collection=r.collection and key=r.key)")
    return {key: (json.loads(payload), at) for key, payload, at in db.execute(query, (collection,))}


def _first_seen(db, collection):
    return dict(db.execute("select key, min(recorded_at) from records where collection=? group by key", (collection,)))


def _rate(part, whole):
    return round(part / whole, 3) if whole else None


def _verdict(name, value):
    if value is None or name not in TARGETS:
        return None
    target, higher = TARGETS[name]
    return "PASS" if (value >= target if higher else value <= target) else "WARN"


def _pct(values, q):
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(round(q * (len(ordered) - 1))))]


def _numbers(text):
    """Numbers with "." and "," removed: a Vietnamese summary writes 6,5 / 1.390 where an English source
    writes 6.5 / 1,390. Dates keep their slashes."""
    found = set()
    for token in NUMBER.findall(text or ""):
        token = token.rstrip(".,/")
        if any(ch.isdigit() for ch in token):
            found.add(token.replace(".", "").replace(",", "").lstrip("0") or "0")
    return found


def _dashboard():
    path = PROJECT_ROOT / "app" / "backend" / "dashboard.py"
    spec = importlib.util.spec_from_file_location("mi_dashboard_for_scorecard", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _published(state):
    """sha256 of a fetched file -> publication date (date object), as the dashboard shows it."""
    try:
        history = json.loads((state / "source_history.json").read_text(encoding="utf-8"))
        published_of = _dashboard().published_of
    except (OSError, ValueError, AttributeError):
        return {}
    found = {}
    for row in [*(history.get("sources") or []), *(history.get("checks") or [])]:
        digest = row.get("sha256") or row.get("content_sha256")
        if digest and digest not in found:
            when = published_of(row)
            if when and when.get("at"):
                try:
                    found[digest] = datetime.fromisoformat(str(when["at"])[:10]).date()
                except ValueError:
                    pass
    return found


def insight_checks(db, state, entities, lookback_days):
    from mi.research_insights import locate
    from mi.reference.entities import find_mentions

    cards = {key: payload for key, (payload, _) in _current(db, "research_insights").items()
             if payload.get("status") != "withdrawn"}
    created = _first_seen(db, "research_insights")
    wanted = {card["document_id"] for card in cards.values()}
    passages, by_doc = {}, defaultdict(str)
    for payload, in db.execute("select payload from records where collection='chunks'"):
        chunk = json.loads(payload)
        if chunk.get("document_id") in wanted:
            passages[chunk["id"]] = chunk
            by_doc[chunk["document_id"]] += "\n" + (chunk.get("text") or "")
    published = _published(state)

    issues = defaultdict(list)
    counts = Counter()
    lags = []
    for key, card in cards.items():
        source = card.get("source") or {}
        chunk = passages.get(card.get("chunk_id")) or {}
        text, quote, label = chunk.get("text") or "", source.get("quote") or "", card.get("headline", "")[:70]
        counts["cards"] += 1
        if locate(text, quote):
            counts["grounded"] += 1
        else:
            issues["quote_not_found"].append(label)
        known = _numbers(text)
        # A date the summary rewrites ("September 30, 2025" -> 30/9/2025) counts when its year is in the source.
        missing = {n for n in _numbers(card.get("summary")) - known
                   if not ("/" in n and n.rsplit("/", 1)[-1] in known)}
        if not missing:
            counts["numbers_supported"] += 1
        elif missing <= _numbers(by_doc[card["document_id"]]):
            counts["numbers_supported"] += 1
            counts["numbers_other_passage"] += 1
        else:
            issues["number_not_in_source"].append(f"{label} -> {', '.join(sorted(missing))}")
        company = card.get("company_id")
        if company and (company in find_mentions(quote, entities) or company in find_mentions(text, entities)):
            counts["company_named"] += 1
        elif company and chunk.get("inherited_entity_id") == company:
            counts["company_named"] += 1
            counts["company_from_context"] += 1
        else:
            issues["company_not_named"].append(f"{label} [{company or card.get('company_name')}]")
        body = f"{card.get('headline', '')} {card.get('summary', '')}"
        letters = sum(ch.isalpha() for ch in body)
        if letters and len(VI.findall(body)) / letters >= 0.03:
            counts["vietnamese"] += 1
        else:
            issues["not_vietnamese"].append(label)
        if card.get("period"):
            counts["period"] += 1
        when = published.get(source.get("sha256"))
        is_news = "html" in (source.get("content_type") or "")
        counts["news" if is_news else "reports"] += 1
        if when:
            counts["dated"] += 1
            seen = datetime.fromisoformat(created[key].replace(" ", "T")).date()
            age = (seen - when).days
            if is_news:
                lags.append(max(0, age))
                if age > lookback_days:
                    counts["stale_news"] += 1
                    issues["stale_news"].append(f"{label} (đăng {when}, vào hệ thống {seen})")
        else:
            issues["undated"].append(label)

    # Near-duplicates: same company, overlapping summary wording.
    groups = defaultdict(list)
    for key, card in cards.items():
        groups[card.get("company_id")].append((key, set(folded(card.get("summary", "")).split())))
    dup = set()
    for rows in groups.values():
        for i, (a, ta) in enumerate(rows):
            for b, tb in rows[i + 1:]:
                if ta and tb and len(ta & tb) / len(ta | tb) >= 0.35:
                    dup |= {a, b}
                    issues["near_duplicate"].append(f"{cards[a]['headline'][:50]} ~ {cards[b]['headline'][:50]}")
    n = counts["cards"]
    per_company = Counter(card.get("company_id") or "new" for card in cards.values())
    metrics = {
        "cards": n, "news_cards": counts["news"], "report_cards": counts["reports"],
        "grounded": _rate(counts["grounded"], n),
        "numbers_supported": _rate(counts["numbers_supported"], n),
        "numbers_from_other_passage": counts["numbers_other_passage"],
        "company_named": _rate(counts["company_named"], n),
        "company_from_context": counts["company_from_context"],
        "vietnamese": _rate(counts["vietnamese"], n),
        "duplicate_cards": _rate(len(dup), n),
        "with_period": _rate(counts["period"], n),
        "dated": _rate(counts["dated"], n),
        "stale_news": _rate(counts["stale_news"], counts["news"]),
        "news_lag_days_median": statistics.median(lags) if lags else None,
        "per_company": dict(per_company.most_common()),
        "tracked_without_cards": [c for c in TRACKED if not per_company.get(c)],
    }
    return metrics, {k: v[:8] for k, v in issues.items()}, {k: len(v) for k, v in issues.items()}


def validator_checks(db):
    accepted = rejected = 0
    reasons = Counter()
    for run, _ in _current(db, "research_insight_runs").values():
        accepted += len(run.get("ids") or [])
        rejected += int(run.get("rejected") or 0)
        reasons.update(run.get("rejected_reasons") or {})
    errors = _current(db, "research_insight_errors")
    for error, _ in errors.values():
        reasons.update(error.get("rejected_reasons") or {})
    figures = Counter(payload.get("decision") for payload, _ in _current(db, "figure_decisions").values())
    proposed = accepted + rejected
    return {"proposed": proposed, "accepted": accepted, "validator_pass": _rate(accepted, proposed),
            "reject_reasons": dict(reasons.most_common(6)), "failed_batches": len(errors),
            "figures": dict(figures)}


def run_checks(db, logs, last):
    runs = sorted((payload for payload, _ in _current(db, "runs").values() if payload.get("job") == "sync"),
                  key=lambda r: r.get("started_at") or "")[-last:]
    durations = []
    for run in runs:
        try:
            durations.append((datetime.fromisoformat(run["finished_at"]) - datetime.fromisoformat(run["started_at"])).total_seconds())
        except (KeyError, TypeError, ValueError):
            pass
    funnels = [payload for payload, _ in _current(db, "run_funnel").values()]
    funnels = sorted(funnels, key=lambda f: f.get("computed_at") or "")[-last:]
    total = Counter()
    for f in funnels:
        links, retrieval, validation, insights = (f.get(k) or {} for k in ("links", "retrieval", "validation", "insights"))
        total.update({"links": links.get("observed", 0), "stale_links": links.get("stale", 0),
                      "selected": links.get("selected", 0), "fetched": retrieval.get("fetched", 0),
                      "not_accessible": retrieval.get("not_accessible", 0), "accept": validation.get("accept", 0),
                      "hold": validation.get("hold", 0), "reject": validation.get("reject", 0),
                      "cards": insights.get("created", 0), "cards_rejected": insights.get("rejected", 0)})
    stages, batches = defaultdict(list), Counter()
    files = sorted(logs.glob("*.log"), key=lambda p: p.stat().st_mtime)[-last:] if logs.is_dir() else []
    for path in files:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            match = STAGE.match(line)
            if match:
                stages[match.group(1)].append(float(match.group(2)))
            match = LINKS.search(line)
            if match:
                b, cached, revalidated, stale = map(int, match.groups())
                batches.update({"batches": b, "cached": cached + revalidated, "stale": stale})
    return {
        "runs": len(runs), "ok": sum(r.get("result") == "ok" for r in runs),
        "run_seconds_median": round(statistics.median(durations)) if durations else None,
        "run_seconds_max": round(max(durations)) if durations else None,
        "stage_seconds_median": {k: round(statistics.median(v), 1) for k, v in stages.items()},
        "stage_seconds_max": {k: round(max(v), 1) for k, v in stages.items()},
        "funnel": dict(total),
        "cache_hit": _rate(batches["cached"], batches["batches"]),
        "stale_batches_per_run": round(batches["stale"] / len(files)) if files and batches["stale"] else 0,
    }


def api_checks(state):
    path = state / "llm_calls.jsonl"
    if not path.is_file():
        return {"calls": 0, "note": "no llm_calls.jsonl yet: run once after metrics were added"}
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    tasks = defaultdict(list)
    for row in rows:
        tasks[row["task"]].append(row)
    per_task = {}
    for task, items in tasks.items():
        ms = [r["ms"] for r in items if r.get("ok")]
        per_task[task] = {
            "calls": len(items), "ok": sum(bool(r.get("ok")) for r in items),
            "p50_s": round(_pct(ms, 0.5) / 1000, 1) if ms else None,
            "p95_s": round(_pct(ms, 0.95) / 1000, 1) if ms else None,
            "retried": sum((r.get("attempts") or 1) > 1 for r in items),
            "input_tokens": sum(r.get("input_tokens") or 0 for r in items),
            "output_tokens": sum(r.get("output_tokens") or 0 for r in items),
            "request_chars_avg": round(statistics.mean(r.get("request_chars") or 0 for r in items)),
            "truncated": sum(r.get("finish_reason") not in (None, "stop") for r in items),
            "errors": dict(Counter(str(r.get("error")) for r in items if not r.get("ok"))),
        }
    n = len(rows)
    return {"calls": n, "since": rows[0]["at"] if rows else None,
            "api_success": _rate(sum(bool(r.get("ok")) for r in rows), n),
            "api_retry": _rate(sum((r.get("attempts") or 1) > 1 for r in rows), n),
            "truncated": _rate(sum(r.get("finish_reason") not in (None, "stop") for r in rows if r["task"] != "web_search"),
                               sum(r["task"] != "web_search" for r in rows)),
            "per_task": per_task}


def build(state: Path, logs: Path, last: int) -> dict:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))
    from mi.core.config import load_settings
    from mi.reference.registry import load_reference
    settings, reference = load_settings(), load_reference()
    lookback = int((settings.get("collector") or {}).get("news_lookback_days", 30))
    db = sqlite3.connect(state / "metadata.sqlite3")
    insights, examples, issue_counts = insight_checks(db, state, reference.entities, lookback)
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "state": str(state), "news_lookback_days": lookback,
        "insights": insights, "issues": issue_counts, "examples": examples,
        "validator": validator_checks(db), "runs": run_checks(db, logs, last), "api": api_checks(state),
    }
    verdicts = {}
    for section in ("insights", "validator", "runs", "api"):
        for name, value in report[section].items():
            if _verdict(name, value):
                verdicts[name] = _verdict(name, value)
    report["verdicts"] = verdicts
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--state-dir", type=Path, default=PROJECT_ROOT / "var" / "live" / "state")
    parser.add_argument("--logs", type=Path, default=None, help="run logs (default: <state>/../logs)")
    parser.add_argument("--runs", type=int, default=5, help="how many recent runs to time")
    parser.add_argument("--out", type=Path, default=None, help="JSON output (default: <state>/scorecard.json)")
    args = parser.parse_args(argv)
    state = args.state_dir.resolve()
    report = build(state, (args.logs or state.parent / "logs").resolve(), args.runs)
    out = args.out or state / "scorecard.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for section in ("insights", "validator", "runs", "api"):
        print(f"[{section}]")
        for name, value in report[section].items():
            mark = report["verdicts"].get(name, "")
            print(f"  {name:<28} {json.dumps(value, ensure_ascii=False)[:150]} {mark}")
    print("[issues]", json.dumps(report["issues"], ensure_ascii=False))
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
