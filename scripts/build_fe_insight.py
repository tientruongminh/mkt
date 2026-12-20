"""Build the standalone insight page from the link list the project owner supplied (no AI gateway call).

  .venv/bin/python scripts/build_fe_insight.py      reads pages.json, writes fe-insight-2026-12-16.html next to it
"""
from datetime import date
from html import escape
import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[1] / "var/library/runs/fe-insight-2026-12-16"
ROWS = json.loads((BASE / "pages.json").read_text(encoding="utf-8"))
TODAY = date(2026, 12, 16)
GROUPS = [("Bán hàng", [1, 4, 5, 12, 14, 31, 36]), ("Thu hồi nợ, tố tụng", [2, 9, 23, 26, 27]),
          ("Rủi ro, tuân thủ, kiểm toán", [3, 7, 15, 16, 32]), ("Marketing, sản phẩm số", [10, 11, 20, 21]),
          ("Vận hành, thẻ, kế toán", [6, 8, 30, 34]), ("Nhân sự", [29, 37])]
JOBS = sorted(n for _, group in GROUPS for n in group)
assert len(JOBS) == len(set(JOBS)) == 27
READ = [n for n, row in enumerate(ROWS, 1) if row.get("job") or len(row.get("text") or "") > 200]
assert len(ROWS) == 37 and len(READ) == 22


def vn(day):
    return f"{day.day}/{day.month}/{day.year}"


def cite(*numbers):
    return "".join(f'<a class="c" href="{escape(ROWS[n - 1]["url"])}" target="_blank" rel="noopener noreferrer" '
                   f'title="{escape(ROWS[n - 1]["fact"])}">{n}</a>' for n in numbers)


def bars(data, unit="", note=None):
    top = max(value for _, value, *_ in data)
    return '<div class="bars">' + "".join(
        f'<div class="b"><span>{escape(label)}</span><i><u style="width:{value / top * 100:.1f}%"></u></i><b>{value}{unit}</b></div>'
        for label, value in data) + "</div>" + (f'<p class="cap">{note}</p>' if note else "")


def timeline():
    start, end = date(2026, 11, 1), date(2027, 2, 28)
    span = (end - start).days
    items = [("9 Tuần vàng, Hoàn tiền tỷ", date(2026, 11, 1), date(2027, 1, 2)),
             ("Tết “Tính đủ - Tết vui”", date(2026, 12, 1), date(2027, 2, 28)),
             ("Ưu đãi thẻ tháng 12", date(2026, 12, 1), date(2026, 12, 31)),
             ("Chat với Santa", date(2026, 12, 8), date(2026, 12, 31))]
    place = lambda day: (day - start).days / span * 100
    a, b = place(date(2026, 12, 8)), place(date(2026, 12, 31))
    head = "".join(f'<em style="left:{place(d):.1f}%">{t}</em>' for d, t in (
        (date(2026, 11, 1), "T11"), (date(2026, 12, 1), "T12"), (date(2027, 1, 1), "T1"), (date(2027, 2, 1), "T2")))
    rows = "".join(
        f'<div class="t"><span>{n}</span><i><s style="left:{a:.1f}%;width:{b - a:.1f}%"></s>'
        f'<u title="{vn(s)} đến {vn(e)}" style="left:{place(s):.1f}%;width:{place(e) - place(s):.1f}%"></u></i>'
        f'<b>{s.day}/{s.month}–{e.day}/{e.month}</b></div>' for n, s, e in items)
    return (f'<div class="time"><div class="t head"><span></span><i>{head}</i><b></b></div>{rows}</div>'
            '<p class="cap">Vùng nền đậm là 8–31/12, khi cả bốn chương trình cùng chạy. Riêng ưu đãi thẻ, nguồn chỉ ghi "tháng 12".</p>')


def ages():
    data = []
    for row in ROWS:
        if row.get("job"):
            data.append((row["job"]["title"], (TODAY - date.fromisoformat(row["job"]["datePosted"][:10])).days))
    return sorted(data, key=lambda item: -item[1])


