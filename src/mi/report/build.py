"""Parts of a report that come straight from the data (no model): scorecard, landscape, comparison,
benchmark, news events, sources, method, and a plain fallback for the written parts.

The writer replaces the fallback text when a model is available; the data parts are always built here,
so a figure on the page is never typed by a model.
"""

from __future__ import annotations

import math
import re
from datetime import date
from typing import Any

from mi.report.pack import HC, Pack

# Indicators that get a dot plot, in order, when a company has them. Better-is-lower is drawn the same way;
# the title says which direction is good.
CHART_INDICATORS = ("npl_ratio", "loan_growth", "pre_tax_profit", "gross_loans", "disbursement_growth")
NA = "không có trong nguồn"
TREND_WORDS = {"up": "▲ mạnh lên", "down": "▼ yếu đi", "flat": "● giữ nguyên", "new": "● mới theo dõi"}


def vn_number(value: float, decimals: int | None = None) -> str:
    """1179 -> '1.179', 15.3 -> '15,3' (Vietnamese separators)."""
    if decimals is None:
        decimals = 0 if abs(value - round(value)) < 1e-9 else (1 if abs(value * 10 - round(value * 10)) < 1e-9 else 2)
    text = f"{value:,.{decimals}f}"
    return text.replace(",", "§").replace(".", ",").replace("§", ".")


def nice_max(values: list[float]) -> float:
    top = max([abs(v) for v in values if v is not None] or [1])
    magnitude = 10 ** math.floor(math.log10(top)) if top > 0 else 1
    for step in (1, 2, 2.5, 5, 10):
        if top <= step * magnitude:
            return step * magnitude
    return 10 * magnitude


def core_companies(pack: Pack, limit: int = 5) -> list[dict[str, Any]]:
    """Competitors first, Home Credit last (the reader's own column reads as the yardstick)."""
    core = [row for row in pack.companies if row.get("core")] or pack.companies[:limit]
    ordered = [row for row in core if row["id"] != HC] + [row for row in core if row["id"] == HC]
    return ordered[:limit]


def _latest(pack: Pack, company_id: str, indicator_id: str) -> dict[str, Any] | None:
    best = None
    for fact in pack.facts:
        if fact["kind"] == "figure" and fact["company_id"] == company_id and fact["indicator_id"] == indicator_id:
            if best is None or _period_key(fact["period"]) > _period_key(best["period"]):
                best = fact
    return best


def _period_key(period: str) -> tuple[int, int]:
    """Sort key for 'FY2025', 'H1/2026', 'Q3/2026', '9T/2026', '2025' ... (later is larger)."""
    years = re.findall(r"(20\d{2})", period or "")
    year = int(years[-1]) if years else 0
    text = (period or "").upper()
    sub = 12
    match = re.search(r"Q([1-4])", text)
    if match:
        sub = int(match[1]) * 3
    match = re.search(r"H([12])|([12])H", text)
    if match:
        sub = int(match[1] or match[2]) * 6
    match = re.search(r"(\d{1,2})T|(\d{1,2})M", text)
    if match:
        sub = int(match[1] or match[2])
    return year, sub


def scorecard(pack: Pack) -> dict[str, Any]:
    companies = core_companies(pack)
    indicator_ids = [key for key in pack.indicators] or list(CHART_INDICATORS)
    rows, charts = [], []
    for indicator_id in indicator_ids:
        cells = [_latest(pack, row["id"], indicator_id) for row in companies]
        if not any(cells):
            continue
        label = pack.indicators.get(indicator_id, {}).get("label", indicator_id)
        rows.append([label] + [f"{fact['display']} ({fact['period']}) [{fact['n']}]" if fact else NA for fact in cells])
        if indicator_id in CHART_INDICATORS and sum(1 for fact in cells if fact) >= 2:
            values = [fact["value"] if fact else 0 for fact in cells]
            lower_better = pack.indicators.get(indicator_id, {}).get("higher_is_better") is False
            charts.append({
                "id": indicator_id,
                "title": label + (" (thấp hơn là tốt hơn)" if lower_better else ""),
                "note": "Kỳ gần nhất có trong nguồn, ghi cạnh từng số. Kỳ khác nhau thì không so như cùng kỳ.",
                "values": values, "labels": [[fact["display"], fact["period"]] if fact else ["–", NA] for fact in cells],
                "max": nice_max(values), "missing": [fact is None for fact in cells],
            })
    names = [row["name"] for row in companies]
    hc_index = next((k for k, row in enumerate(companies) if row["id"] == HC), None)
    filled = sum(1 for row in rows for cell in row[1:] if cell != NA)
    total = sum(len(row) - 1 for row in rows)
    return {"companies": names, "hc": hc_index, "rows": rows, "charts": charts[:3],
            "headline": (f"{len(rows)} chỉ tiêu cho {len(names)} công ty; {filled}/{total} ô có số từ nguồn"
                         if rows else "Chưa có số liệu đã duyệt cho kỳ này")}


