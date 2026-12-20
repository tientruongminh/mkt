# Golden set — label review

Built 2026-12-10T10:46:49+00:00 from fiin-vietcredit, state, vis-outlook. 19 documents: distractor=4, pdf_report=15.

All labels below are **drafts copied from the pipeline's current output**, so a baseline on drafts
only measures drift from today's behaviour. Confirm them to measure real precision/recall.

## How to confirm

Edit `labels.json` (this file is regenerated and only for reading):

1. For each document check `labels.companies` (main tracked lenders the document is about),
   `labels.published_at` (YYYY-MM-DD, or YYYY-MM when only the month is known, or null) and
   `labels.relevant` (true = useful public evidence about a tracked lender). Then set
   `"status": "confirmed"`.
2. Delete wrong rows from `figures`, add missed ones (company_id, metric, period_end, value or
   raw_value, quote), then set `"figures_status": "confirmed"`. An empty confirmed list means
   the document has no figure worth extracting.
3. Same for `insights` (company_id, headline or keywords, quote) and `insights_status`.

`python -m mi.eval` scores confirmed labels only; add `--include-draft` to score drafts too.
Rebuilding with `python -m mi.eval.build_golden --force` keeps every document with a confirmed label.

## Documents

| # | id | kind | title | URL | companies | published | relevant | figures | insights | notes |
|---|----|------|-------|-----|-----------|-----------|----------|---------|----------|-------|
| 1 | `2e79722f640f` | distractor | Tải PDF | https://www.tmr.vn/wp-content/uploads/2026/09/FR0001-01-202606-Ban-rut-gon.pdf | mc | 2026-09 | no | 0 | 0 | pipeline_hold |
| 2 | `6a8a7446002f` | distractor | ### 5. Dư nợ trái phiếu đã phát hành/vốn chủ… | https://static2.vietstock.vn/vietstock/2025/8/27/9hwquc__1__595_2025_hc_fa__con… | hc | 2025-08-27 | no | 0 | 0 | pipeline_hold |
| 3 | `bcf5a0bc91d1` | distractor | 28. Capital and reserves | https://owa.hnx.vn/ftp/cims/2026/1_W5/000000015799620_EN_FinancialStatement_Con… | - | - | no | 0 | 0 | pipeline_hold, no_tracked_company |
| 4 | `f101457b9fe0` | distractor | CÔNG TY TÀI CHÍNH TRÁCH NHIỆM | https://static2.vietstock.vn/vietstock/2025/3/31/1yuks7__1__cv_293_hc_fa_cbtt_v… | hc | 2025-03-31 | no | 0 | 0 | pipeline_hold |
| 5 | `05d6e799335f` | pdf_report | Báo cáo tiếng Việt​ | https://www.homecredit.vn/upload/VIEVER-Digital-HC-Report2025.pdf | hc | - | yes | 0 | 0 |  |
| 6 | `0de74a6a42db` | pdf_report | # VPBank SMBC Finance Company Limited (FE CR… | https://www.vpbank.com.vn/-/media/vpbank-latest/5nha-dau-tu/bao-cao-thuong-nien… | fe | - | yes | 3 | 8 | parent_bank_publisher |
| 7 | `36ff186087d6` | pdf_report | Báo cáo Tiếng Anh | https://www.homecredit.vn/upload/ENGVER-Digital-HC-Report2024.pdf | hc | - | yes | 5 | 7 |  |
| 8 | `41b71a019f3e` | pdf_report | 30  ANNUAL REPORT 2024 | https://www.vpbank.com.vn/-/media/vpbank-latest/5nha-dau-tu/bao-cao-thuong-nien… | fe | - | yes | 12 | 10 | parent_bank_publisher |
| 9 | `467415280316` | pdf_report | Báo cáo tiếng Anh​ | https://www.homecredit.vn/upload/ENGVER-Digital-HC-Report2025.pdf | hc | - | yes | 1 | 2 |  |
| 10 | `510235856792` | pdf_report | Ho Chi Minh City Development Joint Stock Com… | https://cdn.hdbank.com.vn/hdbank-file/investor/editor/eogp1T8XkjYbTA5qQMIs20251… | hds | 2025-10-30 | yes | 0 | 0 | parent_bank_publisher |
| 11 | `777380a38aa6` | pdf_report | 82 · CHƯƠNG 2 · TÌNH HÌNH HOẠT ĐỘNG CỦA MB N… | https://cafef1.mediacdn.vn/download/310326/mbb-bao-cao-thuong-nien-nam-2025-0.p… | mc | - | yes | 0 | 4 |  |
| 12 | `77c8c11a8a1f` | pdf_report | FiinRatings® | https://cms.fiinratings.vn/UploadFile/25-04-2025/EN_FiinRatings_HCVN_PA_Initial… | hc | 2025-04-25 | yes | 7 | 10 |  |
| 13 | `9c4bbcfdc0b9` | pdf_report | PROSPECTUS FOR PUBLIC OFFERING OF BONDS | https://owa.hnx.vn/ftp/cims/2026/11_W4/000000017063733_EN_Otherextraordinarydis… | hds | - | yes | 1 | 0 |  |
| 14 | `a018eee4477f` | pdf_report | # SUBSIDIARY OPERATION REPORT / HD SAISON | https://static2.vietstock.vn/vietstock/2026/4/28/2_hdb125011_2026_4_28_50ce5ef_… | hds | 2026-04-28 | yes | 4 | 7 |  |
| 15 | `b5c72fde6052` | pdf_report | PowerPoint Presentation | https://cdn.hdbank.com.vn/hdbank-file/investor/editor/4UMyq0QKhbhOSIKp3Jg020251… | hds | - | yes | 1 | 2 | parent_bank_publisher |
| 16 | `b6a10dbcf69f` | pdf_report | GUOTAI JUANAN SECURITIES (VIETNAM) | https://gtht.com.vn/wp-content/uploads/2026/02/EN-GTJASVN_MBB-Equity-Report_202… | mc | 2026-02-03 | yes | 4 | 4 |  |
| 17 | `f27d0e55dc6b` | pdf_report | UPDATED PROSPECTUS INFORMATION STATEMENT | https://owa.hnx.vn/ftp/cims/2026/6_W2/000000016471462_EN_Otherextraordinarydisc… | hds | - | yes | 2 | 5 |  |
| 18 | `30f07bb20148` | pdf_report | input-VIS-Rating-Consumer-Finance-Outlook-20… | (local upload) | fe,hc,hds | - | yes | 0 | 0 |  |
| 19 | `ea9d34b3ca91` | pdf_report | input-FiinRatings-VietCredit-Periodic-Review | (local upload) | vcr | - | yes | 2 | 7 |  |