INSIGHTS = [
 dict(tag="Thu hồi nợ", sure="Cao", head="FE CREDIT tuyển người ở nhiều khâu đòi nợ, từ phân tích khách hàng đến ra tòa",
  lead="Năm vị trí đang mở nối thành một chuỗi: hai người phân tích để chọn khách cần xử lý, một người nghe lại cuộc gọi đòi nợ, một người lo phân loại nợ và báo cáo CIC, một người đại diện công ty tại tòa.",
  facts=[("Chuyên viên Tố tụng đại diện công ty tại tòa dân sự, trọng tài và thi hành án, đồng thời giám sát các công ty luật đối tác. Vị trí mở từ 22/10.", [2]),
         ("Người kiểm soát chất lượng nghe cuộc gọi ghi âm của nhân viên thu hồi nợ. Lỗi phát hiện được đưa vào báo cáo trừ thưởng.", [9]),
         ("Hai vị trí phân tích dữ liệu thu hồi nợ đều cần SQL và Python, với nhiệm vụ xác định khách hàng mục tiêu.", [23, 26]),
         ("Vị trí báo cáo nợ lo phân loại nợ, trích lập dự phòng và báo cáo cho CIC.", [27]),
         ("Ngày 4/12, FE CREDIT đăng bài nhắc khách: trả chậm có thể phát sinh lãi phí, ảnh hưởng CIC và bị khởi kiện.", [22])],
  read="Thông điệp gửi khách và hướng tuyển dụng trùng nhau ở bước khởi kiện. Nguồn không cho biết số vụ kiện hay nợ quá hạn có tăng không."),
 dict(tag="Sản phẩm", sure="Cao", head="1,2 tỷ đồng hoàn tiền chỉ dành cho khách cũ vay từ 40 triệu đồng",
  lead="“9 Tuần vàng” không nhằm tìm khách mới. Người đã trả hết nợ phải vay mới từ 40 triệu đồng; người còn nợ phải vay từ 70 triệu đồng, và đều phải tự đăng ký trên ứng dụng.",
  figures=[("3.564", "suất, tối đa 396 khách mỗi tuần"), ("≥ 143 tỷ đồng", "giải ngân nếu hết suất (3.564 × 40 triệu)"), ("≤ 1,25%", "tiền thưởng cao nhất so với khoản vay 40 triệu")],
  facts=[("Khách phải đăng ký qua Tiền Mặt Linh Hoạt trên FE ONLINE 2.0, không có tư vấn viên hỗ trợ.", [35]),
         ("Công ty tuyển người phụ trách chiến dịch bán chéo và vay thêm (cross-sell/top-up).", [10]),
         ("Một vị trí chính sách rủi ro tín dụng làm riêng về sản phẩm cho khách cũ và khách hiện hữu.", [15])],
  read="Ưu đãi, marketing và chính sách rủi ro cùng hướng vào khách cũ. Con số 143 tỷ đồng và 1,25% là phép tính từ thể lệ, không phải số FE CREDIT công bố."),
 dict(tag="Ngân hàng số", sure="Trung bình", head="FE CREDIT tìm người dẫn dắt mảng tài khoản và thanh toán trên Ubank",
  lead="Vị trí quản lý sản phẩm số Ubank yêu cầu trên 10 năm kinh nghiệm và chịu trách nhiệm lãi lỗ của mảng tài khoản thanh toán. Đây là yêu cầu kinh nghiệm cao nhất trong các tin đọc được.",
  facts=[("Danh mục cần làm gồm mở tài khoản tức thì, QR, chuyển tiền, tiết kiệm theo mục tiêu, thanh toán hóa đơn và tài chính nhúng.", [11]),
         ("Tiền thưởng “9 Tuần vàng” chỉ trả vào tài khoản Ubank by VPBank, dịch vụ đã tích hợp trong FE ONLINE 2.0.", [35]),
         ("Vị trí thu hút khách mới đo toàn bộ hành trình, từ cài FE ONLINE tới giải ngân hoặc giao dịch đầu tiên, qua Meta, Google, TikTok và Apple.", [20])],
  read="Ứng dụng vay đang được dùng để kéo khách sang tài khoản thanh toán. Mô tả công việc dùng chữ “ngân hàng”, nên chưa rõ vị trí này phục vụ FE CREDIT hay cả VPBank."),
 dict(tag="Mạng lưới bán", sure="Cao", head="FE CREDIT tìm trưởng nhóm bán hàng ở 10 tỉnh, 9 tỉnh thuộc miền Tây",
  lead="Tin tuyển trưởng nhóm bán hàng trực tiếp ghi bảy tỉnh trong phần mô tả, không phải ba tỉnh như ở tiêu đề danh sách. Cộng ba tỉnh của kênh điểm giới thiệu dịch vụ, tổng cộng là 10 tỉnh.",
  figures=[("7 tỉnh", "bán trực tiếp: Cà Mau, Bạc Liêu, Kiên Giang, Tiền Giang, An Giang, Sóc Trăng, Bến Tre"), ("3 tỉnh", "tại điểm giới thiệu dịch vụ: Đồng Nai, Vĩnh Long, Trà Vinh")],
  facts=[("Cả hai vị trí mở từ 11/11 và được gia hạn đến 10/1/2027.", [4, 5]),
         ("Ở trụ sở, công ty tuyển người thiết kế thưởng và thi đua cho đội bán hàng.", [31]),
         ("Ba vị trí khác lo ngân sách bán hàng, dự án chuyển đổi bán hàng và đánh giá hiệu quả đào tạo.", [1, 14, 36])],
  read="Bán hàng là nhóm có nhiều tin nhất (7/27). Nguồn không ghi số lượng tuyển, nên chưa thể gọi là tuyển hàng loạt. Tên tỉnh giữ theo tin tuyển dụng."),
 dict(tag="Kiểm soát", sure="Trung bình", head="Năm vị trí kiểm soát cùng mở, từ duyệt điểm bán đến kiểm toán công nghệ",
  lead="FE CREDIT tuyển đồng thời ở thẩm định, rủi ro hoạt động, rủi ro tín dụng, tuân thủ và kiểm toán nội bộ CNTT.",
  facts=[("Trưởng đơn vị thẩm định tham gia duyệt đại lý, điểm bán và kiosk, bên cạnh duyệt khoản vay.", [3]),
         ("Vị trí rủi ro hoạt động phải đánh giá rủi ro của sản phẩm và quy trình mới trước khi triển khai.", [7]),
         ("Kiểm toán nội bộ CNTT hỗ trợ các đợt kiểm tra của VPBank, kiểm toán độc lập và Ngân hàng Nhà nước.", [32]),
         ("Vị trí tuân thủ đối chiếu văn bản pháp luật mới với hoạt động thực tế của từng đơn vị.", [16])],
  read="Các tin cho thấy nhu cầu người ở khâu kiểm soát. Không có tin nào nói FE CREDIT đang bị thanh tra hay xử phạt."),
 dict(tag="Dữ liệu", sure="Cao", head="SQL thành yêu cầu ở cả phòng thu hồi nợ, thẻ và chính sách rủi ro",
  lead="Sáu trong 20 bản mô tả công việc đọc được có nhắc SQL. Chỉ ba vị trí mang tên phân tích dữ liệu; ba vị trí còn lại là nghiệp vụ.",
  facts=[("Khối Vận hành tuyển người xây từ điển dữ liệu: bảng nào, trường nào, nghĩa gì, lấy từ đâu.", [6]),
         ("Chuyên gia dữ liệu thẻ bắt buộc thạo SQL và có ít nhất 5 năm kinh nghiệm về thẻ tín dụng.", [8]),
         ("SQL cũng có trong yêu cầu của vị trí chính sách rủi ro tín dụng và vị trí báo cáo nợ.", [15, 27])],
  read="Việc tuyển người lập từ điển dữ liệu gợi ý khối Vận hành chưa có bộ định nghĩa thống nhất. Đây là suy luận, nguồn không nói trực tiếp."),
 dict(tag="Khuyến mại và an toàn", sure="Cao", head="Bốn chương trình ưu đãi chồng nhau trong tháng 12, ngay sau hai lần cảnh báo lộ OTP",
  lead="Từ 8 đến 31/12, khách hàng FE CREDIT gặp cùng lúc bốn chương trình. Trước đó, công ty hai lần nhắc khách bảo vệ tài khoản, cách nhau sáu ngày.",
  chart=timeline,
  facts=[("Chương trình Tết có 5 xe Honda ICON e trị giá 32 triệu đồng mỗi giải và 2.000 e-voucher 400.000 đồng.", [13]),
         ("“Chat với Santa” tặng e-voucher 200.000 đồng cho 250 khách đầu tiên đủ điều kiện, tổng tối đa 50 triệu đồng.", [28]),
         ("Thẻ giảm đến 50% tại Shopee, ShopeeFood, Green SM và đối tác JCB.", [17]),
         ("Bài ngày 26/11 và 2/12 cảnh báo tin nhắn, email và ứng dụng giả nhằm lấy OTP.", [33, 25])],
  read="Hai bài cảnh báo là khuyến nghị chung. Nguồn không nêu vụ việc, số nạn nhân hay thiệt hại."),
]


