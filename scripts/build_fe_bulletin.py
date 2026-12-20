"""Put the FE CREDIT insights into the original bulletin, layout and tabs unchanged, as one HTML file. No AI call.

  .venv/bin/python scripts/build_fe_bulletin.py

The insights were written by hand from the 37 links in nguon.md; every quote is checked against the page it comes from.
"""
import base64
from datetime import date
from hashlib import sha256
import json
import mimetypes
from pathlib import Path
import re
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "var/library/runs/fe-insight-2026-12-16"
SITE = ROOT / "var/site"                                              # the original front end, read only
ROWS = json.loads((BASE / "pages.json").read_text(encoding="utf-8"))
NOW = "2026-12-16T16:00:00+07:00"
HIRE, PROMO, NOTICE, READING = "Tuyển dụng", "Khuyến mại", "Thông báo", "Suy luận"

# label, headline, summary, points: (source number, kind, headline, summary, quote or None), reading
STORIES = [
 ("Thu hồi nợ", "FE CREDIT tuyển người ở nhiều khâu đòi nợ, từ phân tích khách hàng đến ra tòa",
  "Năm vị trí đang mở nối thành một chuỗi: hai người phân tích để chọn khách cần xử lý, một người nghe lại cuộc gọi đòi nợ, một người lo phân loại nợ và báo cáo CIC, một người đại diện công ty tại tòa.",
  [(2, HIRE, "Chuyên viên tố tụng đại diện công ty tại tòa và giám sát công ty luật", "Vị trí mở từ 22/10, làm việc với tòa dân sự, trọng tài và thi hành án.",
    "Đại diện cho công ty trong quá trình tố tụng tại tòa án dân sự, trung tâm trọng tài và thi hành án."),
   (9, HIRE, "Cuộc gọi đòi nợ được nghe lại, lỗi bị tính vào thưởng", "Người kiểm soát chất lượng kiểm tra cuộc gọi ghi âm và lập báo cáo lỗi trừ thưởng của nhân viên thu hồi nợ.",
    "Thực hiện việc kiểm tra cuộc gọi được thu âm của nhân viên thu hồi nợ, trưởng nhóm theo số lượng được giao"),
   (23, HIRE, "Hai vị trí phân tích dữ liệu thu hồi nợ, đều cần SQL và Python", "Nhiệm vụ gồm đánh giá chất lượng khách hàng và xác định khách hàng mục tiêu để xử lý.",
    "Thành thạo Excel và các công cụ phân tích dữ liệu (SQL, Python)."),
   (27, HIRE, "Một vị trí lo phân loại nợ, trích lập dự phòng và báo cáo CIC", "Công việc gồm cả báo cáo cho Ngân hàng Nhà nước.", "Thực hiện báo cáo cho CIC, PCB"),
   (22, NOTICE, "Ngày 4/12, FE CREDIT nhắc khách trả chậm có thể bị khởi kiện", "Bài đăng nêu lãi phí phát sinh, ảnh hưởng CIC và khuyên trả trước hạn ít nhất hai ngày làm việc.", None)],
  "Thông điệp gửi khách và hướng tuyển dụng trùng nhau ở bước khởi kiện. Nguồn không cho biết số vụ kiện hay nợ quá hạn có tăng không.", [26]),
 ("Sản phẩm và ưu đãi", "1,2 tỷ đồng hoàn tiền chỉ dành cho khách cũ vay từ 40 triệu đồng",
  "“9 Tuần vàng” không nhằm tìm khách mới. Người đã trả hết nợ phải vay mới từ 40 triệu đồng; người còn nợ phải vay từ 70 triệu đồng, và đều phải tự đăng ký trên ứng dụng.",
  [(35, PROMO, "Khách còn nợ phải vay mới từ 70 triệu đồng mới được thưởng", "Có 3.564 suất, tối đa 396 khách mỗi tuần, mỗi suất 200.000 hoặc 500.000 đồng.",
    "Trong suốt 9 tuần triển khai, mỗi tuần có tối đa 396 khách hàng được nhận ưu đãi với hai mức hoàn tiền là 200.000 đồng và 500.000 đồng."),
   (35, READING, "Nếu hết suất, giải ngân ít nhất khoảng 143 tỷ đồng", "Tính từ thể lệ: 3.564 suất × 40 triệu đồng. Tiền thưởng cao nhất bằng 1,25% khoản vay 40 triệu đồng. FE CREDIT không công bố hai con số này.", None),
   (10, HIRE, "Tuyển người chạy chiến dịch bán chéo và vay thêm", "Vị trí phụ trách chiến dịch cross-sell/top-up, yêu cầu ít nhất hai năm kinh nghiệm.", None),
   (15, HIRE, "Chính sách rủi ro tín dụng có vị trí riêng cho khách cũ", "Người này soạn quy trình thẩm định và đề xuất giảm rủi ro cho các sản phẩm dành cho khách cũ và khách hiện hữu.",
    "Xác định các vấn đề liên quan đến rủi ro tín dụng của các sản phẩm cho khách hàng cũ/ khách hàng hiện hữu")],
  "Ưu đãi, marketing và chính sách rủi ro cùng hướng vào khách cũ.", []),
 ("Ngân hàng số", "FE CREDIT tìm người dẫn dắt mảng tài khoản và thanh toán trên Ubank",
  "Vị trí quản lý sản phẩm số Ubank yêu cầu trên 10 năm kinh nghiệm và chịu trách nhiệm lãi lỗ của mảng tài khoản thanh toán. Đây là yêu cầu kinh nghiệm cao nhất trong các tin đọc được.",
  [(11, HIRE, "Danh mục gồm mở tài khoản tức thì, QR, chuyển tiền và tài chính nhúng", "Vị trí còn lo tiết kiệm theo mục tiêu, thanh toán hóa đơn và quan hệ đối tác.",
    "Develop and manage the P&L for CASA and Payments products, optimizing for customer growth, revenue generation, and cost efficiency."),
   (35, PROMO, "Tiền thưởng “9 Tuần vàng” chỉ trả vào tài khoản Ubank", "Ubank by VPBank đã được tích hợp ngay trong ứng dụng FE ONLINE 2.0.",
    "Toàn bộ tiền thưởng sẽ được chuyển trực tiếp vào tài khoản Übank by VPBank hợp lệ của khách hàng sau khi chương trình kết thúc."),
   (20, HIRE, "Marketing đo từ lúc cài ứng dụng đến lần giải ngân đầu tiên", "Vị trí thu hút khách mới cho FE ONLINE quản lý quảng cáo trên Meta, Google, TikTok và Apple.",
    "convert customers to loan disbursement on the FE ONLINE application")],
  "Ứng dụng vay đang được dùng để kéo khách sang tài khoản thanh toán. Mô tả công việc dùng chữ “ngân hàng”, nên chưa rõ vị trí này phục vụ FE CREDIT hay cả VPBank.", []),
 ("Mạng lưới bán hàng", "FE CREDIT tìm trưởng nhóm bán hàng ở 10 tỉnh, 9 tỉnh thuộc miền Tây",
  "Kênh bán trực tiếp tuyển ở bảy tỉnh, kênh điểm giới thiệu dịch vụ tuyển ở ba tỉnh. Cả hai tin mở từ 11/11 và được gia hạn đến 10/1/2027.",
  [(5, HIRE, "Bảy tỉnh tuyển trưởng nhóm bán hàng trực tiếp", "Danh sách việc làm chỉ ghi ba tỉnh; phần mô tả ghi đủ bảy. Tên tỉnh giữ theo tin tuyển dụng.",
    "Cà Mau, Bạc Liêu, Kiên Giang, Tiền Giang, An Giang, Sóc Trăng, Bến Tre"),
   (4, HIRE, "Ba tỉnh tuyển trưởng nhóm tại điểm giới thiệu dịch vụ", "Yêu cầu 3–4 năm kinh nghiệm, trong đó ít nhất một năm quản lý.", "Khu vực: Đồng Nai, Vĩnh Long, Trà Vinh"),
   (31, HIRE, "Trụ sở tuyển người thiết kế thưởng và thi đua cho đội bán hàng", "Vị trí này cũng theo dõi hiệu quả của khung thưởng.",
    "Đề xuất, xác định mục tiêu, tiến trình thời gian và triển khai các chương trình tạo động lực bán hàng"),
   (1, HIRE, "Ba vị trí khác lo ngân sách, chuyển đổi và đào tạo bán hàng", "Gồm đối tác tài chính cho bán hàng, quản lý dự án chuyển đổi và đánh giá hiệu quả đào tạo.", None)],
  "Bán hàng là nhóm có nhiều tin nhất, 7 trong 27 tin. Nguồn không ghi số lượng tuyển, nên chưa thể gọi là tuyển hàng loạt.", [14, 36]),
 ("Quản trị rủi ro", "Năm vị trí kiểm soát cùng mở, từ duyệt điểm bán đến kiểm toán công nghệ",
  "FE CREDIT tuyển đồng thời ở thẩm định, rủi ro hoạt động, rủi ro tín dụng, tuân thủ và kiểm toán nội bộ công nghệ thông tin.",
  [(3, HIRE, "Trưởng đơn vị thẩm định tham gia duyệt đại lý, điểm bán và kiosk", "Vị trí này cũng tham gia xét hạn mức thẻ và rà soát chính sách tín dụng.",
    "Participate in the approval process for Agent/Dealer POS collaborations"),
   (7, HIRE, "Sản phẩm mới phải được đánh giá rủi ro hoạt động trước khi triển khai", "Vị trí chính sách rủi ro hoạt động còn lo kế hoạch kinh doanh liên tục.",
    "đảm bảo rủi ro hoạt động trọng yếu được nhận diện và quản lý phù hợp trước khi triển khai"),
   (16, HIRE, "Tuân thủ đối chiếu luật mới với hoạt động thực tế", "Người này theo dõi từng đơn vị hoàn thành yêu cầu tuân thủ đến đâu.",
    "đối chiếu các văn bản pháp luật mới, yêu cầu của cơ quan nhà nước có thẩm quyền và hoạt động thực tế của đơn vị"),
   (32, HIRE, "Kiểm toán công nghệ hỗ trợ các đợt kiểm tra từ bên ngoài", "Các bên được nêu là VPBank, kiểm toán độc lập và Ngân hàng Nhà nước.", None)],
  "Các tin cho thấy nhu cầu người ở khâu kiểm soát. Không có tin nào nói FE CREDIT đang bị thanh tra hay xử phạt.", [15]),
 ("Dữ liệu", "SQL thành yêu cầu ở cả phòng thu hồi nợ, thẻ và chính sách rủi ro",
  "Sáu trong 20 bản mô tả công việc đọc được có nhắc SQL. Chỉ ba vị trí mang tên phân tích dữ liệu; ba vị trí còn lại là nghiệp vụ.",
  [(6, HIRE, "Khối Vận hành tuyển người xây từ điển dữ liệu", "Từ điển ghi nguồn, bảng, trường, định nghĩa và đường đi của dữ liệu.",
    "Develop and maintain the Operations Data Dictionary, including data sources, tables, fields, business definitions, relationships, mapping and data lineage."),
   (8, HIRE, "Chuyên gia dữ liệu thẻ bắt buộc thạo SQL", "Vị trí cần ít nhất 5 năm kinh nghiệm về thẻ tín dụng và 3 năm quản trị dữ liệu.", "bắt buộc phải thông thạo SQL"),
   (15, HIRE, "Vị trí chính sách rủi ro tín dụng cũng cần SQL", "SQL còn có trong yêu cầu của vị trí báo cáo và quản lý nợ.", "Có khả năng sử dụng ngôn ngữ lập trình SQL")],
  "Việc tuyển người lập từ điển dữ liệu gợi ý khối Vận hành chưa có bộ định nghĩa thống nhất. Nguồn không nói trực tiếp điều này.", [23, 26, 27]),
 ("Khuyến mại và an toàn", "Bốn chương trình ưu đãi chồng nhau trong tháng 12, ngay sau hai lần cảnh báo lộ OTP",
  "Từ 8 đến 31/12, khách hàng FE CREDIT gặp cùng lúc bốn chương trình. Trước đó, công ty hai lần nhắc khách bảo vệ tài khoản, cách nhau sáu ngày.",
  [(13, PROMO, "Chương trình Tết tặng 5 xe Honda ICON e và 2.000 e-voucher", "Mỗi xe trị giá 32 triệu đồng, mỗi e-voucher 400.000 đồng; chạy từ 1/12/2026 đến 28/2/2027.", None),
   (28, PROMO, "“Chat với Santa” dành cho 250 khách đầu tiên đủ điều kiện", "Mỗi người nhận e-voucher 200.000 đồng, tổng tối đa 50 triệu đồng, từ 8 đến 31/12.", None),
   (17, PROMO, "Thẻ giảm đến 50% tại Shopee, ShopeeFood và Green SM", "Ưu đãi tháng 12 còn áp dụng với đối tác JCB và một số đối tác du lịch.", None),
   (25, NOTICE, "Cảnh báo tin nhắn, email và ứng dụng giả nhằm lấy OTP", "FE CREDIT đăng ngày 2/12, sau bài nhắc bảo mật tài khoản ngày 26/11.", None)],
  "Hai bài cảnh báo là khuyến nghị chung. Nguồn không nêu vụ việc, số nạn nhân hay thiệt hại.", [33, 35]),
]