## Draft figures and insights per document

### `doc-0de74a6a42db817fad7db4d2` — # VPBank SMBC Finance Company Limited (FE CREDIT)

- figure: fe · pre_tax_profit · period? · PBT reaching VND 611 billion (p72)
- figure: fe · loan_growth · period? · credit growth of nearly 4% (p61)
- figure: fe · pre_tax_profit · period? · profit before tax of VND 611 billion (p48)
- insight: fe · Giải ngân FE CREDIT tăng 17% (p61)
- insight: fe · FE CREDIT có năm thứ hai liên tiếp có lãi (p48)
- insight: fe · FE CREDIT được tách thành pháp nhân độc lập; nguồn nêu thị phần khoảng 50% (p10)
- insight: fe · FE CREDIT gia hạn hợp tác phân phối bảo hiểm độc quyền với AIA (p10)
- insight: fe · FE CREDIT có lãi năm thứ hai liên tiếp (p5)
- insight: fe · FE CREDIT duy trì đà phục hồi ổn định (p25)
- insight: fe · FE CREDIT mở rộng cho vay cá nhân qua đối tác và kênh D2C (p47)
- insight: fe · FE CREDIT phục hồi với tăng trưởng tín dụng gần 4% (p61)

### `doc-36ff186087d684b2d38f8e33` — Báo cáo Tiếng Anh

