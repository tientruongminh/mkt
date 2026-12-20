"""The report-writing agent: analysts in parallel, an editor, a critic, then code checks.

The model never sees an instruction from the evidence (it is passed as data), never chooses a source
number that does not exist, and never gets the last word on a number: `validate` removes any figure
that is not in the cited sources or a written calculation, and relabels unsupported claims as inference.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

from mi.report import build, prompts
from mi.report.check import Audit, Support, calc_results, refs_in, strip_bad_refs
from mi.report.pack import HC, Pack

TRENDS = {"▲ mạnh lên", "▼ yếu đi", "● giữ nguyên", "● mới theo dõi", "● mới"}
STATUSES = {"Mới", "Cập nhật", "Theo dõi"}
DUE = re.compile(r"\b\d{1,2}/\d{1,2}/\d{4}\b")


class Model:
    """Cached, counted access to the hosted model. Answers are cached by contract version and input."""

    def __init__(self, client: Any, cache_dir: Path | None, workers: int = 4,
                 log: Callable[[str], None] = print) -> None:
        self.client, self.cache_dir, self.workers, self.log = client, cache_dir, max(1, workers), log
        self.calls = self.cached = self.failed = 0

    def ask(self, task: str, inputs: dict[str, Any]) -> dict[str, Any] | None:
        key = hashlib.sha256(json.dumps([prompts.PROMPT_VERSION, task, inputs], ensure_ascii=False,
                                        sort_keys=True, default=str).encode()).hexdigest()
        path = self.cache_dir / f"{key}.json" if self.cache_dir else None
        if path and path.is_file():
            self.cached += 1
            return json.loads(path.read_text(encoding="utf-8"))
        try:
            self.calls += 1
            answer = self.client.complete(f"{prompts.PROMPT_VERSION}.{task}", inputs, contains_internal_data=False)
        except Exception as exc:      # one failed call degrades that part, never the whole report
            self.failed += 1
            self.log(f"  report      WARN     task={task} error={type(exc).__name__}")
            return None
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(answer, ensure_ascii=False), encoding="utf-8")
        return answer

    def map(self, task: str, jobs: list[dict[str, Any]]) -> list[dict[str, Any] | None]:
        with ThreadPoolExecutor(max_workers=min(self.workers, max(1, len(jobs)))) as pool:
            return list(pool.map(lambda inputs: self.ask(task, inputs), jobs))


# -- small coercion helpers ---------------------------------------------------------------------

def _text(value: Any, limit: int = 600) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _points(value: Any) -> list[dict[str, Any]]:
    out = []
    for item in _list(value):
        if isinstance(item, dict) and _text(item.get("text")):
            out.append({"text": _text(item["text"]), "inference": bool(item.get("inference"))})
        elif isinstance(item, str) and item.strip():
            out.append({"text": _text(item), "inference": True})
    return out


def _int(value: Any, low: int, high: int, default: int | None = None) -> int | None:
    try:
        number = int(round(float(value)))
    except (TypeError, ValueError):
        return default
    return min(high, max(low, number))


# -- the agent ----------------------------------------------------------------------------------

def _kit_text(kit: dict[str, Any]) -> list[dict[str, str]]:
    return [{"id": row.get("id"), "question": row.get("question"), "owner": row.get("owner")}
            for row in kit.get("topics") or []]


def analyst_jobs(pack: Pack, kit: dict[str, Any], published: str) -> list[tuple[str, dict[str, Any]]]:
    jobs = []
    owners = kit.get("owners") or []
    for company in build.core_companies(pack, limit=8):
        facts = pack.facts_for(company["id"])
        news = pack.news_lines(company["id"], limit=25)
        if not facts and not news:
            continue
        jobs.append((company["id"], {
            "instructions": prompts.ANALYST, "company": company["name"],
            "is_benchmark": company["id"] == HC, "period": pack.period.label, "published": published,
            "kit": _kit_text(kit), "owners": owners,
            "facts": pack.fact_lines(facts, limit=16000), "history": pack.series_lines(company["id"]),
            "benchmark_history": "" if company["id"] == HC else pack.series_lines(HC),
            "news": news, "earlier_reports": pack.prior_lines()[:6000],
        }))
    market_facts = pack.facts_for(None)
    jobs.append(("market", {
        "instructions": prompts.ANALYST, "company": "Toàn ngành", "is_benchmark": False,
        "period": pack.period.label, "published": published, "kit": _kit_text(kit), "owners": owners,
        "facts": pack.fact_lines(market_facts, limit=12000),
        "history": "\n".join(f"{row['name']}: {pack.series_lines(row['id'])}" for row in build.core_companies(pack, 8)),
        "news": pack.news_lines(None, limit=60), "earlier_reports": pack.prior_lines()[:6000],
    }))
    return jobs


def _finding(raw: dict[str, Any], company: str) -> dict[str, Any] | None:
    what = [_text(item, 400) for item in _list(raw.get("what")) if _text(item)]
    title = _text(raw.get("title"), 240)
    if not title or not what:
        return None
    story = {
        "company": company, "confidence": _int(raw.get("confidence"), 1, 3, 2),
        "status": raw.get("status") if raw.get("status") in STATUSES else "Mới",
        "title": title, "stat": _text(raw.get("stat"), 30), "stat_label": _text(raw.get("stat_label"), 120),
        "context": [_text(item, 400) for item in _list(raw.get("context")) if _text(item)][:4],
        "what": what[:6], "calc": _text(raw.get("calc"), 400), "sowhat": _points(raw.get("sowhat"))[:4],
        "todo": [{"owner": _text(t.get("owner"), 40) or "Chiến lược", "task": _text(t.get("task"), 240),
                  "due": _text(t.get("due"), 20)} for t in _list(raw.get("todo")) if isinstance(t, dict) and _text(t.get("task"))][:3],
        "sources": "", "confidence_note": _text(raw.get("confidence_note"), 160),
        "bottom_line": _text(raw.get("bottom_line"), 300),
        "change": [_text(item, 240) for item in _list(raw.get("change")) if _text(item)][:3],
        "kit": _text(raw.get("kit"), 20), "importance": _int(raw.get("importance"), 1, 5, 3),
    }
    progress, target = _int(raw.get("progress"), 0, 100), _int(raw.get("target"), 0, 100)
    if progress is not None and target is not None:
        story["progress"], story["target"] = progress, target
    return story


def run_analysts(model: Model, pack: Pack, kit: dict[str, Any], published: str) -> dict[str, dict[str, Any]]:
    jobs = analyst_jobs(pack, kit, published)
    answers = model.map("analyst", [inputs for _, inputs in jobs])
    out = {}
    for (key, inputs), answer in zip(jobs, answers):
        if not isinstance(answer, dict):
            continue
        company = inputs["company"]
        findings = [_finding(item, company) for item in _list(answer.get("findings")) if isinstance(item, dict)]
        out[key] = {"company": company, "answer": answer, "findings": [f for f in findings if f]}
    return out


def run_editor(model: Model, pack: Pack, analysts: dict[str, dict[str, Any]], kit: dict[str, Any],
               published: str) -> dict[str, Any] | None:
    findings = {f"{key}.{index}": {k: v for k, v in finding.items() if k not in {"sources"}}
                for key, row in analysts.items() for index, finding in enumerate(row["findings"])}
    if not findings:
        return None
    briefs = {key: {"company": row["company"], "trend": row["answer"].get("trend"), "thesis": row["answer"].get("thesis"),
                    "thesis_check": row["answer"].get("thesis_check"), "synthesis": row["answer"].get("synthesis"), "calendar": row["answer"].get("calendar"),
                    "need_more": row["answer"].get("need_more"), "overview": row["answer"].get("overview"),
                    "groups": row["answer"].get("groups")}
              for key, row in analysts.items()}
    landscape = build.landscape(pack)
    return model.ask("editor", {
        "instructions": prompts.EDITOR, "period": pack.period.label, "published": published,
        "owners": kit.get("owners") or [], "reader": kit.get("reader"), "findings": findings, "analysts": briefs,
        "landscape_points": landscape["points"], "news": pack.news_lines(None, limit=50),
        "earlier_reports": pack.prior_lines()[:5000],
    })


def run_critic(model: Model, pack: Pack, report: dict[str, Any]) -> dict[str, Any] | None:
    draft = {key: report.get(key) for key in ("headline", "summary", "decisions", "stories", "theses", "overview")}
    numbers = set()
    for text in _walk_text(draft):
        numbers |= refs_in(text)
    evidence = pack.fact_lines([fact for fact in pack.facts if fact["n"] in numbers], limit=20000)
    return model.ask("critic", {"instructions": prompts.CRITIC, "draft": draft, "evidence": evidence,
                                "sources": pack.source_lines(numbers)})


# -- applying the critic's fixes ----------------------------------------------------------------

_PATH = re.compile(r"(\w+)|\[(\d+)\]")


def _resolve(document: dict[str, Any], path: str) -> tuple[Any, Any] | None:
    """(container, key) for a path such as 'stories[2].sowhat[1].text'."""
    parts = [(m[1], m[2]) for m in _PATH.finditer(path or "")]
    if not parts:
        return None
    node: Any = document
    steps = [name if name else int(index) for name, index in parts]
    for step in steps[:-1]:
        try:
            node = node[step]
        except (KeyError, IndexError, TypeError):
            return None
    last = steps[-1]
    try:
        node[last]
    except (KeyError, IndexError, TypeError):
        return None
    return node, last


def apply_critic(report: dict[str, Any], critic: dict[str, Any] | None, audit: Audit) -> None:
    if not isinstance(critic, dict):
        return
    deletions = []
    for issue in _list(critic.get("issues")):
        if not isinstance(issue, dict):
            continue
        found = _resolve(report, str(issue.get("path") or ""))
        if found is None:
            continue
        container, key = found
        fix = issue.get("fix")
        target, field = container, key
        if isinstance(container[key], dict) and "text" in container[key]:      # a sowhat/strength point
            target, field = container[key], "text"
        if not isinstance(target[field], str):
            continue
        if isinstance(key, str) and key in {"due", "owner"} and isinstance(container, dict) and container.get(key):
            # Owners and dates are proposals, not facts; a critic that "removes" them for lack of evidence is wrong.
            audit.note(str(issue.get("path")), "critic_ignored", _text(issue.get("problem"), 200))
            continue
        if fix == "":
            deletions.append((container, key))
            audit.note(str(issue.get("path")), "critic_removed", _text(issue.get("problem"), 200))
            continue
        if isinstance(fix, str) and fix.strip():
            target[field] = _text(fix, 600)
            audit.note(str(issue.get("path")), "critic_fixed", _text(issue.get("problem"), 200))
        if issue.get("make_inference") is True and isinstance(target, dict) and "inference" in target:
            target["inference"] = True
    for container, key in sorted(deletions, key=lambda row: row[1] if isinstance(row[1], int) else 0, reverse=True):
        if isinstance(container, list) and isinstance(key, int) and key < len(container):
            container.pop(key)
        elif isinstance(container, dict):
            container[key] = ""


# -- code validation ----------------------------------------------------------------------------

def _walk_text(node: Any):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for value in node.values():
            yield from _walk_text(value)
    elif isinstance(node, list):
        for value in node:
            yield from _walk_text(value)


def _clean_refs(node: Any, known: set[int]) -> Any:
    if isinstance(node, str):
        return strip_bad_refs(node, known)
    if isinstance(node, dict):
        return {key: _clean_refs(value, known) for key, value in node.items()}
    if isinstance(node, list):
        return [_clean_refs(value, known) for value in node]
    return node


# A sentence that only reports what a source leaves out ("nguồn không nêu…") tells a manager nothing.
ABSENCE = re.compile(r"\b(nguồn|bài viết|bài báo|thông cáo|tin)( này| tuần này| kỳ này| tin)?\s+(không|chưa)\s+"
                     r"(nêu|đề cập|công bố|cho biết|nói rõ)|\bchưa có (số liệu|thông tin|dữ liệu) (mới|cụ thể)", re.I)


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w+", re.sub(r"\[\d+\]", "", text.lower())))


def _same(text: str, other: str) -> bool:
    """Most of the words of one sentence are already in the other: a repeat, not new information."""
    a, b = _words(text), _words(other)
    return bool(a) and len(a & b) / len(a) >= 0.8


def validate_story(pack: Pack, story: dict[str, Any], where: str, audit: Audit) -> dict[str, Any] | None:
    story.setdefault("context", [])
    cited = set()
    for text in story["what"] + story["context"]:
        cited |= refs_in(text)
    support = Support(pack.source_text(cited))
    derived, wrong = calc_results(story.get("calc") or "")
    if wrong:
        audit.note(where + ".calc", "removed_wrong_calc", "; ".join(wrong))
        story["calc"] = ""
        derived = []

    def checked(field: str) -> list[str]:
        out = []
        for index, text in enumerate(story[field]):
            own = refs_in(text)
            if ABSENCE.search(text):
                audit.note(f"{where}.{field}[{index}]", "removed_absence", text)
                continue
            if not own:
                audit.note(f"{where}.{field}[{index}]", "removed_uncited", text)
                continue
            missing = Support(pack.source_text(own)).unsupported(text, derived)
            if missing:
                audit.note(f"{where}.{field}[{index}]", "removed_unsupported_number", f"{', '.join(missing)} · {text}")
                continue
            if field == "what" and _same(text, story["title"]):
                audit.note(f"{where}.{field}[{index}]", "removed_repeat_of_title", text)
                continue
            out.append(text)
        return out

    kept = checked("what")
    story["context"] = checked("context")
    if not kept:
        audit.note(where, "removed_story", story["title"])
        return None
    story["what"] = kept
    extra = derived
    if story.get("stat") and support.unsupported(story["stat"], extra):
        audit.note(where + ".stat", "removed_unsupported_number", story["stat"])
        story["stat"], story["stat_label"] = "", ""
    missing = support.unsupported(story["title"], extra)
    if missing:
        audit.note(where + ".title", "flagged_unsupported_number", ", ".join(missing))
        story["title"] = re.sub(r"\s+", " ", story["title"])
        story["confidence"] = 1
    story["sowhat"] = [point for point in story["sowhat"] if not ABSENCE.search(point["text"])]
    if story.get("bottom_line") and _same(story["bottom_line"], story["title"]):
        audit.note(where + ".bottom_line", "removed_repeat_of_title", story["bottom_line"])
        story["bottom_line"] = ""
    for index, point in enumerate(story["sowhat"]):
        if not point["inference"] and support.unsupported(point["text"], extra):
            point["inference"] = True
            audit.note(f"{where}.sowhat[{index}]", "relabelled_inference", point["text"])
    story["todo"] = [todo for todo in story["todo"] if todo["task"]]
    for todo in story["todo"]:
        if not DUE.search(todo["due"]):
            todo["due"] = todo["due"] or "trong kỳ tới"
    if "progress" in story and support.unsupported(f"{story['progress']}%", extra + [story["progress"]]) and \
            not support.has({float(story["progress"])}):
        story.pop("progress", None), story.pop("target", None)
    story["sources"] = " ".join(f"[{n}]" for n in sorted(cited))
    for key in ("kit", "importance"):
        story.pop(key, None)
    return story


def validate(pack: Pack, report: dict[str, Any], audit: Audit) -> dict[str, Any]:
    known = pack.source_numbers()
    report = _clean_refs(report, known)
    stories = []
    for index, story in enumerate(report.get("stories") or []):
        checked = validate_story(pack, story, f"stories[{index}]", audit)
        if checked:
            stories.append(checked)
    report["stories"] = stories
    everything = Support(pack.source_text(known))
    allowed = [value for story in stories for value in calc_results(story.get("calc") or "")[0]]
    for index, item in enumerate(report.get("summary") or []):
        missing = everything.unsupported(f"{item.get('claim', '')} {item.get('rest', '')}", allowed)
        if missing:
            audit.note(f"summary[{index}]", "flagged_unsupported_number", ", ".join(missing))
    kpis = []
    for index, kpi in enumerate(((report.get("overview") or {}).get("kpis")) or []):
        own = refs_in(kpi.get("src") or "")
        if own and not Support(pack.source_text(own)).unsupported(kpi.get("v") or ""):
            kpis.append(kpi)
        else:
            audit.note(f"overview.kpis[{index}]", "removed_unsupported_number", f"{kpi.get('v')} {kpi.get('l')}")
    if report.get("overview"):
        report["overview"]["kpis"] = kpis
    return report


# -- assembling ---------------------------------------------------------------------------------

def assemble(pack: Pack, analysts: dict[str, dict[str, Any]], editor: dict[str, Any] | None) -> dict[str, Any]:
    """The written parts of the report from the analysts and the editor (before the critic)."""
    findings = {f"{key}.{index}": finding for key, row in analysts.items() for index, finding in enumerate(row["findings"])}
    order = [key for key in _list((editor or {}).get("stories")) if key in findings]
    if not order:      # editor missing: best findings by importance, at most 2 per company
        ranked = sorted(findings, key=lambda key: (-findings[key].get("importance", 3), key))
        per: dict[str, int] = {}
        for key in ranked:
            company = key.split(".")[0]
            if per.get(company, 0) < 2:
                order.append(key)
                per[company] = per.get(company, 0) + 1
        order = order[:8]
    stories = [copy.deepcopy(findings[key]) for key in dict.fromkeys(order)][:9]
    market = (analysts.get("market") or {}).get("answer") or {}
    editor = editor or {}
    overview = editor.get("overview") if isinstance(editor.get("overview"), dict) else market.get("overview") or {}
    profiles, rows, signposts, calendar, need_more = [], [], [], [], []
    for key, row in analysts.items():
        answer = row["answer"]
        if key == "market":
            continue
        profile = answer.get("profile") if isinstance(answer.get("profile"), dict) else {}
        entry = {"company": row["company"], "trend": answer.get("trend") if answer.get("trend") in TRENDS else "● giữ nguyên",
                 "owner": _text(profile.get("owner"), 200), "business": _text(profile.get("business"), 500),
                 "metrics": [[_text(m[0], 80), _text(m[1], 120)] for m in _list(profile.get("metrics"))
                             if isinstance(m, list) and len(m) == 2][:6],
                 "strengths": _points(profile.get("strengths"))[:4], "weaknesses": _points(profile.get("weaknesses"))[:4],
                 "strategy": _points(profile.get("strategy"))[:4], "moat": _text(profile.get("moat"), 200)}
        if key == HC:
            continue      # Home Credit is the benchmark block, built from data
        profiles.append(entry)
        synthesis = answer.get("synthesis") if isinstance(answer.get("synthesis"), dict) else {}
        if synthesis:
            rows.append({"company": row["company"], "durable": _text(synthesis.get("durable"), 200),
                         "vulnerable": _text(synthesis.get("vulnerable"), 200),
                         "trajectory": _text(synthesis.get("trajectory"), 240)})
        for item in _list(answer.get("signposts")):
            if isinstance(item, dict) and _text(item.get("signal")):
                signposts.append({"who": row["company"], "signal": _text(item.get("signal"), 240), "then": _text(item.get("then"), 240)})
    for key, row in analysts.items():
        for item in _list(row["answer"].get("calendar")):
            if isinstance(item, list) and len(item) == 2 and _text(item[1]):
                calendar.append([_text(item[0], 30), _text(item[1], 300)])
        need_more += [_text(item, 300) for item in _list(row["answer"].get("need_more")) if _text(item)]
    if _list(editor.get("calendar")):
        calendar = [[_text(c[0], 30), _text(c[1], 300)] for c in editor["calendar"] if isinstance(c, list) and len(c) == 2]
    if _list(editor.get("need_more")):
        need_more = [_text(item, 300) for item in editor["need_more"] if _text(item)]
    theses = [{"company": _text(t.get("company"), 60), "trend": t.get("trend") if t.get("trend") in TRENDS else "● giữ nguyên",
               "text": _text(t.get("text"), 240), "check": _text(t.get("check"), 200)}
              for t in _list(editor.get("theses")) if isinstance(t, dict) and _text(t.get("text"))]
    if not theses:
        theses = [{"company": row["company"], "trend": row["answer"].get("trend") if row["answer"].get("trend") in TRENDS else "● giữ nguyên",
                   "text": _text(row["answer"].get("thesis"), 240), "check": _text(row["answer"].get("thesis_check"), 200)}
                  for key, row in analysts.items()
                  if key not in {"market", HC} and _text(row["answer"].get("thesis"))]
    groups = [{"name": _text(g.get("name"), 80), "members": _text(g.get("members"), 160), "text": _text(g.get("text"), 300)}
              for g in _list(market.get("groups")) if isinstance(g, dict) and _text(g.get("name"))]
    news_story = {}
    for link in _list(editor.get("news_story")):
        if isinstance(link, dict):
            n, story = _int(link.get("n"), 1, 10000), _int(link.get("story"), 0, 50)
            if n is not None and story is not None and story < len(stories):
                news_story[n] = story
    return {
        "title": _text(editor.get("title"), 160),
        "headline": _text(editor.get("headline"), 400) or (stories[0]["title"] if stories else ""),
        "summary": [{"claim": _text(s.get("claim"), 200), "rest": _text(s.get("rest"), 300), "owner": _text(s.get("owner"), 40)}
                    for s in _list(editor.get("summary")) if isinstance(s, dict) and _text(s.get("claim"))][:5]
                   or [{"claim": story["title"], "rest": story["bottom_line"], "owner": (story["todo"] or [{}])[0].get("owner", "")}
                       for story in stories[:3]],
        "decisions": [{"owner": _text(d.get("owner"), 40), "due": _text(d.get("due"), 40), "question": _text(d.get("question"), 240),
                       "advice": _text(d.get("advice"), 300)}
                      for d in _list(editor.get("decisions")) if isinstance(d, dict) and _text(d.get("question"))][:4],
        "stories": stories, "theses": theses,
        "overview": {"headline": _text(overview.get("headline"), 300),
                     "kpis": [{"v": _text(k.get("v"), 30), "l": _text(k.get("l"), 160), "src": _text(k.get("src"), 40)}
                              for k in _list(overview.get("kpis")) if isinstance(k, dict) and _text(k.get("v"))][:6],
                     "trends": [{"title": _text(t.get("title"), 160), "points": _points(t.get("points"))[:4]}
                                for t in _list(overview.get("trends")) if isinstance(t, dict) and _text(t.get("title"))][:4]},
        "profiles": profiles,
        "synthesis": {"headline": _text(editor.get("synthesis_headline"), 200) or "Lợi thế bền vững và điểm yếu khó sửa",
                      "rows": rows, "signposts": signposts[:10],
                      "signpost_note": _text(editor.get("signpost_note"), 300)},
        "landscape_headline": _text(editor.get("landscape_headline"), 300), "groups": groups,
        "short_news": [{"text": _text(n.get("text"), 300), "src": _text(n.get("src"), 40)}
                       for n in _list(editor.get("short_news")) if isinstance(n, dict) and _text(n.get("text"))][:6],
        "calendar": calendar[:10], "need_more": list(dict.fromkeys(need_more))[:7], "news_story": news_story,
    }


def write(pack: Pack, model: Model | None, kit: dict[str, Any], published: str,
          log: Callable[[str], None] = print) -> tuple[dict[str, Any], Audit, bool]:
    """(written parts, audit, written_by_model). Falls back to the data-only text when no model answers."""
    audit = Audit()
    if model is None:
        return build.fallback_written(pack), audit, False
    log(f"  report      START    analysts={len(build.core_companies(pack, 8)) + 1} workers={model.workers}")
    analysts = run_analysts(model, pack, kit, published)
    found = sum(len(row["findings"]) for row in analysts.values())
    log(f"  report      LINKS    analysts_done={len(analysts)} findings={found}")
    if not found:
        audit.note("analysts", "fallback", "no analyst returned a finding")
        return build.fallback_written(pack), audit, False
    editor = run_editor(model, pack, analysts, kit, published)
    report = assemble(pack, analysts, editor)
    log(f"  report      LINKS    editor={'ok' if editor else 'missing'} stories={len(report['stories'])}")
    critic = run_critic(model, pack, report)
    apply_critic(report, critic, audit)
    report = validate(pack, report, audit)
    if isinstance(critic, dict) and critic.get("verdict"):
        audit.note("critic", "verdict", _text(critic.get("verdict"), 300))
    log(f"  report      LINKS    critic={'ok' if critic else 'missing'} stories={len(report['stories'])} "
        f"removed={audit.count('removed_unsupported_number') + audit.count('removed_uncited')} "
        f"relabelled={audit.count('relabelled_inference')}")
    if not report["stories"]:
        audit.note("validation", "fallback", "no story survived the checks")
        return build.fallback_written(pack), audit, False
    return report, audit, True