def landscape(pack: Pack) -> dict[str, Any]:
    points = []
    for row in core_companies(pack, limit=8):
        growth, npl = _latest(pack, row["id"], "loan_growth"), _latest(pack, row["id"], "npl_ratio")
        if growth and npl:
            point = {"name": row["name"], "x": growth["value"], "y": npl["value"],
                     "period": f"{growth['period']} · {npl['period']}", "refs": [growth["n"], npl["n"]]}
            if growth["period"] != npl["period"]:
                point["other_period"] = True
            if row["id"] == HC:
                point["hc"] = True
            points.append(point)
    return {"headline": "Vị trí từng công ty theo tăng dư nợ và nợ xấu" if points else "Chưa đủ số liệu để vẽ bản đồ",
            "note": "Trục ngang: tăng dư nợ, kỳ gần nhất có trong nguồn. Trục dọc: tỷ lệ nợ xấu. Kỳ ghi cạnh tên.",
            "points": points, "groups": []}


def comparison(pack: Pack) -> dict[str, Any]:
    """Relative rank among the tracked companies, one dot per third, each dot with its real figure."""
    companies = core_companies(pack)
    dims = []
    for indicator_id in ("gross_loans", "loan_growth", "pre_tax_profit", "npl_ratio", "disbursement"):
        if indicator_id not in pack.indicators:
            continue
        cells = [_latest(pack, row["id"], indicator_id) for row in companies]
        if sum(1 for cell in cells if cell) >= 2:
            dims.append((indicator_id, cells))
    rows = []
    for k, row in enumerate(companies):
        entries = [row["name"]]
        for indicator_id, cells in dims:
            fact = cells[k]
            if fact is None:
                entries.append([0, NA])
                continue
            values = sorted({cell["value"] for cell in cells if cell})
            lower_better = pack.indicators.get(indicator_id, {}).get("higher_is_better") is False
            rank = values.index(fact["value"]) / max(1, len(values) - 1)
            score = 1 + round((1 - rank if lower_better else rank) * 2)
            entries.append([score, f"{fact['display']} ({fact['period']})"])
        rows.append(entries)
    return {"headline": "Xếp hạng tương đối giữa các công ty theo dõi, mỗi chấm kèm số thật",
            "dims": [pack.indicators[key]["label"] for key, _ in dims], "rows": rows if dims else [],
            "note": "●●● tốt nhất nhóm, ●○○ kém nhất; 0 chấm = không có trong nguồn. Kỳ có thể khác nhau giữa các công ty."}


def benchmark(pack: Pack) -> dict[str, Any]:
    metrics = []
    for indicator_id, info in pack.indicators.items():
        fact = _latest(pack, HC, indicator_id)
        if fact:
            metrics.append([info["label"] + " " + fact["period"], f"{fact['display']} [{fact['n']}]"])
    return {"company": pack.company_name(HC) + " (mốc so sánh)", "metrics": metrics}


def news_block(pack: Pack, published: date) -> dict[str, Any]:
    core = {row["id"]: row["name"] for row in core_companies(pack, limit=8)}
    groups = [[company_id, name] for company_id, name in core.items()]
    events, older, undated, repeats = [], 0, 0, 0
    for item in pack.news:
        if not item["new"]:
            if item["day"] is None:
                undated += 1
            else:
                older += 1
            continue
        repeats += item["more"]
        company = next((key for key in item["company_ids"] if key in core), None)
        group = company or ("reg" if item["topic_id"] == "regulation" else "ind" if not item["company_ids"] else "oth")
        days = (published - item["day"]).days if item["day"] else None
        events.append({"group": group, "tag": core.get(company) or {"reg": "Quy định", "ind": "Toàn ngành"}.get(group, "Khác"),
                       "topic": item["topic"], "date": item["day"].strftime("%d/%m") if item["day"] else "",
                       "ago": ("hôm nay" if days == 0 else f"{days} ngày trước") if days is not None and days >= 0 else "",
                       "title": item["title"], "publishers": item["publisher"], "n": item["n"], "story": None,
                       "count": 1 + item["more"],    # articles on this event; "n" is the source number
                       # News page filters: every company named (core or not) and the topic
                       "cos": list(dict.fromkeys(item["company_ids"])), "topic_id": item["topic"]})    # keyed by label: two ids can share one label
    used = {event["group"] for event in events}
    named = {key for event in events for key in event["cos"]}
    companies = [[key, name] for key, name in core.items() if key in named]
    topics = sorted({(str(event["topic_id"]), event["topic"]) for event in events},
                    key=lambda row: (-sum(event["topic_id"] == row[0] for event in events), row[1]))
    groups = [g for g in groups if g[0] in used] + [g for g in (["reg", "Quy định"], ["ind", "Toàn ngành"], ["oth", "Khác"]) if g[0] in used]
    filtered = [text for count, text in ((older, f"{older} tin đăng trước kỳ này"), (undated, f"{undated} tin không rõ ngày đăng"),
                                         (repeats, f"{repeats} bài đăng lại cùng sự kiện")) if count]
    days = (pack.period.end - pack.period.start).days + 1
    return {"headline": f"{len(events)} tin trong {days} ngày của kỳ này" if events else "Không có tin mới trong kỳ này",
            "filtered": filtered, "groups": groups, "companies": companies, "topics": [list(row) for row in topics],
            "events": events}


