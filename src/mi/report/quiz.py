"""Quiz (numeric guess with a slider) and flashcards for the "Ôn nhanh" page.

The model proposes items from the final stories; code keeps only items whose answer is in the cited
sources (or a story's written calculation), whose slider range is fair, and which do not repeat.
A few items from earlier reports come back as review items (spaced repetition). Without a model,
items are built from the scorecard figures.
"""

from __future__ import annotations

import math
import re
from typing import Any

from mi.report import build, prompts
from mi.report.check import Audit, Support, calc_results, numbers_in, refs_in, strip_bad_refs
from mi.report.pack import Pack


def _fmt(value: float) -> str:
    return build.vn_number(value)


def _nice_step(span: float) -> float:
    raw = span / 100
    magnitude = 10 ** math.floor(math.log10(raw)) if raw > 0 else 1
    for step in (1, 2, 5, 10):
        if raw <= step * magnitude:
            return step * magnitude
    return 10 * magnitude


def fair_range(answer: float, unit: str) -> tuple[float, float, float]:
    """A slider range that holds the answer away from both ends and from the exact middle."""
    if unit == "%" and 0 <= answer <= 100:
        top = min(100.0, max(20.0, build.nice_max([answer * 1.8])))
        low = 0.0
    else:
        top = build.nice_max([abs(answer) * 1.9 or 10])
        low = 0.0 if answer >= 0 else -top
    step = _nice_step(top - low)
    if answer != round(answer) and step >= 1:
        step = 0.1 if top <= 50 else 1
    if abs((low + top) / 2 - answer) < step:
        top += step * 10
    return low, top, step


def _support_for(pack: Pack, stories: list[dict[str, Any]], src: str, story: int | None) -> tuple[Support, list[float]]:
    numbers = refs_in(src)
    text = pack.source_text(numbers)
    derived: list[float] = []
    if story is not None and 0 <= story < len(stories):
        text += " \n" + " ".join((stories[story].get("context") or []) + (stories[story].get("what") or []))
        derived = calc_results(stories[story].get("calc") or "")[0]
    return Support(text), derived


def check_quiz(pack: Pack, stories: list[dict[str, Any]], items: list[Any], audit: Audit) -> list[dict[str, Any]]:
    known, out, seen = pack.source_numbers(), [], set()
    for index, item in enumerate(items):
        where = f"quiz[{index}]"
        if not isinstance(item, dict):
            continue
        try:
            answer, low, high, step = (float(item[key]) for key in ("answer", "min", "max", "step"))
        except (KeyError, TypeError, ValueError):
            audit.note(where, "removed_quiz", "missing number fields")
            continue
        text, src = str(item.get("text") or "").strip(), strip_bad_refs(str(item.get("src") or ""), known)
        story = item.get("story") if isinstance(item.get("story"), int) else None
        if not text or not refs_in(src):
            audit.note(where, "removed_quiz", "no question or no source")
            continue
        support, derived = _support_for(pack, stories, src, story)
        if not (support.has({answer}) or any(abs(answer - d) <= max(0.051, abs(d) * 0.005) for d in derived)):
            audit.note(where, "removed_quiz", f"answer {answer} not in sources · {text}")
            continue
        if any(abs(v - answer) < 1e-9 for _, values in numbers_in(text) for v in values):
            audit.note(where, "removed_quiz", "the question gives the answer away")
            continue
        unit = str(item.get("unit") or "")
        if not (low < answer < high) or step <= 0 or (high - low) / step > 2000 or abs((low + high) / 2 - answer) < step / 2:
            low, high, step = fair_range(answer, unit)
            audit.note(where, "fixed_quiz_range", f"{low}-{high} step {step}")
        key = re.sub(r"\W+", " ", text.lower()).strip()
        if key in seen:
            continue
        seen.add(key)
        clean = lambda x: int(x) if abs(x - round(x)) < 1e-9 else round(x, 4)
        out.append({"kind": str(item.get("kind") or "Câu hỏi")[:60], "text": text[:240], "min": clean(low), "max": clean(high),
                    "step": clean(step), "unit": unit[:10], "answer": clean(answer), "why": str(item.get("why") or "")[:400],
                    "src": src, "story": story if story is not None and 0 <= story < len(stories) else None})
    return out[:8]