def squeeze(text):
    return re.sub(r"\s+", " ", text or "").strip()


def day(iso):
    value = date.fromisoformat(iso[:10])
    return f"{value.day}/{value.month}/{value.year}"


def posted(row):
    return row["job"]["datePosted"][:10] if row.get("job") else None


def is_read(row):
    return bool(row.get("job")) or len(row.get("text") or "") > 200


def host(row):
    return urlsplit(row["url"]).hostname.replace("www.", "")


def title(row):
    return row["job"]["title"] if row.get("job") else (row["fact"] if not row.get("title") or not is_read(row) else row["title"])


def source(number):
    row = ROWS[number - 1]
    return {"sha256": sha256(row["url"].encode()).hexdigest(), "title": title(row), "publisher": host(row),
            "origin_url": row["url"], "origin_host": None, "file_name": None, "url": None, "pages": [], "figures": 0,
            "collected_at": NOW, "published": {"at": posted(row) or row["date"], "precision": "day", "source": "page"}}


def build():
    data = json.loads((SITE / "data/latest.json").read_text(encoding="utf-8"))
    dash, articles, signals = data["dashboard"], [], []
    used = {}
    for index, (label, headline, summary, facts, reading, _) in enumerate(STORIES, 1):
        points = []
        first = facts[0][0]
        facts = [(first, None, headline, summary, None)] + facts + [(first, READING, "Suy luận từ các nguồn trên", reading, None)]
        for order, (number, kind, head, body, quote) in enumerate(facts, 1):
            row = ROWS[number - 1]
            if quote:
                page = squeeze((row.get("job") or {}).get("description")) + " " + squeeze(row.get("text")) + " " + squeeze(row.get("detail"))
                assert squeeze(quote) in page, (number, quote)
            if kind == READING and not head.startswith("Suy luận"):
                head = "Suy luận: " + head[0].lower() + head[1:]
            if kind not in (READING, None) and not is_read(row):
                body += " (Theo danh sách tin; chưa mở được trang gốc để đối chiếu.)"
            if kind:
                used[number] = used.get(number, 0) + (kind != READING)
            base = {"headline": head, "summary": body, "quote": quote, "page": None, "topic_id": "other", "topic_label": label,
                    "theme": None, "period_label": "Năm 2026", "status": "pending", "company_id": "fe"}
            key = f"fe-{index}-{order}"
            points.append({**base, "signal_id": key, "also_pages": [], "url": row["url"]})
            signals.append({**base, "id": key, "company_name": "FE CREDIT", "year": 2026, "historic": False, "auto": False,
                            "group": "core", "source": source(number)})
        articles.append({"id": f"fe-insight-{index}", "company_id": "fe", "company_ids": ["fe"], "topic_id": "other",
                         "topic_label": label, "topics": [label], "year": 2026, "period_label": "Năm 2026", "status": "pending",
                         "headline": headline, "summary": summary, "points": points, "source": source(first)})

    def reason(row):
        if is_read(row):
            return "used", "Đọc xong", ["Đọc được, đã nhận diện công ty"]
        return "failed", "Không truy cập được", ["Không mở LinkedIn tự động" if "linkedin" in row["url"] else
                                                 "Trang chặn bot" if "fecredit" in row["url"] else "Trang không hiện nội dung"]

    documents = []
    for number, row in enumerate(ROWS, 1):
        state, label, reasons = reason(row)
        documents.append({"title": title(row), "publisher": host(row), "url": row["url"], "company": "fe", "type": None, "period": None,
                          "state": state, "status_label": label, "reasons": reasons, "collected_at": NOW, "figures": 0,
                          "insights": used.get(number, 0)})
    read = sum(map(is_read, ROWS))
    hosts = {}
    for row in ROWS:
        entry = hosts.setdefault(host(row), {"host": host(row), "publisher": host(row), "links": 0, "read": 0})
        entry["links"] += 1
        entry["read"] += is_read(row)
    zero = {"links": 0, "documents": 0, "used": 0, "rejected": 0, "figures": 0, "eligible": 0, "approved": 0, "insights": 0}
    ops = dash["ops"]
    ops.update(links={"total": 37, "pdf": 0, "articles": 37, "selected": 37, "waiting": 0, "by_day": [{"day": NOW[:10], "count": 37}]},
               documents={"total": 37, "used": read, "held": 0, "rejected": 0, "failed": 37 - read, "queued": 0},
               searches={"total": 0, "errors": 0, "empty": 0, "runs": 0}, figures={"total": 0, "eligible": 0, "approved": 0},
               insights=len(signals), by_host=sorted(hosts.values(), key=lambda item: -item["links"]), hosts_total=len(hosts),
               document_rows=documents,
               by_company=[{**row, **zero, **({"links": 37, "documents": 37, "used": read, "rejected": 37 - read,
                                               "insights": len(signals)} if row["id"] == "fe" else {})} for row in ops["by_company"]],
               by_indicator=[{**row, "figures": 0, "eligible": 0, "approved": 0, "companies": []} for row in ops["by_indicator"]])
    dash["quality"].update(extracted=0, unique=0, eligible=0, approved=0, pending=0, excluded={}, pending_reasons={}, conflicts=0,
                           documents=37, signals=len(signals))
    counts = {"links": 37, "documents": 37, "records": 0, "signals": len(signals), "articles": len(articles), "cells_changed": 0}
    dash.update(records=[], signals=signals, documents=[], watch=None, run_edition={
        "number": 1, "run": None, "completed_at": NOW, "previous": None, "counts": counts, "totals": counts, "changed": {}, "runs": [],
        "new": {"links": [], "documents": [], "records": [], "signals": [], "articles": []}})
    for cell in dash["cells"]:
        cell.update(record_id=None, history=[], conflict_ids=[], gap={"reason": "not_searched", "label": "Chưa tìm kiếm"})
    briefs = [{"title": row["fact"], "url": row["url"], "publisher": host(row), "company_ids": ["fe"], "company_id": "fe",
               "company_name": "FE CREDIT", "topic_id": "market", "topic_label": "Thị trường", "risk": False, "collected_at": NOW,
               "date": NOW[:10], "time": NOW[11:16], "published": source(number)["published"], "kind": "article", "more_sources": []}
              for number, row in enumerate(ROWS, 1)]
    dash["news"].update(articles=articles, briefs=briefs, reports=[], mentions={"fe": 37}, archive=[], entity_names={"fe": "FE CREDIT"},
                        edition={"date": NOW[:10], "number": 1, "updated_at": NOW, "articles_today": 37, "articles_total": 37, "reports_total": 0})
    return {key: data[key] for key in ("schema_version", "companies")} | {
        "batch": {"id": "fe-insight-2026-12-16", "completed_at": NOW}, "observations": [], "empty_cells": [], "insights": [],
        "review": {"snapshot_id": None, "pending": 0, "candidates": [], "insights": []}, "export_version": "fe-insight", "dashboard": dash}


