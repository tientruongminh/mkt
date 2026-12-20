"""Build a small exported run (data/latest.json + source_history.json) for offline report tests.

The figures are a test fixture shaped like real exports; they are not shown on any site.
"""
import hashlib
import json
import sys
from pathlib import Path

def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()

DOCS = {
    "vnb": ("https://vietnambiz.vn/thi-truong-tai-chinh-tieu-dung-9-thang-2026.htm", "Thị trường tài chính tiêu dùng 9 tháng 2026", "2026-12-22"),
    "cafef": ("https://cafef.vn/no-xau-cua-cac-cong-ty-tai-chinh-tang-149.chn", "Nợ xấu của các công ty tài chính tăng 14,9% trong nửa đầu năm 2026", "2026-12-23"),
    "fe_tet": ("https://fecredit.com.vn/tin-tuc/tinh-du-tet-vui", "FE CREDIT triển khai chương trình Tính đủ, Tết vui", "2026-12-24"),
    "hc_ir": ("https://www.homecredit.vn/bao-cao-tai-chinh-h1-2026.pdf", "Home Credit Việt Nam báo cáo tài chính H1/2026", "2026-09-15"),
    "hds_ar": ("https://hdsaison.com.vn/bao-cao-thuong-nien-2025.pdf", "HD SAISON báo cáo thường niên 2025", "2026-04-20"),
    "tt": ("https://tuoitre.vn/de-xuat-nang-han-muc-cho-vay-tieu-dung-400-trieu.htm", "Đề xuất nâng hạn mức cho vay tiêu dùng lên 400 triệu đồng/người", "2026-12-22"),
    "old": ("https://vnexpress.net/tin-cu-thang-11.html", "Tin cũ tháng 11 về thị trường", "2026-11-10"),
}
COMPANIES = [("hc", "Home Credit Vietnam", "benchmark", "core"), ("fe", "FE CREDIT", "competitor", "core"),
             ("hds", "HD SAISON", "competitor", "core"), ("mc", "Mcredit", "competitor", "core"),
             ("vc", "VietCredit", "competitor", "other")]
TOPICS = [
    {"id": "npl", "label": "Nợ xấu", "indicators": [{"id": "npl_ratio", "label": "Tỷ lệ nợ xấu", "unit": "%", "higher_is_better": False}]},
    {"id": "growth", "label": "Tăng trưởng dư nợ", "indicators": [{"id": "loan_growth", "label": "Tăng dư nợ", "unit": "%", "higher_is_better": True}]},
    {"id": "profit", "label": "Lợi nhuận", "indicators": [{"id": "pre_tax_profit", "label": "Lợi nhuận trước thuế", "unit": "VND bn", "higher_is_better": True}]},
]
# company, indicator, period, value, display, doc, quote
FIGURES = [
    ("fe", "npl_ratio", "Q3/2026", 15.0, "15%", "vnb", "tỷ lệ nợ xấu của FE CREDIT ở mức 15% cuối quý 3/2026"),
    ("fe", "npl_ratio", "FY2025", 13.2, "13,2%", "vnb", "năm 2025 nợ xấu FE CREDIT là 13,2%"),
    ("fe", "loan_growth", "H1/2026", 5.3, "5,3%", "vnb", "dư nợ FE CREDIT tăng 5,3% trong nửa đầu năm"),
    ("fe", "pre_tax_profit", "9T/2026", 311.0, "311 tỷ", "vnb", "lợi nhuận trước thuế 9 tháng đạt 311 tỷ đồng, bằng 26% kế hoạch 1.179 tỷ"),
    ("hds", "npl_ratio", "FY2025", 6.9, "6,9%", "hds_ar", "tỷ lệ nợ xấu 6,9%"),
    ("hds", "loan_growth", "H1/2026", 15.3, "15,3%", "vnb", "HD SAISON tăng dư nợ 15,3%"),
    ("hds", "pre_tax_profit", "H1/2026", 804.0, "804 tỷ", "vnb", "HD SAISON lãi trước thuế 804 tỷ đồng nửa đầu năm"),
    ("mc", "npl_ratio", "6T/2026", 7.6, "7,6%", "cafef", "Mcredit nợ xấu 7,6%"),
    ("mc", "loan_growth", "H1/2026", 1.8, "1,8%", "vnb", "Mcredit tăng 1,8%"),
    ("hc", "npl_ratio", "6T/2026", 1.5, "1,5%", "cafef", "Home Credit nợ xấu 1,5%"),
    ("hc", "loan_growth", "H1/2026", 17.0, "17%", "vnb", "Home Credit tăng dư nợ 17%"),
    ("hc", "pre_tax_profit", "H1/2026", 1680.0, "1.680 tỷ", "hc_ir", "lợi nhuận trước thuế gần 1.680 tỷ đồng"),
]
SIGNALS = [
    ("fe", "Kênh bán", "FE chạy chiến dịch Tết qua đại lý xe máy và livestream",
     "Chương trình Tính đủ, Tết vui chạy 01/12/2026 đến 28/02/2027 với hơn 2.700 phiên livestream và hơn 50 hệ thống cửa hàng xe máy liên kết; quà tổng hơn 2,5 tỷ đồng.",
     "hơn 2.700 phiên livestream và hơn 50 hệ thống cửa hàng xe máy liên kết", "fe_tet"),
    ("fe", "Lợi nhuận", "FE CREDIT mới đạt 26% kế hoạch lợi nhuận sau 9 tháng",
     "Lợi nhuận trước thuế 9T/2026 đạt 311 tỷ đồng so với kế hoạch 1.179 tỷ đồng.", "đạt 311 tỷ đồng, bằng 26% kế hoạch 1.179 tỷ", "vnb"),
    (None, "Quy định", "NHNN đề xuất nâng trần cho vay tiêu dùng lên 400 triệu đồng mỗi người",
     "Dự thảo thông tư nâng hạn mức dư nợ cho vay tiêu dùng của công ty tài chính lên 400 triệu đồng/người.", "nâng hạn mức lên 400 triệu đồng/người", "tt"),
    (None, "Chất lượng tài sản", "Nợ xấu 16 công ty tài chính tăng 14,9% trong 6 tháng",
     "Nợ xấu toàn ngành tăng 14,9% trong 6T/2026, nhanh hơn dư nợ tăng 9,6%; tỷ lệ nợ xấu lên 9,0% từ 8,6%.", "nợ xấu tăng 14,9%, dư nợ tăng 9,6%", "cafef"),
]