def section(number, item):
    figures = "".join(f"<div><b>{escape(a)}</b><span>{escape(b)}</span></div>" for a, b in item.get("figures", ()))
    facts = "".join(f"<li>{escape(text)} {cite(*src)}</li>" for text, src in item["facts"])
    return (f'<section class="ins" id="i{number}"><div class="no">{number}</div><div><p class="tag">{escape(item["tag"])}'
            f'<span>Độ chắc chắn: {item["sure"].lower()}</span></p><h2>{escape(item["head"])}</h2><p class="lead">{escape(item["lead"])}</p>'
            + (f'<div class="figs">{figures}</div>' if figures else "") + (item["chart"]() if "chart" in item else "")
            + f'<h3>Nguồn nói gì</h3><ul>{facts}</ul><p class="read"><b>Đọc cùng nhau:</b> {escape(item["read"])}</p></div></section>')


def status(number, row):
    if number in READ:
        return "Đã mở và đọc"
    if "linkedin" in row["url"]:
        return "Chưa kiểm: không mở LinkedIn"
    return "Chưa kiểm: trang chặn bot" if "fecredit.com.vn" in row["url"] else "Chưa kiểm: trang không hiện nội dung"


def appendix():
    out = ""
    for n, row in enumerate(ROWS, 1):
        posted = vn(date.fromisoformat(row["job"]["datePosted"][:10])) if row.get("job") else "–"
        out += (f'<tr><td>{n}</td><td>{vn(date.fromisoformat(row["date"]))}</td><td>{posted}</td><td><a href="{escape(row["url"])}" '
                f'target="_blank" rel="noopener noreferrer">{escape(row["fact"])}</a></td><td>{status(n, row)}</td></tr>')
    return out