def check_cards(pack: Pack, stories: list[dict[str, Any]], items: list[Any], audit: Audit) -> list[dict[str, Any]]:
    known, out, seen = pack.source_numbers(), [], set()
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        q, a = str(item.get("q") or "").strip(), str(item.get("a") or "").strip()
        src = strip_bad_refs(str(item.get("src") or ""), known)
        story = item.get("story") if isinstance(item.get("story"), int) else None
        if not q or not a or not refs_in(src):
            continue
        support, derived = _support_for(pack, stories, src, story)
        missing = support.unsupported(a, derived)
        if missing:
            audit.note(f"flashcards[{index}]", "removed_card", f"{', '.join(missing)} · {a}")
            continue
        key = re.sub(r"\W+", " ", q.lower()).strip()
        if key in seen:
            continue
        seen.add(key)
        out.append({"q": q[:200], "a": a[:200], "note": str(item.get("note") or "")[:300], "src": src,
                    "story": story if story is not None and 0 <= story < len(stories) else None})
    return out[:16]


def review_items(pack: Pack, limit: int = 2) -> list[dict[str, Any]]:
    """Earlier quiz items brought back once (spaced repetition), marked `review`."""
    out = []
    for report in pack.prior[:2]:
        for item in (report.get("quiz") or [])[:limit]:
            if isinstance(item, dict) and not item.get("review"):
                out.append(dict(item, review=True, kind="Ôn lại · " + str(item.get("kind") or ""), story=None,
                                src=""))
        if out:
            break
    return out[:limit]


def fallback(pack: Pack) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    quiz, cards = [], []
    for fact in [f for f in pack.facts if f["kind"] == "figure" and f["value"] is not None][:24]:
        unit = "%" if fact["unit"] == "%" else ("tỷ" if "bn" in (fact["unit"] or "") or "tỷ" in fact["display"] else "")
        if len(quiz) < 6:
            low, high, step = fair_range(float(fact["value"]), unit)
            quiz.append({"kind": f"Số {len(quiz) + 1} · {fact['company']}",
                         "text": f"{fact['label']} của {fact['company']} kỳ {fact['period']} là bao nhiêu?",
                         "min": low, "max": high, "step": step, "unit": unit, "answer": fact["value"],
                         "why": f"Số {fact['display']} lấy từ nguồn [{fact['n']}].", "src": f"[{fact['n']}]", "story": None})
        cards.append({"q": f"{fact['label']} · {fact['company']} · {fact['period']}?", "a": fact["display"],
                      "note": fact["quote"][:200], "src": f"[{fact['n']}]", "story": None})
    return quiz, cards[:16]


def generate(pack: Pack, model: Any, stories: list[dict[str, Any]], audit: Audit) -> tuple[list[dict[str, Any]], list[dict[str, Any]], bool]:
    """(quiz, flashcards, written_by_model)."""
    answer = None
    if model is not None and stories:
        cited = set()
        for story in stories:
            cited |= refs_in(" ".join((story.get("context") or []) + (story.get("what") or [])))
        compact = [{"index": i, "company": s["company"], "title": s["title"], "stat": s.get("stat"),
                    "stat_label": s.get("stat_label"), "context": s.get("context") or [], "what": s["what"], "calc": s.get("calc"),
                    "bottom_line": s.get("bottom_line")} for i, s in enumerate(stories)]
        answer = model.ask("quiz", {"instructions": prompts.QUIZ, "period": pack.period.label, "stories": compact,
                                    "evidence": pack.fact_lines([f for f in pack.facts if f["n"] in cited], limit=12000)})
    if isinstance(answer, dict):
        quiz = check_quiz(pack, stories, answer.get("quiz") or [], audit)
        cards = check_cards(pack, stories, answer.get("flashcards") or [], audit)
        if quiz or cards:
            return quiz + review_items(pack), cards, True
    quiz, cards = fallback(pack)
    return quiz + review_items(pack), cards, False
