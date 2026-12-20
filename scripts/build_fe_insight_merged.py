"""FE CREDIT insight bulletin from both link groups (the 37-item list and var/library), job ads left out. No AI call.

  .venv/bin/python scripts/build_fe_insight_merged.py

Stories were written by hand; every quote is checked against the stored page text. Layout is the original front end.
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
SITE = ROOT / "var/site"                                              # the original front end, read only
OUT = ROOT / "var/library/runs/fe-insight-2026-12-17/fe-ban-tin-insight-2026-12-17.html"
LIST = json.loads((ROOT / "var/library/runs/fe-insight-2026-12-16/pages.json").read_text(encoding="utf-8"))
LIBRARY = {row["doc_id"]: row for row in map(json.loads, (ROOT / "var/library/library.jsonl").read_text(encoding="utf-8").splitlines())}
NOW = "2026-12-17T14:40:00+07:00"
PROMO, NOTICE, PRESS, PRODUCT, REVIEW, READING = "Khuyến mại", "Thông báo", "Báo chí", "Sản phẩm", "Ý kiến người dùng", "Suy luận"
# Sources: a number is an item of the 37-item list; lib-... is a page of the library.
VNB9M, KIS, TT69, NPL = "lib-56793041f406", "lib-1c8592ab0e60", "lib-08b4fe9b7485", "lib-fd60c210c02b"
VIKKI, VNB17, VNB13, NDA = "lib-fc6660e941a0", "lib-17b00124396f", "lib-afc66bf514e9", "lib-d50bb91e0fb4"
PLAYVI, PLAYEN, BUNG, FRAUD = "lib-06e2ee03c5a5", "lib-2101be96e01b", "lib-87ab7b3e30f4", "lib-e4c0e6b7de65"
H24, TET26, FPT = "lib-cb71ab2143db", "lib-7bb73dfda134", "lib-e140daabf72a"
TITLES = {VIKKI: "Bản tin thị trường 10/12/2026 (Vikki Bank)", NDA: "VPBank: nghị quyết thông qua thỏa thuận bảo mật với SMBC và SMBC Consumer Finance"}
OTHER_ITEMS = [17, 18, 19, 28]                                        # other non-job items of the list, shown as links only

# label, headline, summary, points: (source, kind, headline, summary, quote or None), reading
STORIES = [
 ("Lợi nhuận", "FE CREDIT cần lãi 868 tỷ đồng trong quý IV, nhiều hơn cả năm 2025",
  "Sau chín tháng, công ty lãi trước thuế 311 tỷ đồng trên kế hoạch 1.179 tỷ đồng. Phần còn thiếu bằng khoảng 5,5 lần lợi nhuận quý III, quý tốt nhất từ đầu năm.",
  [(VNB9M, PRESS, "Lãi chín tháng giảm 35,6%, còn 311 tỷ đồng", "Cùng kỳ năm 2025 là 483 tỷ đồng. Trong nhóm được so sánh, VietCredit lãi gần 1.559 tỷ đồng và HD SAISON 1.184 tỷ đồng.",
    "FE Credit ghi nhận lợi nhuận trước thuế 9 tháng đầu năm đạt 311 tỷ đồng, giảm 35,6% so với mức 483 tỷ đồng cùng kỳ năm trước."),
   (VIKKI, PRESS, "Quý III gấp đôi quý II nhưng vẫn kém cùng kỳ 26,5%", "Lãi quý III khoảng 159 tỷ đồng, cao hơn tổng hai quý đầu năm. Đà hồi phục có thật, nhưng chưa về mức của năm ngoái.",
    "FECredit đạt LNTT 159 tỷ(+111% QoQ, -26,5% YoY)"),
   (VNB9M, PRESS, "Kế hoạch 2026 đòi hỏi lợi nhuận gần gấp đôi", "Mục tiêu 1.179 tỷ đồng được đặt sau hai năm có lãi trở lại: 512 tỷ đồng năm 2024 và 611 tỷ đồng năm 2025.",
    "Bước sang năm 2026, FE Credit đặt kế hoạch lợi nhuận trước thuế đạt 1.179 tỷ đồng, tăng gần 93% so với kết quả thực hiện năm trước."),
   (KIS, PRESS, "FE CREDIT chậm kế hoạch nhất trong nhóm VPBank", "Ngân hàng mẹ đã đạt 74% kế hoạch năm, VPBankS 54%, OPES 99%. FE CREDIT mới đạt 26%.",
    "mới hoàn thành 26% kế hoạch cả năm."),
   (VNB9M, READING, "Nếu quý IV chỉ bằng quý III, cả năm đạt khoảng 470 tỷ đồng", "Mức đó bằng 40% kế hoạch và thấp hơn năm 2025. Quý IV/2025, lấy số cả năm trừ chín tháng, công ty chỉ lãi khoảng 128 tỷ đồng.", None)],
  "Cần một quý lãi gấp gần bảy lần quý IV năm ngoái mới kịp kế hoạch. Khả năng hụt kế hoạch rất cao, trừ khi dự phòng giảm mạnh hoặc có khoản thu bất thường."),
 ("Dự phòng và nợ xấu", "Cứ 100 đồng làm ra trước dự phòng, FE CREDIT chỉ giữ lại 2,4 đồng",
  "Nửa đầu năm, công ty có doanh thu hơn 10.232 tỷ đồng và lãi trước dự phòng 6.311 tỷ đồng. Dự phòng lấy đi 6.158 tỷ đồng, nên lãi trước thuế còn 153 tỷ đồng.",
  [(TT69, PRESS, "Dự phòng tăng từ 5.674 tỷ lên 6.158 tỷ đồng", "Số này bằng 97,6% lợi nhuận trước dự phòng, cao hơn mức khoảng 95,5% của cùng kỳ.",
    "Chi phí dự phòng tăng từ 5.674 tỉ lên 6.158 tỉ đồng, tương đương 97,6% lợi nhuận trước dự phòng, cao hơn mức khoảng 95,5% cùng kỳ."),
   (TT69, READING, "Kinh doanh tốt hơn khoảng 370 tỷ đồng, dự phòng tăng thêm 484 tỷ đồng", "Lợi nhuận trước dự phòng tăng 6,2%, nhưng toàn bộ phần tăng đã bị dự phòng lấy hết. Vì vậy doanh thu tăng 7,7% mà lãi vẫn giảm 43%.", None),
   (TT69, PRESS, "VietCredit giữ được 44,8 đồng, Mcredit 4,4 đồng", "Mcredit cũng gần như không còn lãi sau dự phòng. Dự phòng chỉ lấy 55,2% lợi nhuận của VietCredit.",
    "mỗi 100 đồng lợi nhuận trước dự phòng để lại khoảng 44,8 đồng lợi nhuận trước thuế tại VietCredit, 4,4 đồng tại Mcredit và 2,4 đồng tại FE CREDIT."),
   (TT69, PRESS, "Chủ tịch VPBank muốn đưa nợ xấu về 11–12%", "Tỷ lệ này từng lên khoảng 20% sau dịch, rồi giảm về 14–15%.",
    "doanh nghiệp tiếp tục tái cấu trúc để đưa về khoảng 11-12%."),
   (NPL, PRESS, "Nợ xấu cuối năm 2025 ước khoảng 15,3%", "Đây là ước tính của Doanh Nghiệp Biz hồi tháng 1, không phải số FE CREDIT công bố. Mục tiêu 11–12% vì vậy còn khá xa.",
    "tỷ lệ nợ xấu (NPL) ước tính khoảng 15,3% tại thời điểm cuối năm 2025"),
   (TT69, READING, "Dự phòng giảm 1% thì lãi nửa năm tăng khoảng 40%", "1% của 6.158 tỷ đồng là khoảng 62 tỷ đồng, so với lãi 153 tỷ đồng. Chiều ngược lại cũng đúng: dự phòng tăng thêm 2,5% là hết lãi.", None)],
  "Lợi nhuận của FE CREDIT hiện phụ thuộc vào chất lượng nợ nhiều hơn vào doanh số. Con số nên theo dõi đầu tiên trong báo cáo quý IV là chi phí dự phòng."),
 ("Thị phần", "Thị trường tăng 9,6%, FE CREDIT tăng 5,3%, còn Home Credit và HD SAISON bỏ xa",
  "Trong nửa đầu năm 2026, dư nợ Home Credit tăng 17% và HD SAISON tăng 15,3%. FE CREDIT tăng chậm hơn toàn ngành, tức là đang mất thị phần.",
  [(VNB17, PRESS, "Mcredit còn chậm hơn, chỉ tăng 1,8%", "VietnamBiz dẫn báo cáo ngành tháng 12 của FiinRatings. Tăng nhanh nhất là TNEX Finance với 63,6%.",
    "dư nợ tại FE Credit tăng 5,3%, Mcredit tăng 1,8%"),
   (VNB17, PRESS, "Nhóm công ty thuộc ngân hàng nội mất hơn 14 điểm phần trăm thị phần", "Nhóm gồm FE CREDIT, Mcredit, HD SAISON và TNEX chiếm 55,5% dư nợ năm 2021, nay còn 41,1%.",
    "Tỷ trọng dư nợ của nhóm này giảm từ 55,5% năm 2021 xuống còn 41,1% vào cuối tháng 6/2026."),
   (VNB17, PRESS, "Cũng nhóm này tạo ra khoảng 92% nợ xấu tăng thêm của ngành", "Tỷ lệ nợ xấu của nhóm là 13,4%. Home Credit ở mức 1,5%. Bài báo không tách riêng số của FE CREDIT.",
    "đóng góp khoảng 92% mức tăng quy mô nợ xấu toàn ngành trong nửa đầu năm 2026."),
   (VNB13, PRESS, "Đến cuối tháng 9, dư nợ tín dụng FE CREDIT đã tăng 12,1%", "Dư nợ đạt 72.112 tỷ đồng.", "Dư nợ cấp tín dụng cuối tháng 9 đạt 72.112 tỷ đồng, tăng 12,1% so với đầu năm."),
   (VNB17, READING, "Thuộc ngân hàng nội không đồng nghĩa với yếu", "HD SAISON ở cùng nhóm nhưng có ROA 4,6%, cao nhất nhóm, và tăng trưởng gần gấp ba FE CREDIT. Khác biệt nằm ở từng công ty.", None)],
  "Từ 5,3% cuối tháng 6 lên 12,1% cuối tháng 9, FE CREDIT có vẻ đã cho vay nhanh trở lại trong quý III. Hai số lấy từ hai nguồn nên có thể khác cách tính. Nếu đúng, chất lượng các khoản vay mới sẽ lộ rõ trong năm 2027."),
 ("Cổ đông", "Nhóm SMBC có thể hưởng 59% lợi ích kinh tế tại FE CREDIT",
  "VPBank đang đàm phán để SMBC nâng sở hữu tại ngân hàng từ 15% lên 20%. Cộng với 49% vốn FE CREDIT đang nắm trực tiếp, phần của nhóm Nhật tăng từ 56,5% lên 59%.",
  [(VNB13, PRESS, "Chủ tịch VPBank xác nhận đàm phán khi ở Nhật ngày 9/11", "VPBank dự kiến chào bán riêng lẻ hơn 624 triệu cổ phiếu cho một nhà đầu tư nước ngoài. Nếu SMBC mua hết, tỷ lệ sẽ xấp xỉ 20%.",
    "nhằm nâng tỷ lệ sở hữu của đối tác Nhật Bản từ 15% lên 20%."),
   (VNB13, PRESS, "Con số 59% là phép tính của VietnamBiz", "Đây là lợi ích kinh tế quy đổi, không phải quyền biểu quyết. Phần vốn trực tiếp tại FE CREDIT vẫn là 49%.",
    "đưa tổng mức quy đổi của nhóm SMFG đạt 59%, cao hơn 2,5 điểm phần trăm."),
   (NDA, NOTICE, "Ngày 30/11, VPBank duyệt thỏa thuận bảo mật với SMBC và SMBC Consumer Finance", "Nghị quyết không nhắc tới FE CREDIT và không nói thông tin trao đổi là gì.", None),
   (NDA, READING, "Sự có mặt của SMBC Consumer Finance là chi tiết đáng chú ý", "Nếu chỉ bàn mua thêm cổ phần VPBank thì SMBC là đủ. SMBC Consumer Finance là bên nắm 49% FE CREDIT, nên có khả năng mảng cho vay tiêu dùng cũng được đưa ra bàn.", None),
   (VNB17, PRESS, "Năm 2026, các công ty cùng ngành cũng đổi chủ", "HDBank nâng sở hữu tại HD SAISON từ 50% lên 75% hồi tháng 3. SHB Finance về tay Krungsri và đổi tên thành SFinance hồi tháng 10.",
    "HDBank nâng tỷ lệ sở hữu tại HD Saison từ 50% lên 75% vào tháng 3/2026")],
  "Vốn ngoại vào thêm ở VPBank chưa chắc chảy xuống FE CREDIT. Dấu hiệu cần chờ là một công bố nêu thẳng tên FE CREDIT: tăng vốn, đổi tỷ lệ sở hữu hoặc đổi người điều hành."),
 ("Ứng dụng và Übank", "“9 Tuần vàng”: FE CREDIT thưởng cho khách cũ tự vay trên ứng dụng",
  "Chương trình hơn 1,2 tỷ đồng không dành cho khách mới. Người đã trả hết nợ phải vay từ 40 triệu đồng, người còn nợ phải vay từ 70 triệu đồng, đều không qua tư vấn viên.",
  [(35, PROMO, "Tiền thưởng chỉ trả vào tài khoản Übank của VPBank", "Khách phải có tài khoản Übank hợp lệ mới nhận được tiền.",
    "Toàn bộ tiền thưởng sẽ được chuyển trực tiếp vào tài khoản Übank by VPBank hợp lệ của khách hàng sau khi chương trình kết thúc."),
   (PLAYEN, PRODUCT, "70 triệu đồng cũng là hạn mức vay tối đa ghi trên Google Play", "Trang ứng dụng ghi khoản vay tiền mặt trực tuyến từ 10 đến 70 triệu đồng, lãi 15–35%/năm.",
    "Loan limit: from 10,000,000 - 70,000,000 VND"),
   (PLAYEN, READING, "Khách còn nợ phải vay kịch trần mới được thưởng", "Điều này đúng nếu hạn mức trên Google Play áp dụng cho cả Tiền Mặt Linh Hoạt. Ưu đãi khi đó đẩy người đang nợ vay thêm ở mức cao nhất.", None),
   (35, READING, "Quy mô quá nhỏ để kéo dư nợ, nên mục tiêu có lẽ là đổi thói quen", "3.564 suất × 40 triệu đồng là khoảng 143 tỷ đồng, bằng 0,2% dư nợ 72.112 tỷ đồng. Cái FE CREDIT thu được là khách tự vay và có tài khoản Übank.", None),
   (PLAYVI, REVIEW, "Một người dùng nói Übank bị lập khi chưa đồng ý", "Người này viết ngày 12/12 rằng ứng dụng lag, lưu QR lỗi và khóa Übank làm cách trả mặc định. Đây là ý kiến một người, chưa được kiểm chứng.",
    "chưa xác nhận đã tự ý lập Ubank")],
  "FE CREDIT đang dùng khoản vay để kéo khách sang tài khoản của VPBank và bớt phụ thuộc tư vấn viên. Điểm yếu là trải nghiệm: nếu khách thấy bị ép mở Übank, ưu đãi dễ phản tác dụng."),
 ("Thu hồi nợ", "FE CREDIT cảnh báo “bùng nợ” và kiện tụng, khách phàn nàn bị gọi 4–5 cuộc một ngày",
  "Trong hai tuần, công ty hai lần nhắc khách về hậu quả không trả nợ. Cùng lúc, một người dùng kể bị gọi liên tục dù còn một tuần mới đến hạn.",
  [(BUNG, NOTICE, "Ngày 20/11: hội nhóm “bùng nợ” không xóa được nợ", "Công ty nói có thể khởi kiện, và nợ xấu lưu lâu dài trên CIC. Khách gặp khó được khuyên giữ liên lạc để cơ cấu lại nợ.",
    "FE CREDIT nhấn mạnh không có hội nhóm hay lời tư vấn nào trên mạng có thể tự động xóa nghĩa vụ trả nợ hợp pháp của người vay."),
   (22, NOTICE, "Ngày 4/12: trả chậm có thể bị khởi kiện", "Bài đăng khuyên khách trả trước hạn ít nhất hai ngày làm việc.", None),
   (PLAYVI, REVIEW, "Ngày 13/12: một khách kể bị gọi 4–5 cuộc mỗi ngày", "Người này cho rằng nhắn tin hoặc gửi email là đủ. Đây là ý kiến một người trên Google Play; ứng dụng vẫn được chấm 4,7 sao từ 20.700 lượt đánh giá.",
    "thời hạn còn 1 tuần mới thanh toán mà ngày nào cũng gọi hoài 4-5 cuộc"),
   (24, PRESS, "Luật cho nhắc nợ tối đa năm lần một ngày", "Trang Học Luật dẫn Thông tư 43/2016, đã sửa năm 2019. Việc đôn đốc không được có hành vi đe dọa.",
    "Số lần nhắc nợ tối đa là năm lần trong một ngày")],
  "Nếu lời kể là đúng, tần suất gọi đã sát trần luật định ngay cả với khách chưa quá hạn. Nợ xấu cao khiến công ty khó nới tay, nên phàn nàn kiểu này là rủi ro danh tiếng cần theo dõi. Một lời kể chưa đủ để nói đây là chuyện phổ biến."),
 ("Gian lận", "Kẻ gian ghép ảnh mình với thông tin người khác để mua trả góp",
  "Công an Đồng Nai bắt giữ người dùng giấy tờ giả để ký hợp đồng trả góp với FE CREDIT, Mcredit và Home Credit. Người bị lấy thông tin có thể gánh nợ xấu dù không vay.",
  [(FRAUD, PRESS, "Giấy tờ giả mang ảnh thật của người đi vay", "Phần thông tin cá nhân trên CMND/CCCD là của nạn nhân.",
    "mang hình ảnh của mình nhưng chứa thông tin cá nhân của người khác để lập hồ sơ"),
   (FRAUD, PRESS, "Nạn nhân có thể bị ghi nợ xấu và khó vay về sau", "Công an khuyên người dân tự kiểm tra thường xuyên thông tin tín dụng của mình.",
    "người bị hại có thể bị ghi nhận khoản nợ không do mình thực hiện"),
   (25, NOTICE, "Cảnh báo ngày 2/12 của FE CREDIT tập trung vào OTP", "Công ty nhắc khách không đưa mã OTP cho bất kỳ ai, đề phòng tin nhắn và ứng dụng giả.", None),
   (33, NOTICE, "Ngày 26/11, công ty khuyên khách giữ kín mật khẩu và OTP", "Bài đăng nêu các kênh chính thức của FE CREDIT.", None),
   (FRAUD, READING, "Giữ kín OTP không chặn được kiểu gian lận này", "Hồ sơ lập bằng giấy tờ giả nên nạn nhân có thể không nhận được mã nào. So khuôn mặt với ảnh trên thẻ cũng dễ khớp, vì ảnh là của chính kẻ gian. Cần đối chiếu với chip hoặc dữ liệu dân cư.", None)],
  "Ba công ty cùng bị nhắm tới, nên lỗ hổng có lẽ nằm ở khâu xét duyệt tại điểm bán trả góp. Bài báo không nêu số vụ và số tiền thiệt hại."),
 ("Mùa Tết", "FE CREDIT nói “vay có tính toán” nhưng mở chương trình Tết kéo dài ba tháng",
  "“Tính đủ, Tết vui” chạy từ 1/12/2026 đến 28/2/2027, tổng ưu đãi hơn 2,5 tỷ đồng. Người dân năm nay thận trọng hơn khi chi tiêu Tết.",
  [(H24, PROMO, "Giải cao nhất là năm xe máy điện Honda ICON e", "Quay số dành cho khách vay mua xe máy, điện thoại và điện máy. Khách vay tiền mặt nhận phiếu quà từ 400.000 đồng đến 3 triệu đồng.",
    "với cơ hội nhận một trong năm xe máy điện Honda ICON e trị giá đến 32 triệu đồng"),
   (H24, PROMO, "Hơn 2.700 buổi livestream, 25 phiên bán lưu động, 10 hội chợ", "Công ty còn phối hợp với hơn 50 hệ thống cửa hàng xe máy.",
    "đồng thời thực hiện hơn 2.700 phiên livestream"),
   (H24, PRESS, "Chỉ 62% người Việt hào hứng hơn với Tết, năm trước là 74%", "Khảo sát của NielsenIQ cũng cho thấy doanh số hàng tiêu dùng nhanh tăng 4%, nhưng lượng hàng chỉ tăng 0,1%.",
    "tỷ lệ người Việt hào hứng hơn với Tết chỉ còn 62%, giảm từ 74% của năm trước."),
   (TET26, PROMO, "Tết trước, FE CREDIT công bố gói hơn 3 tỷ đồng", "Ba chương trình khi đó chạy đến 15/3/2026. Năm nay, gói Tết cộng “9 Tuần vàng” là khoảng 3,7 tỷ đồng.",
    "triển khai đồng loạt 3 chương trình ưu đãi Tết"),
   (FPT, PROMO, "Chủ thẻ JCB Plus được giảm đến 1 triệu đồng tại FPT Shop", "Áp dụng 15–31/12 cho đơn từ 10 triệu đồng; đơn từ 5 triệu đồng giảm 500.000 đồng.",
    "Từ ngày 15/12 đến hết ngày 31/12/2026.")],
  "Thông điệp thận trọng hợp với tâm lý người mua và với áp lực nợ xấu của chính công ty. Nhưng kế hoạch lợi nhuận còn thiếu 74% lại đòi hỏi bán nhiều hơn. Hai mục tiêu này kéo ngược nhau trong quý IV."),
]
# company, indicator, period, value, display, unit, source, quote
FIGURES = [
 ("fe", "pre_tax_profit", "FY2024", 512, "512 tỷ", "VND bn", VNB9M, "công ty đã có lãi trở lại với lợi nhuận trước thuế đạt 512 tỷ đồng."),
 ("fe", "pre_tax_profit", "FY2025", 611, "611 tỷ", "VND bn", VNB13, "FE Credit ghi nhận 611 tỷ đồng lợi nhuận trước thuế năm 2025"),
 ("fe", "pre_tax_profit", "1H2026", 153, "153 tỷ", "VND bn", TT69, "giảm 42,8% xuống còn 153 tỉ đồng."),
 ("hc", "pre_tax_profit", "1H2026", 1680, "1.680 tỷ", "VND bn", TT69, "tiếp tục dẫn đầu với 1.680 tỉ đồng, tăng 15,2%"),
 ("hds", "pre_tax_profit", "1H2026", 804, "804 tỷ", "VND bn", TT69, "HD SAISON đạt 804 tỉ đồng, tăng 13,4%."),
 ("mc", "pre_tax_profit", "1H2026", 100, "khoảng 100 tỷ", "VND bn", TT69, "Mirae Asset Finance Việt Nam và Mcredit lần lượt ghi nhận lợi nhuận trước thuế 191 tỉ đồng và khoảng 100 tỉ đồng."),
 ("fe", "provision_expense", "1H2026", 6158, "6.158 tỷ", "VND bn", TT69, "Chi phí dự phòng tăng từ 5.674 tỉ lên 6.158 tỉ đồng"),
 ("mc", "provision_expense", "1H2026", 2182, "2.182 tỷ", "VND bn", TT69, "Chi phí dự phòng ở mức 2.182 tỉ đồng"),
 ("fe", "loan_growth", "1H2026", 5.3, "5,3%", "%", VNB17, "dư nợ tại FE Credit tăng 5,3%, Mcredit tăng 1,8%"),
 ("mc", "loan_growth", "1H2026", 1.8, "1,8%", "%", VNB17, "dư nợ tại FE Credit tăng 5,3%, Mcredit tăng 1,8%"),
 ("hc", "loan_growth", "1H2026", 17, "17%", "%", VNB17, "Home Credit tăng 17% và HD Saison tăng 15,3%."),
 ("hds", "loan_growth", "1H2026", 15.3, "15,3%", "%", VNB17, "Home Credit tăng 17% và HD Saison tăng 15,3%."),
 ("hc", "npl_ratio", "1H2026", 1.5, "1,5%", "%", VNB17, "duy trì tỷ lệ nợ xấu ở mức 1,5%"),
 ("fe", "npl_ratio", "FY2025", 15.3, "khoảng 15,3%", "%", NPL, "tỷ lệ nợ xấu (NPL) ước tính khoảng 15,3% tại thời điểm cuối năm 2025"),
]


def squeeze(text):
    return re.sub(r"\s+", " ", text or "").strip()


def entry(key):
    """One source as {url, title, text, date}, whichever group it comes from."""
    if isinstance(key, int):
        row = LIST[key - 1]
        assert not row.get("job") and "đăng tuyển" not in row["fact"], key
        read = len(row.get("text") or "") > 200
        return {"url": row["url"], "title": row["title"] if read and row.get("title") else row["fact"], "text": row.get("text") or "", "date": row["date"], "read": read}
    row = LIBRARY[key]
    return {"url": row["url"], "title": TITLES.get(key) or row["title"], "text": row["text"], "date": (row.get("published_at") or "")[:10] or None, "read": True}


def host(row):
    return urlsplit(row["url"]).hostname.replace("www.", "")


def source(key):
    row = entry(key)
    return {"sha256": sha256(row["url"].encode()).hexdigest(), "title": row["title"], "publisher": host(row),
            "origin_url": row["url"], "origin_host": None, "file_name": None, "url": None, "pages": [], "figures": 0,
            "collected_at": NOW, "published": {"at": row["date"], "precision": "day", "source": "page"} if row["date"] else None}


def check(key, quote):
    assert squeeze(quote) in squeeze(entry(key)["text"]), (key, quote)


def figures(dash):
    """Fill the original figures table: same period for every company, earlier years as history."""
    records = []
    for company, indicator, period, value, display, unit, key, quote in FIGURES:
        check(key, quote)
        row = entry(key)
        ident = sha256(f"{company}|{indicator}|{period}".encode()).hexdigest()
        proof = {"page": None, "quote": quote, "url": row["url"], "publisher": host(row), "record_id": ident}
        records.append({"id": ident, "company_id": company, "indicator_id": indicator, "period": period, "year": int(period[-4:]),
                        "period_note": "", "value": float(value), "unit": unit, "display": display,
                        "qualifier": "khoảng" if "khoảng" in display else "", "scope": "unknown", "scope_label": "", "status": "pending",
                        "review_reasons": ["Chờ analyst duyệt"], "review_codes": ["analyst_approval_required"], "issues": [],
                        "quote": quote, "page": None, "source": {"title": row["title"], "publisher": host(row),
                        "sha256": sha256(row["url"].encode()).hexdigest(), "url": row["url"]}, "evidence": [proof],
                        "eligible": True, "issue_labels": []})
    cells = []
    for cell in dash["cells"]:
        company, indicator = cell["company_id"], cell["indicator_id"]
        mine = [r for r in records if (r["company_id"], r["indicator_id"]) == (company, indicator)]
        if mine:
            mine.sort(key=lambda r: (r["year"], r["period"][0] != "1"))
            last = mine[-1]
            cells.append({"company_id": company, "indicator_id": indicator, "record_id": last["id"], "period": last["period"],
                          "history": [{"period": r["period"], "label": r["period"] if r["period"][0] == "1" else f"Năm {r['year']}", "record_id": r["id"],
                                       "value": r["value"], "display": r["display"], "status": "pending"} for r in mine],
                          "conflict_ids": [], "other_ids": []})
        else:
            cells.append({"company_id": company, "indicator_id": indicator, "record_id": None,
                          "gap": {"reason": "not_searched", "label": "Chưa tìm kiếm"}})
    return records, cells


def build():
    data = json.loads((SITE / "data/latest.json").read_text(encoding="utf-8"))
    dash, articles, signals = data["dashboard"], [], []
    used = {}
    for index, (label, headline, summary, facts, reading) in enumerate(STORIES, 1):
        points = []
        first = facts[0][0]
        facts = [(first, None, headline, summary, None)] + facts + [(first, READING, "Suy luận từ các nguồn trên", reading, None)]
        for order, (number, kind, head, body, quote) in enumerate(facts, 1):
            row = entry(number)
            if quote:
                check(number, quote)
            if kind == READING and not head.startswith("Suy luận"):
                head = "Suy luận: " + head[0].lower() + head[1:]
            if kind not in (READING, None) and not row["read"]:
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

    records, cells = figures(dash)
    for row in FIGURES:
        used.setdefault(row[6], 0)
    keys = list(used) + OTHER_ITEMS
    keys.sort(key=lambda key: entry(key)["date"] or "", reverse=True)
    documents, hosts = [], {}
    for key in keys:
        row = entry(key)
        count = sum(figure[6] == key for figure in FIGURES)
        documents.append({"title": row["title"], "publisher": host(row), "url": row["url"], "company": "fe", "type": None, "period": None,
                          "state": "used" if row["read"] else "failed", "status_label": "Đọc xong" if row["read"] else "Không truy cập được",
                          "reasons": ["Đọc được, đã nhận diện công ty" if row["read"] else "Trang chặn bot"], "collected_at": NOW,
                          "figures": count, "insights": used.get(key, 0)})
        item = hosts.setdefault(host(row), {"host": host(row), "publisher": host(row), "links": 0, "read": 0})
        item["links"] += 1
        item["read"] += row["read"]
    total, read = len(keys), sum(entry(key)["read"] for key in keys)
    per = lambda field, value: sum(record[field] == value for record in records)
    zero = {"links": 0, "documents": 0, "used": 0, "rejected": 0, "figures": 0, "eligible": 0, "approved": 0, "insights": 0}
    ops = dash["ops"]
    ops.update(links={"total": total, "pdf": 2, "articles": total - 2, "selected": total, "waiting": 0, "by_day": [{"day": NOW[:10], "count": total}]},
               documents={"total": total, "used": read, "held": 0, "rejected": 0, "failed": total - read, "queued": 0},
               searches={"total": 0, "errors": 0, "empty": 0, "runs": 0}, figures={"total": len(records), "eligible": len(records), "approved": 0},
               insights=len(signals), by_host=sorted(hosts.values(), key=lambda item: -item["links"]), hosts_total=len(hosts),
               document_rows=documents,
               by_company=[{**row, **zero, "figures": per("company_id", row["id"]), "eligible": per("company_id", row["id"]),
                            **({"links": total, "documents": total, "used": read, "rejected": total - read,
                                               "insights": len(signals)} if row["id"] == "fe" else {})} for row in ops["by_company"]],
               by_indicator=[{**row, "figures": per("indicator_id", row["id"]), "eligible": per("indicator_id", row["id"]), "approved": 0,
                              "companies": sorted({r["company_id"] for r in records if r["indicator_id"] == row["id"]})} for row in ops["by_indicator"]])
    dash["quality"].update(extracted=len(records), unique=len(records), eligible=len(records), approved=0, pending=len(records), excluded={}, pending_reasons={}, conflicts=0,
                           documents=total, signals=len(signals))
    counts = {"links": total, "documents": total, "records": len(records), "signals": len(signals), "articles": len(articles), "cells_changed": 0}
    dash.update(records=records, cells=cells, signals=signals, documents=[], watch=None, run_edition={
        "number": 1, "run": None, "completed_at": NOW, "previous": None, "counts": counts, "totals": counts, "changed": {}, "runs": [],
        "new": {"links": [], "documents": [], "records": [], "signals": [], "articles": []}})
    briefs = [{"title": entry(key)["title"], "url": entry(key)["url"], "publisher": host(entry(key)), "company_ids": ["fe"], "company_id": "fe",
               "company_name": "FE CREDIT", "topic_id": "market", "topic_label": "Thị trường", "risk": False, "collected_at": NOW,
               "date": NOW[:10], "time": NOW[11:16], "published": source(key)["published"], "kind": "article", "more_sources": []}
              for key in keys]
    dash["news"].update(articles=articles, briefs=briefs, reports=[], mentions={"fe": total}, archive=[], entity_names={"fe": "FE CREDIT"},
                        edition={"date": NOW[:10], "number": 1, "updated_at": NOW, "articles_today": total, "articles_total": total, "reports_total": 0})
    return {key: data[key] for key in ("schema_version", "companies")} | {
        "batch": {"id": "fe-insight-2026-12-17", "completed_at": NOW}, "observations": [], "empty_cells": [], "insights": [],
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
        ("tiêu đề gốc của nơi đăng, chưa được đọc nội dung", "tiêu đề theo nguồn hoặc theo danh sách được cung cấp")])
    page = (SITE / "market-intelligence.html").read_text(encoding="utf-8")
    safe = lambda text: text.replace("</script", "<\\/script")
    logos = {logo.stem: f"data:{mimetypes.guess_type(logo.name)[0]};base64," + base64.b64encode(logo.read_bytes()).decode()
             for logo in (SITE / "logos").iterdir()}
    page = replace(page, [
        ('<script src="./market-intelligence.js" defer></script>', ""),
        ('<script src="./market-demo-config.js"></script>', "<script>" + safe((SITE / "market-demo-config.js").read_text(encoding="utf-8")) + "</script>"),
        ('<script src="./data/latest.js"></script>', "<script>window.MI_DATA = " + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + ";</script>"),
        ("</body>", "<script>window.MI_LOGO_FILES = " + json.dumps(logos) + ";\n" + safe(script) + "</script>\n</body>")])
    out = OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(out, f"{out.stat().st_size // 1024} KB", "articles", len(STORIES), "points", len(data["dashboard"]["signals"]))


main()