def source_log(pack: Pack) -> str:
    s = pack.stats
    return (f"{s['sources']} nguồn · {s['figures']} số liệu đã kiểm chứng · {s['insights']} thẻ nhận định · "
            f"{s['new_facts']} dữ kiện và {s['new_news']} tin mới trong kỳ")


def method(pack: Pack, *, written_by_model: bool) -> dict[str, Any]:
    names = ", ".join(row["name"] for row in core_companies(pack) if row["id"] != HC)
    return {
        "scope": f"{names}, so với {pack.company_name(HC)} làm mốc. Kỳ báo cáo: {pack.period.label}; "
                 "số liệu các kỳ trước dùng để thấy xu hướng.",
        "process": [
            f"Pipeline thu {pack.stats['sources']} nguồn công khai, trích số liệu bằng AI kèm câu trích, rồi kiểm từng số bằng luật.",
            "Đọc lịch sử: chuỗi số theo kỳ của từng công ty, các luận điểm và việc cần làm của báo cáo trước.",
            ("Viết theo ba vai: nhà phân tích cho từng công ty, biên tập viên ghép thành báo cáo, người phản biện "
             "soát từng câu với nguồn. Câu không khớp nguồn bị bỏ hoặc gắn nhãn Đánh giá." if written_by_model else
             "Bản này dựng tự động từ dữ liệu, chưa qua bước viết bằng AI: chỉ có số và tin, chưa có nhận định."),
            "Mọi số trong bài phải có trong nguồn được dẫn hoặc trong phép tính ghi ngay bên cạnh.",
        ],
        "frameworks": ("Khung phân tích: tổng quan ngành (sector overview), phân tích cạnh tranh (competitive analysis), "
                       "câu hỏi tình báo then chốt (KIT) của Home Credit, và chuỗi Sự việc → Ý nghĩa → Việc cần làm."),
        "limits": [
            "Chỉ dùng nguồn công khai; số chưa được kiểm toán độc lập.",
            "Số của công ty tài chính khác số hợp nhất của ngân hàng mẹ; kỳ khác nhau được ghi rõ.",
            "Ý không có trong nguồn là đánh giá của người viết, gắn nhãn Đánh giá.",
        ],
    }


def sources_block(pack: Pack, used: dict[int, list[str]]) -> list[dict[str, Any]]:
    rows = []
    for source in pack.sources:
        if source["n"] not in used:
            continue
        rows.append(dict(source, url=source["url"] or "", use=", ".join(dict.fromkeys(used[source["n"]]))[:120]))
    return rows


# -- fallback for the written parts (no model) ---------------------------------------------------

def fallback_written(pack: Pack) -> dict[str, Any]:
    """Plain stories from the newest insight cards and figures, so the site still renders without a model."""
    stories = []
    for row in core_companies(pack, limit=8):
        if row["id"] == HC:
            continue
        facts = [fact for fact in pack.facts_for(row["id"]) if fact["new"]] or pack.facts_for(row["id"])[:4]
        insights = [fact for fact in facts if fact["kind"] == "insight"]
        figures = [fact for fact in facts if fact["kind"] == "figure"]
        if not insights and not figures:
            continue
        lead = (insights or figures)[0]
        title = (lead["text"].split(". ")[0] if lead["kind"] == "insight" else f"{lead['label']} {lead['period']}: {lead['display']}")
        stat = figures[0] if figures else None
        what = [f"{(fact['text'] or (fact['label'] + ' ' + fact['period'] + ': ' + fact['display']))} [{fact['n']}]"
                for fact in (insights + figures)[:4]]
        stories.append({
            "company": row["name"], "confidence": 2, "status": "Mới" if lead["new"] else "Theo dõi", "title": title[:180],
            "stat": stat["display"] if stat else "", "stat_label": (stat["label"] + " " + stat["period"]) if stat else "",
            "what": what, "calc": "", "sowhat": [], "todo": [],
            "sources": " ".join(f"[{n}]" for n in dict.fromkeys(fact["n"] for fact in insights + figures)),
            "confidence_note": "Dựng tự động từ dữ liệu, chưa có nhận định", "bottom_line": "", "change": [],
        })
    summary = [{"claim": story["title"], "rest": "", "owner": "Chiến lược"} for story in stories[:3]]
    theses = [{"company": story["company"], "trend": TREND_WORDS["new"], "text": story["title"]} for story in stories]
    return {"headline": (stories[0]["title"] if stories else "Chưa có dữ kiện mới trong kỳ này"),
            "summary": summary, "decisions": [], "stories": stories, "theses": theses, "calendar": [],
            "overview": {"headline": "Tổng quan dựng từ số liệu đã duyệt", "kpis": [], "trends": []},
            "profiles": [], "synthesis": {"headline": "", "rows": [], "signposts": [], "signpost_note": ""},
            "short_news": [{"text": item["title"], "src": f"[{item['n']}]"} for item in pack.news if item["new"]][:6],
            "need_more": []}
