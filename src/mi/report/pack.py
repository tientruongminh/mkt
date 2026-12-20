"""Evidence pack: everything the writer may say, numbered, built from a run's export and its history.

Inputs (all read-only):
  * the run's UI export (runs/<id>/data/latest.json): approved figures with their history per period,
    AI insight cards with their quotes, collected news and reports;
  * runs/<id>/source_history.json when present: first-seen and publication dates per source;
  * earlier reports (reports/<id>/report.json): theses, decisions and to-dos to follow up.

Sources are numbered once ([1], [2], ...) and every fact carries the number of its source,
so the writer can only cite what exists. Facts new in the report period are flagged.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from mi.report.periods import Period

VN = timezone(timedelta(hours=7))
HC = "hc"


def _day(value: Any) -> date | None:
    if not value or not isinstance(value, str):
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return None
    if stamp.tzinfo is not None:
        stamp = stamp.astimezone(VN)
    return stamp.date()


def _clean(text: Any, limit: int = 400) -> str:
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


_SITE_TAIL = re.compile(r"\s+[-–|·]\s+([^-–|·]{2,40})$")
_SITE_WORDS = re.compile(r"\.(vn|com|net|org)\b|^báo |tạp chí|news\b|online\b|express\b|times\b|\btv\b", re.I)
_SECTIONS = {"tài chính", "kinh doanh", "ngân hàng", "thị trường", "kinh tế", "doanh nghiệp", "chứng khoán",
             "thời sự", "tiêu dùng", "tài chính - ngân hàng", "tin tức", "xã hội", "pháp luật", "đầu tư"}
_TAG_HEAD = re.compile(r"^\s*(?:\[[^\]]{1,30}\]|\((?:video|clip|infographic|ảnh|tin nhanh)\)|(?:video|clip|infographic|emagazine)\s*[:|-])\s*", re.I)
_KEEP_CAPS = ("NHNN", "SBV", "TP.HCM", "IPO", "CEO", "ĐHĐCĐ", "HĐQT", "TMCP")


def press_title(title: Any, publisher: str = "", names: tuple[str, ...] = ()) -> str:
    """A press headline as readers should see it: no site-name or section tail, no [tag] head, no shouting capitals."""
    text = _TAG_HEAD.sub("", _clean(title, 400))
    for _ in range(3):                       # "Headline - Section - CafeF" loses both tails
        tail = _SITE_TAIL.search(text)
        if not tail:
            break
        name = tail.group(1).strip().lower()
        site = bool(publisher) and (name in publisher.lower() or publisher.lower() in name)
        if site or _SITE_WORDS.search(name) or name in _SECTIONS:
            text = text[:tail.start()].rstrip()
        else:
            break
    letters = [c for c in text if c.isalpha()]
    if len(letters) > 12 and sum(c.isupper() for c in letters) / len(letters) > 0.7:
        text = text[:1].upper() + text[1:].lower()
        for word in (*names, *_KEEP_CAPS):
            text = re.sub(r"(?<!\w)" + re.escape(word) + r"(?!\w)", word, text, flags=re.I)
    return _clean(text.rstrip(" .;,-–|"), 220)


def _host(url: str) -> str:
    return (urlsplit(url or "").hostname or "").removeprefix("www.")


@dataclass
class Pack:
    period: Period
    companies: list[dict[str, Any]]                       # core first: {id, name, role, benchmark}
    sources: list[dict[str, Any]]                         # {n, title, url, publisher, date, read, use}
    facts: list[dict[str, Any]]                           # {id, kind, company_id, company, label, period, display, value, unit, text, quote, n, new, date}
    series: dict[str, dict[str, list[dict[str, Any]]]]    # company_id -> indicator label -> [{period, display, value}]
    news: list[dict[str, Any]]                            # collected articles {title, publisher, date, company_ids, topic, n, url}
    prior: list[dict[str, Any]] = field(default_factory=list)   # earlier reports, newest first (compact)
    stats: dict[str, Any] = field(default_factory=dict)
    indicators: dict[str, dict[str, Any]] = field(default_factory=dict)

    # -- lookups ------------------------------------------------------------------------------
    def company_name(self, company_id: str | None) -> str:
        for row in self.companies:
            if row["id"] == company_id:
                return row["name"]
        return company_id or "Toàn ngành"

    def facts_for(self, company_id: str | None) -> list[dict[str, Any]]:
        if company_id is None:
            return [fact for fact in self.facts if fact["company_id"] not in {row["id"] for row in self.companies}]
        return [fact for fact in self.facts if fact["company_id"] == company_id]

    def source_numbers(self) -> set[int]:
        return {source["n"] for source in self.sources}

    def source_text(self, numbers: set[int]) -> str:
        """All wording behind the given sources (facts, quotes, titles): what a number may come from."""
        parts = []
        for fact in self.facts:
            if fact["n"] in numbers:
                parts += [fact["display"] or "", fact["text"] or "", fact["quote"] or "", fact["period"] or ""]
        for source in self.sources:
            if source["n"] in numbers:
                parts += [source["title"] or "", source["date"] or ""]
        for item in self.news:
            if item.get("n") in numbers:
                parts.append(item["title"])
        for company_id, by_label in self.series.items():
            for label, points in by_label.items():
                for point in points:
                    if point.get("n") in numbers:
                        parts.append(f"{self.company_name(company_id)} {label} {point['period']}: {point['display']}")
        return " \n".join(parts)

    # -- prompt text --------------------------------------------------------------------------
    def fact_lines(self, facts: list[dict[str, Any]], limit: int = 24000) -> str:
        lines, size = [], 0
        for fact in sorted(facts, key=lambda row: (not row["new"], row["kind"] != "figure")):
            line = (f"{fact['id']} [{fact['n']}]{' MỚI' if fact['new'] else ''} {fact['company']} · {fact['label']}"
                    f"{' · ' + fact['period'] if fact['period'] else ''}"
                    f"{' = ' + fact['display'] if fact['display'] else ''}"
                    f"{' · ' + fact['text'] if fact['text'] else ''}"
                    f"{' · trích: «' + fact['quote'] + '»' if fact['quote'] else ''}")
            if size + len(line) > limit:
                lines.append(f"… còn {len(facts) - len(lines)} dữ kiện không đưa vào vì giới hạn độ dài")
                break
            lines.append(line)
            size += len(line) + 1
        return "\n".join(lines)

    def series_lines(self, company_id: str) -> str:
        rows = []
        for label, points in (self.series.get(company_id) or {}).items():
            if len(points) >= 1:
                rows.append(label + ": " + " → ".join(
                    f"{p['period']} {p['display']}" + (f" [{p['n']}]" if p.get("n") else "") for p in points[-8:]))
        return "\n".join(rows)

    def source_lines(self, numbers: set[int] | None = None) -> str:
        return "\n".join(f"[{s['n']}] {s['title']} · {s['publisher'] or _host(s['url'])}{' · ' + s['date'] if s['date'] else ''}"
                         for s in self.sources if numbers is None or s["n"] in numbers)

    def news_lines(self, company_id: str | None = None, limit: int = 40) -> str:
        rows = [item for item in self.news
                if company_id is None or company_id in item["company_ids"]][:limit]
        return "\n".join(f"[{item['n']}]{' MỚI' if item['new'] else ''} {item['date'] or '?'} · {item['publisher']} · {item['title']}"
                         for item in rows)

    def prior_lines(self) -> str:
        """Earlier reports in short form. Their [n] point at their own source lists, so they are removed:
        the model must cite this period's sources only."""
        out = []
        for report in self.prior[:3]:
            out.append(f"Báo cáo {report['id']} ({report.get('period_label')}): {report.get('headline') or ''}")
            for thesis in report.get("theses") or []:
                out.append(f"  luận điểm {thesis.get('company')}: {thesis.get('trend')} {thesis.get('text')}")
            for decision in report.get("decisions") or []:
                out.append(f"  quyết định cần ra ({decision.get('owner')}, {decision.get('due')}): {decision.get('question')} → {decision.get('advice')}")
            for story in report.get("stories") or []:
                out.append(f"  câu chuyện {story.get('company')}: {story.get('title')}")
                for todo in story.get("todo") or []:
                    out.append(f"    việc: {todo.get('owner')} · {todo.get('task')} · hạn {todo.get('due')}")
        return re.sub(r"\s*\[\d+\]", "", "\n".join(out))


