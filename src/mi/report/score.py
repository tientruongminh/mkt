"""Self-grading against the benchmark rubric (docs/benchmark/benchmark-claude-2026-12-20.md, "Phiếu chấm").

Code only, no model calls. Each story gets 0-2 on five criteria (10 points):
  Mới          0 restates one source · 1 joins two sources · 2 adds a comparison or calculation the press did not
  Vậy thì sao  0 none · 1 generic ("cần theo dõi") · 2 says what it means for Home Credit, with a number
  Nên làm gì   0 none · 1 vague or no named owner/date · 2 concrete task, named owner, date
  Chính xác    0 a number not found in the cited sources · 1 only the headline is unverified · 2 all found
  Chọn lọc     0 award/ESG/PR, or "Mới" built only on old evidence · 1 overlaps another story · 2 clean
The report passes when the average is at least 7/10 and no story scores 0 on accuracy (the benchmark's bar).
These are proxies a machine can check; they flag what a reader should look at, they do not replace one.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any

from mi.report.check import Support, calc_results, numbers_in, refs_in
from mi.report.pack import Pack

CRITERIA = [("moi", "Mới"), ("vay_thi_sao", "Vậy thì sao"), ("nen_lam", "Nên làm gì"),
            ("chinh_xac", "Chính xác"), ("chon_loc", "Chọn lọc")]
PASS_AVERAGE = 7.0

FLUFF = re.compile(r"giải thưởng|vinh danh|top\s*\d+|bảng xếp hạng|\besg\b|thiện nguyện|từ thiện|tài trợ|"
                   r"phát triển bền vững|doanh nghiệp bền vững|nơi làm việc tốt", re.I)
GENERIC = re.compile(r"^(cần|nên|tiếp tục)\s+(theo dõi|quan sát|lưu ý|cập nhật)\b", re.I)
COMPARE = re.compile(r"so với|gấp|chênh|cao hơn|thấp hơn|nhanh hơn|chậm hơn|kế hoạch|cùng kỳ|tiến độ|vượt|hụt", re.I)
DATE = re.compile(r"\d{1,2}/\d{1,2}/\d{4}")


def _day(value: Any) -> date | None:
    """'21/12/2026' (how the pack writes source dates) or a date."""
    if isinstance(value, date):
        return value
    match = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", str(value or ""))
    return date(int(match[3]), int(match[2]), int(match[1])) if match else None


def _texts(story: dict[str, Any]) -> list[str]:
    # "context" (the situation before the news, from history) counts: a comparison there is the analyst's work.
    return [story.get("title") or ""] + list(story.get("context") or []) + list(story.get("what") or []) + \
        [point.get("text") or "" for point in story.get("sowhat") or []]


def _cited(story: dict[str, Any]) -> set[int]:
    numbers: set[int] = set()
    for text in story.get("what") or []:
        numbers |= refs_in(text)
    return numbers or refs_in(story.get("sources") or "")


def score_story(pack: Pack, story: dict[str, Any], owners: set[str], others: list[dict[str, Any]]) -> dict[str, Any]:
    cited = _cited(story)
    notes: list[str] = []
    derived, _wrong = calc_results(story.get("calc") or "")

    # Mới: a calculation that checks out, or a comparison across two or more sources.
    compares = any(COMPARE.search(text) for text in _texts(story))
    if derived or (len(cited) >= 2 and compares):
        moi = 2
    elif len(cited) >= 2 or compares:
        moi = 1
    else:
        moi = 0
        notes.append("chỉ kể lại một nguồn")

    # Vậy thì sao: meaning for Home Credit, with a number.
    sowhat = [point.get("text") or "" for point in story.get("sowhat") or [] if point.get("text")]
    specific = [text for text in sowhat if not GENERIC.match(text.strip())]
    if specific and any(numbers_in(text) for text in specific + [story.get("bottom_line") or ""]):
        vay = 2
    elif specific:
        vay = 1
        notes.append("tác động lên Home Credit chưa có số")
    else:
        vay = 0
        notes.append("thiếu phần vậy thì sao")

    # Nên làm gì: a concrete task, a known owner, a real date.
    todos = [todo for todo in story.get("todo") or [] if todo.get("task")]
    good = [todo for todo in todos if todo.get("owner") in owners and DATE.search(todo.get("due") or "")
            and len((todo.get("task") or "").split()) >= 5]
    nen = 2 if good else 1 if todos else 0
    if nen < 2:
        notes.append("việc cần làm thiếu khối phụ trách hoặc hạn" if todos else "thiếu việc cần làm")

    # Chính xác: every number found again in the cited evidence (or produced by the written calculation).
    support = Support(pack.source_text(cited))
    body = [text for text in list(story.get("what") or []) + [story.get("stat") or ""] if text]
    body_missing = [token for text in body for token in support.unsupported(text, derived)]
    title_missing = support.unsupported(story.get("title") or "", derived)
    if body_missing:
        chinh = 0
        notes.append("số không tìm thấy trong nguồn: " + ", ".join(sorted(set(body_missing))[:4]))
    elif title_missing:
        chinh = 1
        notes.append("số ở tiêu đề chưa đối chiếu được: " + ", ".join(sorted(set(title_missing))[:4]))
    else:
        chinh = 2

    # Chọn lọc: no fluff, no "new" story built only on old evidence, no overlap with another story.
    dates = [_day(source.get("date")) for source in pack.sources if source.get("n") in cited]
    dates = [day for day in dates if day]
    only_old = bool(dates) and all(day < pack.period.start for day in dates)
    fluff = bool(FLUFF.search(story.get("title") or ""))
    overlap = any(other is not story and (
        (story.get("stat") and story.get("stat") == other.get("stat")) or
        (cited and cited == _cited(other))) for other in others)
    if fluff or (only_old and story.get("status") == "Mới"):
        chon = 0
        notes.append("tin giải thưởng/PR" if fluff else "gắn nhãn Mới nhưng mọi nguồn đều cũ hơn kỳ này")
    elif overlap:
        chon = 1
        notes.append("trùng ý với câu chuyện khác")
    else:
        chon = 2

    scores = {"moi": moi, "vay_thi_sao": vay, "nen_lam": nen, "chinh_xac": chinh, "chon_loc": chon}
    return {"title": story.get("title") or "", "company": story.get("company") or "", "scores": scores,
            "total": sum(scores.values()), "notes": notes}


def score_report(pack: Pack, stories: list[dict[str, Any]], kit: dict[str, Any]) -> dict[str, Any]:
    owners = set(kit.get("owners") or []) | {topic.get("owner") for topic in kit.get("topics") or [] if topic.get("owner")}
    rows = [score_story(pack, story, owners, stories) for story in stories]
    average = round(sum(row["total"] for row in rows) / len(rows), 1) if rows else 0.0
    criteria = {key: round(sum(row["scores"][key] for row in rows) / len(rows), 2) if rows else 0.0 for key, _ in CRITERIA}
    passed = bool(rows) and average >= PASS_AVERAGE and all(row["scores"]["chinh_xac"] > 0 for row in rows)
    return {"rubric": "benchmark-2026-12-20", "labels": dict(CRITERIA), "stories": rows, "average": average,
            "criteria": criteria, "pass": passed, "bar": f"trung bình ≥ {PASS_AVERAGE:g}/10 và không câu chuyện nào sai số"}