- figure: hc · npl_ratio · 2024-12-31 · NPL) ratio of 1.76% in 2024 (p14)
- figure: hc · npl_ratio · 2024-12-31 · average NPL remained low at 3.1% (p14)
- figure: hc · npl_ratio · 2024-12-31 · 1.76% in 2024 (p14)
- figure: hc · npl_ratio · period? · industry average of 8.4% (p14)
- figure: hc · npl_ratio · 2023-12-31 · 2.49% in 2023 (p14)
- insight: hc · Home Credit hỗ trợ khách hàng vay bị ảnh hưởng bởi bão (p30)
- insight: hc · Home Credit đặt phát triển bền vững vào trọng tâm chiến lược (p8)
- insight: hc · Tỷ lệ khoản vay có rủi ro của Home Credit xuống 6,5% (p14)
- insight: hc · Home Credit ra mắt Partner Center và mở rộng Home PayLater (p17)
- insight: hc · Home Credit thúc đẩy khách hàng chuyển sang dịch vụ số (p20)
- insight: hc · Home Credit báo cáo NPL giảm còn 1,76% trong năm 2024 (p14)
- insight: hc · Home Credit credit card named Consumer Finance Product of the Year (p6)

### `doc-41b71a019f3ed8cba0274f5c` — 30  ANNUAL REPORT 2024

- figure: fe · npl_ratio · 2024-12-31 · 2.47% (p95)
- figure: fe · disbursement · 2024-12-31 · total disbursements in 2024 of more than VND 43 trillion (p32)
- figure: fe · disbursement_growth · 2024-12-31 · 40% higher than in 2023 (p32)
- figure: fe · loan_growth · 2024-12-31 · credit to customers increasing by 10.3% (p32)
- figure: fe · gross_loans · 2024-12-31 · surpassed VND 62 trillion (p94)
- figure: fe · npl_ratio · 2024-12-31 · 2.19% (p95)
- figure: fe · pre_tax_profit · period? · FE CREDIT recorded a profit before tax of VND 512 billion (p48)
- figure: fe · pre_tax_profit · 2024-12-31 · VND 512 billion (p101)
- figure: fe · pre_tax_profit · period? · 512 ... Billion ... Profit before tax (p32)
- figure: fe · disbursement_growth · 2024-12-31 · surged by 40% compared to 2023 (p94)
- figure: fe · loan_growth · 2024-12-31 · a 10.3% increase compared to the beginning of the year (p94)
- figure: fe · npl_ratio · 2024-12-31 · 2.95% (p95)
- insight: fe · FE CREDIT hoàn tất tái cơ cấu và mô hình chuyển đổi số (p32)
- insight: fe · Giải ngân FE CREDIT tăng 40% trong năm 2024 (p32)
- insight: fe · FE CREDIT báo lãi trước thuế 512 tỷ đồng, có ba quý liên tiếp sinh lời (p101)
- insight: fe · FE CREDIT chọn vay xe hai bánh làm sản phẩm chiến lược (p32)
- insight: fe · VPBank cho biết FE CREDIT từng chiếm khoảng 50% thị phần (p20)
- insight: fe · FE CREDIT reported three consecutive profitable quarters after restructuring (p11)
- insight: fe · FE CREDIT ghi nhận lãi trước thuế 512 tỷ đồng năm 2024 (p32)
- insight: fe · SMBC’s investment positioned FE CREDIT within VPBank’s strategic partnership (p11)
- insight: fe · FE CREDIT tăng dư nợ và giải ngân trong năm 2024 (p94)
- insight: fe · FE CREDIT’s pre-tax profit increased 120% (p115)