def main(out):
    out = Path(out)
    records, cells, signals = [], {}, []
    for i, (company, indicator, period, value, display, doc, quote) in enumerate(FIGURES):
        record = {"id": f"r{i}", "company_id": company, "indicator_id": indicator, "period": period, "value": value,
                  "unit": "%" if indicator != "pre_tax_profit" else "VND bn", "display": display, "status": "approved",
                  "eligible": True, "quote": quote, "source": {"sha256": sha(doc), "title": DOCS[doc][1], "publisher": None,
                                                               "url": f"./evidence/{sha(doc)}.pdf"}}
        records.append(record)
        cells.setdefault((company, indicator), []).append({"period": period, "label": period, "value": value,
                                                            "display": display, "record_id": record["id"]})
    for j, (company, topic, headline, summary, quote, doc) in enumerate(SIGNALS):
        signals.append({"id": f"s{j}", "company_id": company, "company_name": {"fe": "FE CREDIT"}.get(company),
                        "topic_id": "other", "topic_label": topic, "headline": headline, "summary": summary,
                        "quote": quote, "historic": False, "period_label": "Năm 2026",
                        "source": {"sha256": sha(doc), "title": DOCS[doc][1], "publisher": None, "url": None}})
    briefs = []
    for key, (url, title, day) in DOCS.items():
        briefs.append({"title": title, "url": url, "publisher": url.split("/")[2].removeprefix("www."),
                       "company_ids": [c for c, name, *_ in COMPANIES if name.split()[0].lower() in title.lower()],
                       "topic_id": "regulation" if "hạn mức" in title else "risk" if "Nợ xấu" in title else "results",
                       "topic_label": "Quy định" if "hạn mức" in title else "Thị trường", "risk": False,
                       "collected_at": day + "T08:00:00+07:00", "published": {"at": day, "precision": "day"},
                       "more_sources": []})
    dashboard = {
        "companies": [{"id": c, "name": n, "role": r, "group": g, "benchmark": c == "hc"} for c, n, r, g in COMPANIES],
        "topics": TOPICS, "records": records,
        "cells": [{"company_id": c, "indicator_id": i, "record_id": h[-1]["record_id"], "history": sorted(h, key=lambda p: p["period"])}
                  for (c, i), h in cells.items()],
        "signals": signals, "news": {"briefs": briefs, "articles": [], "reports": []}, "quality": {"approved": len(records)},
    }
    history = {"sources": [{"url": url, "sha256": sha(key), "first_seen_at": day + "T09:00:00+07:00", "published_at": day,
                            "metadata": {"title": title}} for key, (url, title, day) in DOCS.items()], "checks": []}
    (out / "data").mkdir(parents=True, exist_ok=True)
    (out / "data" / "latest.json").write_text(json.dumps({"dashboard": dashboard}, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "source_history.json").write_text(json.dumps(history, ensure_ascii=False, indent=1), encoding="utf-8")

if __name__ == "__main__":
    main(sys.argv[1])