CSS = """
:root{--bg:#f6f5f1;--card:#fff;--ink:#1c1f23;--mut:#5d646d;--line:#dcdad2;--acc:#a3262e;--bar:#2f6690;--soft:#e8edf1;color-scheme:light}
@media(prefers-color-scheme:dark){:root{--bg:#15171a;--card:#1e2125;--ink:#eceae4;--mut:#a3a9b1;--line:#343940;--acc:#f0868c;--bar:#6fa8d3;--soft:#2b3138;color-scheme:dark}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 "Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif}
main{max-width:980px;margin:auto;padding:40px 20px 72px}h1,h2{font-family:Georgia,"Times New Roman",serif;line-height:1.22;text-wrap:balance}
h1{font-size:clamp(28px,5vw,42px);margin:6px 0 14px}h2{font-size:clamp(21px,3.2vw,28px);margin:4px 0 10px}h3{font-size:14px;margin:20px 0 6px;color:var(--mut)}
a{color:inherit}.dek{font-size:18px;max-width:68ch;margin:0}.kick{color:var(--acc);font-weight:600;margin:0}
.top{border-bottom:2px solid var(--ink);padding-bottom:26px}.two{display:grid;grid-template-columns:1fr 1fr;gap:20px;margin:26px 0}
.box{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:20px}.box h3{margin:0 0 12px;color:var(--ink);font-size:16px}
.ins{display:grid;grid-template-columns:52px 1fr;gap:12px;padding:34px 0;border-bottom:1px solid var(--line)}.ins>div{min-width:0}
.no{font:700 38px/1 Georgia,serif;color:var(--acc)}.tag{margin:0;font-weight:600;color:var(--acc);font-size:14px}.tag span{color:var(--mut);font-weight:400;margin-left:14px}
.lead{font-size:18px;max-width:66ch;margin:0}ul{margin:0;padding-left:20px;max-width:74ch}li{margin:6px 0}
.read{background:var(--soft);border-radius:6px;padding:12px 16px;margin:18px 0 0;max-width:78ch}
.figs{display:flex;flex-wrap:wrap;gap:14px;margin:18px 0}.figs div{flex:1 1 200px;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:14px 16px}
.figs b{display:block;font:700 25px/1.2 Georgia,serif}.figs span{font-size:14px;color:var(--mut)}
.c{display:inline-block;min-width:20px;text-align:center;font-size:12px;line-height:18px;padding:0 5px;margin-left:3px;border:1px solid var(--line);border-radius:4px;text-decoration:none;background:var(--card);color:var(--mut)}.c:hover,.c:focus{border-color:var(--acc);color:var(--acc)}
.b{display:grid;grid-template-columns:minmax(0,11.5em) 1fr 3.2em;gap:10px;align-items:center;font-size:14px;margin:7px 0}.b i{display:block;height:12px}.b u{display:block;height:100%;background:var(--bar);border-radius:0 4px 4px 0}.b b{font-variant-numeric:tabular-nums}
.wide .b{grid-template-columns:minmax(0,24em) 1fr 4.5em}.cap{font-size:13px;color:var(--mut);margin:10px 0 0}
.time{margin:18px 0 0}.t{display:grid;grid-template-columns:12em 1fr 6.5em;gap:10px;align-items:center;font-size:14px}.t i{position:relative;display:block;height:30px;font-style:normal}
.t u{position:absolute;top:9px;height:12px;background:var(--bar);border-radius:4px}.t s{position:absolute;top:0;bottom:0;background:var(--soft)}.t em{position:absolute;font-style:normal;font-size:13px;color:var(--mut)}.t b{font-weight:500}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px;min-width:760px}th,td{text-align:left;vertical-align:top;padding:9px 10px;border-bottom:1px solid var(--line)}th{color:var(--mut);font-weight:600}td:nth-child(-n+3){white-space:nowrap;font-variant-numeric:tabular-nums}
summary{cursor:pointer;font-weight:600;padding:8px 0}
@media(max-width:700px){.two{grid-template-columns:1fr}.ins{grid-template-columns:1fr}.t{grid-template-columns:1fr 6.5em}.t span{grid-column:1/-1}.b,.wide .b{grid-template-columns:1fr 3.5em}.b span{grid-column:1/-1}}
@media print{.ins{break-inside:avoid}body{background:#fff}}
"""