# -- building the pack ----------------------------------------------------------------------------

def _origins(dashboard: dict[str, Any], history: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    """sha256 -> {url, title, publisher, date, first_seen} for every source document we can trace."""
    found: dict[str, dict[str, Any]] = {}
    for row in [*((history or {}).get("sources") or []), *((history or {}).get("checks") or [])]:
        digest = row.get("sha256") or row.get("content_sha256")
        url = row.get("final_url") or row.get("url")
        if not digest or not url:
            continue
        meta = row.get("metadata") or {}
        entry = found.setdefault(digest, {"url": url, "title": meta.get("title"), "publisher": _host(url),
                                          "date": None, "first_seen": None})
        published = _day(row.get("published_at"))
        seen = _day(row.get("first_seen_at"))
        entry["date"] = entry["date"] or published
        if seen and (entry["first_seen"] is None or seen < entry["first_seen"]):
            entry["first_seen"] = seen
    for article in (dashboard.get("news") or {}).get("articles") or []:
        source = article.get("source") or {}
        digest = source.get("sha256")
        if not digest:
            continue
        entry = found.setdefault(digest, {"url": source.get("origin_url"), "title": source.get("title"),
                                          "publisher": source.get("publisher"), "date": None, "first_seen": None})
        entry["url"] = entry["url"] or source.get("origin_url")
        entry["title"] = entry["title"] or source.get("title")
        entry["publisher"] = source.get("publisher") or entry["publisher"]
        entry["date"] = entry["date"] or _day((source.get("published") or {}).get("at"))
        entry["first_seen"] = entry["first_seen"] or _day(source.get("collected_at"))
    return found


def _indicator_labels(dashboard: dict[str, Any]) -> dict[str, dict[str, Any]]:
    labels = {}
    for topic in dashboard.get("topics") or []:
        for item in topic.get("indicators") or []:
            labels[item["id"]] = {"label": item.get("label") or item.get("label_vi") or item["id"],
                                  "topic": topic.get("label"), "unit": item.get("unit"),
                                  "higher_is_better": item.get("higher_is_better")}
    return labels


def build_pack(batch: dict[str, Any], period: Period, *, history: dict[str, Any] | None = None,
               prior: list[dict[str, Any]] | None = None, max_facts: int = 400) -> Pack:
    dashboard = batch.get("dashboard") or {}
    companies = [{"id": row["id"], "name": row["name"], "role": row.get("role"), "benchmark": row.get("benchmark", False),
                  "core": row.get("group") == "core"}
                 for row in dashboard.get("companies") or []]
    names = {row["id"]: row["name"] for row in companies}
    indicators = _indicator_labels(dashboard)
    origins = _origins(dashboard, history)
    sources: list[dict[str, Any]] = []
    by_key: dict[str, int] = {}
    by_url: dict[str, int] = {}

    def number_for(key: str, url: str | None, title: str | None, publisher: str | None, day: date | None,
                   read: bool = True) -> int:
        key = key or url or title or ""
        if key not in by_key and url and url in by_url:     # a collected link to a document already read
            by_key[key] = by_url[url]
        if key in by_key:
            if read:
                sources[by_key[key] - 1]["read"] = "Có"
            return by_key[key]
        n = len(sources) + 1
        by_key[key] = n
        if url:
            by_url.setdefault(url, n)
        sources.append({"n": n, "title": _clean(title, 200) or (_host(url or "") or "Tài liệu nguồn"),
                        "url": url if (url or "").startswith("https://") else None,
                        "publisher": publisher or _host(url or ""), "date": day.strftime("%d/%m/%Y") if day else "",
                        "read": "Có" if read else "Chỉ tiêu đề", "use": ""})
        return n

    def source_of(item_source: dict[str, Any]) -> tuple[int, date | None, date | None]:
        digest = item_source.get("sha256")
        origin = origins.get(digest or "") or {}
        url = origin.get("url") or None
        n = number_for(digest or url or item_source.get("title") or "", url,
                       origin.get("title") or item_source.get("title"),
                       item_source.get("publisher") or origin.get("publisher"), origin.get("date"))
        return n, origin.get("date"), origin.get("first_seen")

    def is_new(published: date | None, seen: date | None) -> bool:
        return period.contains(published) or (published is None and period.contains(seen))

    facts: list[dict[str, Any]] = []
    records = {row["id"]: row for row in dashboard.get("records") or []}
    lookback = period.lookback_start()
    for record in records.values():
        if not record.get("eligible", record.get("status") == "approved") or record.get("value") is None:
            continue
        n, published, seen = source_of(record.get("source") or {})
        info = indicators.get(record.get("indicator_id") or "", {})
        facts.append({
            "kind": "figure", "company_id": record.get("company_id"),
            "company": names.get(record.get("company_id"), record.get("company_id") or "?"),
            "indicator_id": record.get("indicator_id"), "label": info.get("label") or record.get("indicator_id") or "",
            "period": record.get("period") or "", "display": record.get("display") or "", "value": record.get("value"),
            "unit": record.get("unit"), "text": "chờ duyệt" if record.get("status") != "approved" else "",
            "quote": _clean(record.get("quote"), 300), "n": n, "new": is_new(published, seen),
            "date": published or seen,
        })
    for signal in dashboard.get("signals") or []:
        if signal.get("historic"):
            continue
        n, published, seen = source_of(signal.get("source") or {})
        if published and published < lookback:
            continue
        facts.append({
            "kind": "insight", "company_id": signal.get("company_id"),
            "company": signal.get("company_name") or names.get(signal.get("company_id"), "Toàn ngành"),
            "indicator_id": None, "label": signal.get("topic_label") or "", "period": signal.get("period_label") or "",
            "display": "", "value": None, "unit": None,
            "text": _clean((signal.get("headline") or "") + ". " + (signal.get("summary") or ""), 500),
            "quote": _clean(signal.get("quote"), 300), "n": n, "new": is_new(published, seen), "date": published or seen,
        })

    news = []
    brand_names = tuple(dict.fromkeys(
        word for name in names.values() for word in (name, *str(name).split()) if word and len(word) > 1
        and (word == name or word.isupper() or word[1:] != word[1:].lower())))
    for item in (dashboard.get("news") or {}).get("briefs") or []:
        published = _day((item.get("published") or {}).get("at")) or None
        seen = _day(item.get("collected_at"))
        day = published or seen
        if day and day < lookback:
            continue
        n = number_for(item.get("url") or item.get("title"), item.get("url"), item.get("title"), item.get("publisher"), published,
                       read=False)      # collected links: only the headline was kept
        publisher = item.get("publisher") or _host(item.get("url") or "")
        news.append({"title": press_title(item.get("title"), publisher, brand_names) or publisher, "publisher": publisher,
                     "date": day.strftime("%d/%m/%Y") if day else "", "day": day, "company_ids": item.get("company_ids") or [],
                     "topic": item.get("topic_label") or "Thị trường", "topic_id": item.get("topic_id"),
                     "risk": item.get("risk", False), "n": n, "url": item.get("url"), "new": is_new(published, seen),
                     "more": len(item.get("more_sources") or [])})
    news.sort(key=lambda row: (row["new"], row["day"] or date.min), reverse=True)

    # Newest first and figures before insights, so the cap drops the oldest background first.
    facts.sort(key=lambda row: (row["new"], row["date"] or date.min, row["kind"] == "figure"), reverse=True)
    facts = facts[:max_facts]
    for index, fact in enumerate(facts, 1):
        fact["id"] = f"F{index}"

    series: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for cell in dashboard.get("cells") or []:
        points = [point for point in cell.get("history") or [] if point.get("value") is not None]
        if not points:
            continue
        label = (indicators.get(cell["indicator_id"]) or {}).get("label") or cell["indicator_id"]
        series.setdefault(cell["company_id"], {})[label] = [
            {"period": point.get("label") or point.get("period"), "display": point.get("display"), "value": point.get("value"),
             "indicator_id": cell["indicator_id"], "record_id": point.get("record_id"),
             # source number, so the writer can cite history as context ("earlier value [n]")
             "n": source_of(records[point["record_id"]].get("source") or {})[0]
             if point.get("record_id") in records else None} for point in points]

    stats = {
        "sources": len(sources), "facts": len(facts), "figures": sum(f["kind"] == "figure" for f in facts),
        "insights": sum(f["kind"] == "insight" for f in facts), "news": len(news),
        "new_facts": sum(f["new"] for f in facts), "new_news": sum(n["new"] for n in news),
        "quality": dashboard.get("quality") or {},
    }
    return Pack(period=period, companies=companies, sources=sources, facts=facts, series=series, news=news,
                prior=list(prior or []), stats=stats, indicators=indicators)


def load_prior(reports_dir: Path | list[Path], before: str) -> list[dict[str, Any]]:
    """Earlier reports (newest first), for continuity: theses, decisions and to-dos to follow up.

    Takes one reports folder or several (the run's own reports, then e.g. the baseline shipped with the
    site); a report id found in an earlier folder wins over the same id in a later one."""
    rows, seen = [], set()
    for folder in ([reports_dir] if isinstance(reports_dir, Path) else list(reports_dir)):
        try:
            listed = json.loads((folder / "index.json").read_text(encoding="utf-8")).get("reports") or []
        except (OSError, ValueError):
            listed = []
        for entry in listed:
            report_id = entry.get("id")
            if not report_id or report_id == before or report_id in seen or not re.fullmatch(r"[\w-]{4,20}", report_id):
                continue
            try:
                report = json.loads((folder / report_id / "report.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            seen.add(report_id)
            rows.append({key: report.get(key) for key in ("id", "kind", "period_label", "published", "headline",
                                                           "theses", "decisions", "stories", "quiz")})
    rows.sort(key=lambda row: _published_key(row.get("published")), reverse=True)
    return rows


def _published_key(value: Any) -> str:
    """'21/12/2026' or '2026-12-21' -> '2026-12-21', so both formats sort by date."""
    text = str(value or "")
    match = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", text)
    return f"{match[3]}-{int(match[2]):02d}-{int(match[1]):02d}" if match else text


def load_run(run_dir: Path) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """(latest.json, source_history.json or None) of one exported run folder."""
    batch = json.loads((run_dir / "data" / "latest.json").read_text(encoding="utf-8"))
    history_file = run_dir / "source_history.json"
    history = json.loads(history_file.read_text(encoding="utf-8")) if history_file.is_file() else None
    return batch, history


def file_name_of(url: str | None) -> str:
    return unquote(urlsplit(url or "").path.rsplit("/", 1)[-1])