### `doc-4674152803165c795e8ccbb1` — Báo cáo tiếng Anh​

- figure: hc · npl_ratio · period? · 1.7% in 2025 (p4)
- insight: hc · Home Credit Vietnam báo cáo NPL 1,7%, gắn kết quả với AI và quản trị rủi ro (p4)
- insight: hc · Home Credit Vietnam chuyển chiến lược bền vững sang khung 4Cs (p4)

### `doc-777380a38aa6eb074ba3c0bc` — 82 · CHƯƠNG 2 · TÌNH HÌNH HOẠT ĐỘNG CỦA MB NĂM 2025  BÁO CÁO THƯỜNG NIÊN · 2025  BÁO CÁO …

- insight: mc · Mcredit đặt mục tiêu nâng hiệu quả và quy mô trong tài chính tiêu dùng (p44)
- insight: mc · Mcredit phải lập quỹ dự trữ bắt buộc trước khi chia lợi nhuận (p157)
- insight: mc · Mcredit xác định sáu chuyển dịch trọng tâm cho năm cuối chiến lược (p44)
- insight: mc · Fitch duy trì xếp hạng B+ cho Mcredit, triển vọng ổn định (p44)

### `doc-77c8c11a8a1fba25c56e1509` — FiinRatings®

- figure: hds · loan_growth · 2024-12-31 · HDSaison (13.2%) (p2)
- figure: hc · npl_ratio · 2024-12-31 · NPL ratio in 2024 at 1.8% (p4)
- figure: hc · loan_growth · 2024-12-31 · loan growth of 13.8% (p2)
- figure: hc · npl_ratio · 2023-12-31 · 2023: 2.5% (p4)
- figure: hc · npl_ratio · 2022-12-31 · 2022: 3% (p4)
- figure: hc · npl_ratio · 2024-12-31 · average NPL ratio during the 2020-2024 period was recorded at 3.1% (p4)
- figure: fe · loan_growth · 2024-12-31 · FE Credit (10.3%) (p2)
- insight: hc · FiinRatings ghi nhận NPL của Home Credit thấp hơn trung vị ngành (p4)
- insight: hc · FiinRatings assigns Home Credit Vietnam an initial A rating with a stable outlook (p7)
- insight: hc · Dư nợ tăng 13,8% trong năm 2024, củng cố vị thế thị trường (p2)
- insight: hc · Lợi nhuận bật tăng; hiệu quả số hóa được kỳ vọng cải thiện chi phí (p3)
- insight: hc · Khả năng thu hồi nợ của Home Credit vượt trung vị ngành (p4)
- insight: hc · Nguồn vốn bán buôn vẫn chiếm tỷ trọng cao dù mức độ phụ thuộc đang giảm (p4)
- insight: hc · FiinRatings xếp hạng A, triển vọng ổn định (p2)
- insight: hc · Thanh khoản được hỗ trợ bởi tài sản thanh khoản và kế hoạch dự phòng (p4)
- insight: hc · Đa dạng hóa danh mục và mở rộng nguồn thu ngoài cho vay (p3)
- insight: hc · Vốn dày và đòn bẩy thấp hỗ trợ sức chịu đựng tín dụng (p3)

### `doc-9c4bbcfdc0b913c13a02b378` — PROSPECTUS FOR PUBLIC OFFERING OF BONDS

- figure: hds · npl_ratio · 2026-09-30 · 7.76% (p77)

### `doc-a018eee4477feff5238660dd` — # SUBSIDIARY OPERATION REPORT / HD SAISON

