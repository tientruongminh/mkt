"""Put the parts together into report.json, write it next to the others, and update index.json.

A report id is its period id (2026-W52, 2026-12, ...). Rebuilding the same period replaces that report
and keeps its issue number; every other report stays as it was.
"""

from __future__ import annotations

import json
import os
import re
from datetime import date
from pathlib import Path
from typing import Any

from mi.report import build
from mi.report.check import Audit, refs_in
from mi.report.pack import Pack

SCHEDULE = {
    "day": "Bản tin ngày được tạo sau mỗi lượt chạy tự động.",
    "week": "Phát hành sáng thứ Hai, tổng hợp 7 ngày trước đó.",
    "month": "Phát hành ngày làm việc đầu tiên của tháng, gộp các báo cáo tuần và bảng so sánh cuối tháng.",
    "year": "Phát hành tháng 1, tổng kết năm và luận điểm cho từng đối thủ.",
}
EDITION = {"day": "Bản tin ngày", "week": "Báo cáo tuần", "month": "Báo cáo tháng", "year": "Báo cáo năm"}


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def read_index(out_dir: Path) -> dict[str, Any]:
    try:
        index = json.loads((out_dir / "index.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        index = {}
    index.setdefault("reports", [])
    index["schedule"] = {**SCHEDULE, **(index.get("schedule") or {})}
    index["schedule"]["day"] = SCHEDULE["day"]
    return index


def issue_number(index: dict[str, Any], report_id: str, kind: str) -> int:
    for entry in index["reports"]:
        if entry.get("id") == report_id and isinstance(entry.get("number"), int):
            return entry["number"]
    return 1 + max([entry.get("number", 0) for entry in index["reports"] if entry.get("kind") == kind] or [0])


def _used_sources(report: dict[str, Any]) -> dict[int, list[str]]:
    used: dict[int, list[str]] = {}

    def mark(text: str, label: str) -> None:
        for n in refs_in(text):
            used.setdefault(n, []).append(label)

    for index, story in enumerate(report.get("stories") or []):
        for text in (story.get("context") or []) + (story.get("what") or []):
            mark(text, f"Câu chuyện {index + 1}")
    for row in report["scorecard"]["rows"]:
        mark(" ".join(row[1:]), "bảng")
    for event in report["news"]["events"]:
        used.setdefault(event["n"], []).append("tin tức")

    def walk(node: Any, label: str) -> None:
        if isinstance(node, str):
            mark(node, label)
        elif isinstance(node, dict):
            for value in node.values():
                walk(value, label)
        elif isinstance(node, list):
            for value in node:
                walk(value, label)

    for key, label in (("overview", "tổng quan"), ("profiles", "hồ sơ"), ("benchmark", "mốc"), ("summary", "tóm tắt"),
                       ("short_news", "tin ngắn"), ("calendar", "lịch"), ("need_more", "cần tìm thêm"),
                       ("synthesis", "tổng hợp"), ("landscape", "bản đồ"), ("quiz", "ôn nhanh"), ("flashcards", "ôn nhanh")):
        walk(report.get(key), label)
    return used


def _label_quiz(item: dict[str, Any], number: int) -> dict[str, Any]:
    """New questions are labelled with this issue's number; review questions keep the issue they came from."""
    if item.get("review"):
        return item
    topic = str(item.get("kind") or "").split(" · ")[-1].strip() or "Câu hỏi"
    return dict(item, kind=f"Số {number} · {topic}"[:60])


def compose(pack: Pack, written: dict[str, Any], quiz: list[dict[str, Any]], cards: list[dict[str, Any]], *,
            number: int, published: date, written_by_model: bool) -> dict[str, Any]:
    period = pack.period
    landscape = build.landscape(pack)
    if written.get("landscape_headline"):
        landscape["headline"] = written["landscape_headline"]
    landscape["groups"] = written.get("groups") or []
    news = build.news_block(pack, published)
    # A story that cites the event's source analyses it, even when the editor's news_story list missed it.
    cited: dict[int, int] = {}
    for index, story in enumerate(written.get("stories") or []):
        for text in (story.get("what") or []) + (story.get("context") or []):
            for n in refs_in(text):
                cited.setdefault(n, index)
    for event in news["events"]:
        story = (written.get("news_story") or {}).get(event["n"])
        event["story"] = story if story is not None else cited.get(event["n"])
    edition = EDITION[period.kind]
    report = {
        "id": period.id, "kind": period.kind, "number": number,
        "title": written.get("title") or f"Cạnh tranh tài chính tiêu dùng · {period.label}",
        "period_label": period.label, "period_start": period.start.isoformat(), "period_end": period.end.isoformat(),
        "published": published.isoformat(), "headline": written.get("headline") or "",
        "disclaimer": (f"Tài liệu phân tích từ {pack.stats['sources']} nguồn công khai, không phải công bố chính thức của "
                       "Home Credit. Số liệu lấy từ nguồn, chưa được kiểm toán độc lập; ý của người viết gắn nhãn Đánh giá."),
        "edition": edition, "audience": "Ban điều hành và các khối Chiến lược, Kinh doanh, Rủi ro, Tài chính của Home Credit Việt Nam",
        "summary": written.get("summary") or [], "decisions": written.get("decisions") or [],
        "stories": written.get("stories") or [], "scorecard": build.scorecard(pack), "theses": written.get("theses") or [],
        "calendar": written.get("calendar") or [], "source_log": build.source_log(pack), "news": news,
        "quiz": [_label_quiz(item, number) for item in quiz], "flashcards": cards,
        "overview": written.get("overview") or {"headline": "", "kpis": [], "trends": []},
        "landscape": landscape, "profiles": written.get("profiles") or [], "benchmark": build.benchmark(pack),
        "comparison": build.comparison(pack),
        "synthesis": written.get("synthesis") or {"headline": "", "rows": [], "signposts": [], "signpost_note": ""},
        "short_news": written.get("short_news") or [], "need_more": written.get("need_more") or [],
        "method": build.method(pack, written_by_model=written_by_model),
        "generated": {"by_model": written_by_model, "facts": pack.stats["facts"], "new_facts": pack.stats["new_facts"]},
    }
    report["sources"] = build.sources_block(pack, _used_sources(report))
    return report


def index_entry(report: dict[str, Any], files: list[dict[str, str]]) -> dict[str, Any]:
    stories = report["stories"]
    companies = list(dict.fromkeys(story["company"] for story in stories))
    summary = (f"{len(stories)} câu chuyện ({', '.join(companies[:4])}), {len(report['decisions'])} việc cần quyết định, "
               f"bảng so sánh, {len(report['news']['events'])} tin trong kỳ, nhật ký {len(report['sources'])} nguồn.")
    published = date.fromisoformat(report["published"])
    return {"id": report["id"], "kind": report["kind"], "kind_label": build_kind_label(report["kind"]),
            "number": report["number"], "title": f"Số {report['number']} · {report['edition']} · {report['period_label']}",
            "published": published.strftime("%d/%m/%Y"), "summary": summary, "files": files,
            "counts": {"stories": len(stories), "quiz": len(report["quiz"]), "cards": len(report["flashcards"])}}


def build_kind_label(kind: str) -> str:
    from mi.report.periods import KIND_LABELS
    return KIND_LABELS[kind]


def save(out_dir: Path, report: dict[str, Any], audit: Audit, meta: dict[str, Any]) -> dict[str, Any]:
    if not re.fullmatch(r"[\w-]{4,20}", report["id"]):
        raise ValueError("unsafe report id")
    folder = out_dir / report["id"]
    _write_json(folder / "report.json", report)
    _write_json(folder / "audit.json", {"meta": meta, "events": audit.events})
    files = [{"label": "Tải PDF", "href": f"reports/{report['id']}/{pdf.name}"} for pdf in sorted(folder.glob("*.pdf"))]
    index = read_index(out_dir)
    entry = index_entry(report, files)
    index["reports"] = [row for row in index["reports"] if row.get("id") != report["id"]] + [entry]
    index["reports"].sort(key=lambda row: (row.get("published", "")[-4:], row.get("published", "")[3:5],
                                           row.get("published", "")[:2], row.get("number", 0)), reverse=True)
    _write_json(out_dir / "index.json", index)
    return entry