def replace(text, pairs):
    for old, new in pairs:
        assert text.count(old) == 1, (text.count(old), old)
        text = text.replace(old, new)
    return text


def main():
    data = build()
    # Layout, tabs and styles stay as they are; only two sentences that would be untrue for this edition change.
    script = replace((SITE / "market-intelligence.js").read_text(encoding="utf-8"), [
        ("Bài tổng hợp tự động từ các nhận định AI trích trong cùng một tài liệu; mỗi ý kèm câu trích và trang gốc để kiểm tra.",
         "Bài do AI tổng hợp từ nhiều nguồn, chưa qua người duyệt; mỗi ý kèm trang gốc để kiểm tra. Ý ghi “Suy luận” không có trong nguồn."),
        ("tiêu đề gốc của nơi đăng, chưa được đọc nội dung", "nội dung theo danh sách được cung cấp")])
    page = (SITE / "market-intelligence.html").read_text(encoding="utf-8")
    safe = lambda text: text.replace("</script", "<\\/script")
    logos = {logo.stem: f"data:{mimetypes.guess_type(logo.name)[0]};base64," + base64.b64encode(logo.read_bytes()).decode()
             for logo in (SITE / "logos").iterdir()}
    page = replace(page, [
        ('<script src="./market-intelligence.js" defer></script>', ""),
        ('<script src="./market-demo-config.js"></script>', "<script>" + safe((SITE / "market-demo-config.js").read_text(encoding="utf-8")) + "</script>"),
        ('<script src="./data/latest.js"></script>', "<script>window.MI_DATA = " + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + ";</script>"),
        ("</body>", "<script>window.MI_LOGO_FILES = " + json.dumps(logos) + ";\n" + safe(script) + "</script>\n</body>")])
    out = BASE / "fe-ban-tin-2026-12-16.html"
    out.write_text(page, encoding="utf-8")
    print(out, f"{out.stat().st_size // 1024} KB", "articles", len(STORIES), "points", len(data["dashboard"]["signals"]))


main()