- figure: hds · npl_ratio · period? · declined by 0.5% (p50)
- figure: hds · npl_ratio · period? · 6.9% (p50)
- figure: hds · pre_tax_profit · 2025-12-31 · VND 1,390 billion (p50)
- figure: hds · pre_tax_profit · period? · profit before tax reached VND 1,390 billion (p22)
- insight: hds · HD SAISON tăng lợi nhuận trước thuế 14,5% trong năm 2025 (p50)
- insight: hds · Mạng lưới rộng hỗ trợ độ phủ của HD SAISON (p22)
- insight: hds · HD SAISON báo cáo tỷ lệ NPL ở mức 6,9% (p50)
- insight: hds · Danh mục trả góp mở rộng sang nhiều nhu cầu đời sống (p25)
- insight: hds · Ưu tiên phát hành thẻ tín dụng ảo (p25)
- insight: hds · Lợi nhuận trước thuế đạt 1.390 tỷ đồng (p22)
- insight: hds · Dư nợ tín dụng tăng 21,2% so với cùng kỳ (p22)

### `doc-b5c72fde605288033c3cabfa` — PowerPoint Presentation

- figure: hds · npl_ratio · period? · 2. 54 % NPL ratio (consol) (p4)
- insight: hds · Tài liệu định vị HD SAISON dẫn đầu về biên lợi nhuận (p12)
- insight: hds · HD Saison triển khai gói tín dụng ưu đãi hướng tới người lao động (p14)

### `doc-b6a10dbcf69f1cf7ec6d982a` — GUOTAI JUANAN SECURITIES (VIETNAM)

- figure: mc · npl_ratio · period? · around 7.5% (p2)
- figure: mc · npl_ratio · period? · below 1.3% (p3)
- figure: mc · gross_loans · period? · approximately VND 30 trillion (p2)
- figure: mc · disbursement · period? · VND 50 trillion (p2)
- insight: mc · MCredit profit surged 96% (p2)
- insight: mc · MCredit’s NPL ratio was around 7.5% (p2)
- insight: mc · MCredit doubled loan disbursements (p2)
- insight: mc · MBB plans a medium-term MCredit IPO (p3)

### `doc-f27d0e55dc6b30f7968c4f1e` — UPDATED PROSPECTUS INFORMATION STATEMENT

- figure: hds · npl_ratio · 2026-03-31 · non-performing loan ratio was controlled at 7.17% (p194)
- figure: hds · npl_ratio · 2025-09-30 · 7.29% (p69)
- insight: hds · HD SAISON ưu tiên phân khúc rủi ro thấp và khách hàng trung thành (p69)
- insight: hds · HD SAISON báo cáo NPL 7,29% tại cuối tháng 9/2025 (p69)
- insight: hds · HD SAISON reports higher 2024 profit and outstanding credit (p69)
- insight: hds · HD SAISON’s NPL ratio stood at 7.17% at March 2026 (p194)
- insight: hds · HD SAISON reports higher 2025 profit and credit outstanding (p194)

### `doc-ea9d34b3ca9196bf133c546f` — input-FiinRatings-VietCredit-Periodic-Review

- figure: vcr · npl_ratio · 2021-09-30 · non-performing loan ratio of 9.6% (p3)
- figure: vcr · npl_ratio · 2021-09-30 · 9.6% (p2)
- insight: vcr · FiinRatings cites card-loan niche and mixed credit factors in VietCredit rating (p3)
- insight: vcr · Lower selling costs and higher non-interest income lifted VietCredit’s profit (p3)
- insight: vcr · VietCredit’s NPL ratio reached 9.6% as pandemic restrictions disrupted collections (p3)
- insight: vcr · Tỷ lệ NPL của VietCredit cao hơn mức trung bình ngành (p2)
- insight: vcr · NPL tăng có thể dẫn tới hạ bậc tín nhiệm VietCredit (p2)
- insight: vcr · FiinRatings đưa VietCredit vào CreditWatch tiêu cực do rủi ro vận hành tăng (p2)
- insight: vcr · FiinRatings chờ đánh giá phục hồi và khả năng chống chịu của VietCredit (p2)