def main():
    old = ages()
    nav = "".join(f'<li><a href="#i{n}">{escape(i["head"])}</a></li>' for n, i in enumerate(INSIGHTS, 1))
    page = f"""<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FE CREDIT: 7 insight từ 37 tin</title><style>{CSS}</style></head><body><main>
<header class="top"><p class="kick">FE CREDIT, 25/11 đến 15/12/2026</p>
<h1>FE CREDIT tuyển người thu hồi nợ, bán thêm cho khách cũ và phát triển tài khoản thanh toán</h1>
<p class="dek">37 tin trong ba tuần, gồm 27 tin tuyển dụng. Đọc phần mô tả công việc cho thấy công ty đang cần người làm việc gì, điều mà tiêu đề tin không nói.</p></header>
<div class="two"><div class="box"><h3>27 tin tuyển dụng theo nhóm việc</h3>{bars([(a, len(b)) for a, b in GROUPS])}
<p class="cap">Đếm số tin, không phải số người cần tuyển. Nguồn không ghi số lượng.</p></div>
<div class="box"><h3>Bảy insight</h3><ol style="margin:0;padding-left:20px">{nav}</ol></div></div>
{"".join(section(n, i) for n, i in enumerate(INSIGHTS, 1))}
<section style="padding-top:34px"><h2>Cần biết khi dùng các insight này</h2>
<ul><li><b>“Cập nhật” không có nghĩa là mới.</b> Trong 19 tin CareerViet, chỉ 6 tin đăng lần đầu từ 25/11. Chín tin có ngày cập nhật cách ngày đăng gốc đúng 30 hoặc 60 ngày, khớp với việc gia hạn định kỳ.</li>
<li><b>22/37 tin đã được mở và đọc.</b> 15 tin còn lại dựa vào câu tóm tắt trong danh sách: 8 trang fecredit.com.vn chặn bot, 6 tin LinkedIn không được mở tự động, 1 trang VietnamWorks không hiện nội dung.</li>
<li><b>Nguồn lệch về tuyển dụng.</b> Không có tin về lợi nhuận, nợ xấu, lãnh đạo, vụ án hay phản ánh khách hàng. Hai thông báo lãi suất tháng 11 không hiện con số {cite(18, 19)}.</li>
<li><b>Một tin không phải sự kiện của FE CREDIT:</b> bài của Học Luật là phân tích pháp lý chung, nên không đưa vào insight {cite(24)}.</li></ul>
<div class="box wide" style="margin-top:22px"><h3>Số ngày mỗi tin đã mở, tính từ ngày đăng gốc đến 16/12</h3>{bars(old, " ngày", "19 tin CareerViet. Tin mở lâu có thể do khó tuyển hoặc tuyển liên tục; nguồn không nói lý do.")}</div></section>
<section style="padding-top:34px"><h2>37 tin nguồn</h2><details><summary>Mở bảng nguồn</summary><div class="scroll"><table><thead><tr><th>#</th><th>Ngày trong danh sách</th><th>Ngày đăng gốc</th><th>Nội dung</th><th>Kiểm chứng</th></tr></thead><tbody>{appendix()}</tbody></table></div></details></section>
</main></body></html>"""
    out = BASE / "fe-insight-2026-12-16.html"
    out.write_text(page, encoding="utf-8")
    print(out, len(page), "read", len(READ), "new", sum(d <= 21 for _, d in old), "longest", old[0])


main()
