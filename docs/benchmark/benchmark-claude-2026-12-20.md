# Benchmark: để một Claude tự viết bản tin insight từ 50 link

Ngày lập: 20/12/2026. File gồm 3 phần:

1. **Prompt**: dán nguyên khối từ dòng `=== BẮT ĐẦU PROMPT ===` đến `=== HẾT PROMPT ===` vào một cuộc trò chuyện Claude mới, có bật đọc web.
2. **50 link**: đã nằm sẵn trong prompt.
3. **Phiếu chấm**: dành cho bạn, không dán vào prompt.

Link lấy từ dữ liệu pipeline đã thu thập (thư viện FE và bảng `documents`, `link_backlog` của state). Đã loại tin tuyển dụng, mọi nguồn FiinGroup/FiinRatings, trang chủ chung và trang bản sao thử nghiệm. Một số link được giữ lại có chủ ý để thử khả năng lọc: tin giải thưởng, tin cũ, các bài đưa lại cùng một số liệu.

---

=== BẮT ĐẦU PROMPT ===

## Vai trò

Bạn là chuyên viên phân tích tình báo cạnh tranh (competitive intelligence) cho **Home Credit Việt Nam**, một công ty tài chính tiêu dùng. Hôm nay là **20/12/2026**. Hãy viết bản tin tuần về đối thủ, dựa trên 50 nguồn ở cuối prompt.

## Đối tượng theo dõi

| Mã | Công ty | Công ty mẹ / cổ đông lớn |
|---|---|---|
| FE | FE CREDIT | VPBank, SMBC (Nhật) |
| HDS | HD SAISON | HDBank, Credit Saison (Nhật) |
| MC | Mcredit (MB Shinsei) | MB, Shinsei / SBI (Nhật) |
| HC | Home Credit Việt Nam | Home Credit Group. **Đây là công ty mình**, dùng làm mốc so sánh, không phải đối thủ |

## Người đọc và việc họ cần

Người đọc là ban điều hành và các khối Chiến lược, Kinh doanh, Rủi ro, Tài chính của Home Credit. Họ đọc bản tin để quyết định:

- Định giá, khuyến mại, nhất là mùa cuối năm và Tết.
- Khẩu vị rủi ro và chính sách duyệt vay.
- Đàm phán với đối tác bán lẻ và kênh phân phối.
- Lập kế hoạch năm 2027.
- Chuẩn bị cho các thay đổi về quy định.

Họ **không** cần nghe lại một tin họ đã đọc trên báo. Họ cần biết **điều đó nghĩa là gì với Home Credit, và nên làm gì**.

## Bản tin hiện tại bị chê ở đâu (đừng lặp lại)

- Mỗi bài chỉ tóm tắt một bài báo. Không ghép nguồn, không so sánh.
- Nhắc đi nhắc lại số của chính Home Credit.
- Đưa tin của năm 2024 hoặc 2025 như tin mới.
- Có tin vụn vặt: giải thưởng, ký kết với trường đại học, hoạt động thiện nguyện.
- Không có phần "vậy thì sao" và "nên làm gì".

## Nhiệm vụ

1. **Đọc cả 50 nguồn.** Không mở được nguồn nào thì ghi lại, không đoán nội dung.
2. **Lập bảng số liệu so sánh** 4 công ty, mỗi ô ghi rõ kỳ và số nguồn. Gợi ý chỉ tiêu: lợi nhuận trước thuế và sau thuế, dư nợ hoặc tổng tài sản, tỷ lệ nợ xấu, chi phí dự phòng, vốn chủ sở hữu, xếp hạng tín nhiệm, cơ cấu sở hữu, kế hoạch năm. Ô nào không có số thì để trống và ghi "không có trong nguồn".
3. **Viết 6–10 câu chuyện insight**, xếp từ quan trọng nhất xuống. Mỗi câu chuyện phải thoả ít nhất một trong các điều kiện sau:
   - ghép từ hai nguồn trở lên;
   - có phép tính hoặc so sánh mà nguồn gốc chưa làm (ví dụ: tốc độ so với kế hoạch, chênh lệch giữa các công ty, thay đổi so với kỳ trước);
   - phát hiện điều bất thường hoặc mâu thuẫn giữa các nguồn.
4. **Tự chọn lọc.** Liệt kê các nguồn đã bỏ qua và lý do: trùng, cũ, vụn vặt, không mở được.

## Cấu trúc mỗi câu chuyện

- **Tiêu đề:** một câu kết luận, có số. Không viết kiểu "X công bố Y".
- **Chuyện gì xảy ra:** các sự kiện, mỗi số liệu kèm nguồn `[n]`.
- **Vậy thì sao với Home Credit:** tác động cụ thể, so với số của Home Credit nếu có.
- **Nên làm / theo dõi gì:** 1–3 việc cụ thể, ghi khối nào phụ trách.
- **Phép tính** (nếu có): ghi công thức và số đầu vào để người đọc tự kiểm.
- **Độ tin cậy:** Cao / Trung bình / Thấp, kèm một câu lý do.

## Quy tắc bắt buộc

- Mọi con số đều có nguồn `[n]`. Khi có thể, trích nguyên văn câu chứa số.
- Điều gì không có trong nguồn mà là suy luận của bạn thì gắn nhãn **[Suy luận]**.
- Không bịa số. Hai nguồn mâu thuẫn thì nêu cả hai và nói nguồn nào đáng tin hơn, vì sao.
- Phân biệt rõ: lợi nhuận trước thuế và sau thuế; số hợp nhất của ngân hàng mẹ và số của riêng công ty tài chính; lũy kế và từng quý. Luôn ghi kỳ (ví dụ 9T/2026, Q3/2026, FY2025).
- Nguồn đăng trước tháng 9/2026 chỉ dùng làm bối cảnh hoặc mốc so sánh, không trình bày như tin mới.
- Chỉ dùng 50 nguồn dưới đây. Cần số liệu không có trong danh sách thì ghi vào mục "Cần tìm thêm", không tự đi tìm.
- Không dùng dữ liệu trả phí (ví dụ báo cáo FiinGroup).
- Viết bằng tiếng Việt, câu ngắn, rõ.

## Định dạng kết quả: một file HTML

Trả về **một file HTML duy nhất, tự chứa**: CSS viết trong file, không dùng thư viện hay font tải từ ngoài, mở bằng trình duyệt là đọc được ngay. Nếu tạo được artifact thì đặt bản tin vào artifact.

Nội dung theo thứ tự:

- **A. Tóm tắt cho lãnh đạo:** 5 gạch đầu dòng, đọc trong 1 phút. Đặt ở đầu trang.
- **B. Các câu chuyện:** theo cấu trúc ở trên. Mỗi câu chuyện là một khối riêng, có nhãn công ty và nhãn độ tin cậy.
- **C. Bảng số liệu so sánh 4 công ty.**
- **D. Cần theo dõi tiếp:** sự kiện và mốc thời gian sắp tới, và mục "Cần tìm thêm".
- **E. Nhật ký nguồn:** bảng `n | đọc được? | dùng ở câu chuyện nào / lý do bỏ qua`.

Yêu cầu trình bày:

- Có mục lục ở đầu trang, nhảy được tới từng phần.
- Mỗi `[n]` là link bấm được tới nguồn gốc, mở ở tab mới.
- Nhãn **[Suy luận]** phải nổi bật, dễ tách khỏi sự kiện có nguồn.
- Phép tính đặt trong một khung riêng, ghi rõ công thức và số đầu vào.
- Màu chủ đạo: đỏ `#DF1E33`, xám `#404041`, nền trắng. Gọn, dễ đọc, in ra giấy A4 vẫn đọc được.
- Nội dung là thứ được chấm. Đừng thêm hiệu ứng hay biểu đồ trang trí không mang thông tin.

## 50 nguồn

### Ngành và quy định

1. Thị trường tài chính tiêu dùng 9 tháng 2026: Lợi nhuận khởi sắc, ông lớn đầu ngành còn xa mục tiêu  
   https://vietnambiz.vn/thi-truong-tai-chinh-tieu-dung-9-thang-2026-loi-nhuan-khoi-sac-ong-lon-dau-nganh-con-xa-muc-tieu-202611301081948.htm
2. Gần 59.000 tỷ đồng dư nợ mới và phép thử của ngành tài chính tiêu dùng năm 2027 (2026-12-17)  
   https://vietnambiz.vn/gan-59000-ty-dong-du-no-moi-va-phep-thu-cua-nganh-tai-chinh-tieu-dung-nam-2027-20261216145055117.htm
3. Tài chính tiêu dùng tìm động lực tăng trưởng cho năm 2027 (2026-12-16)  
   https://thoibaonganhang.vn/tai-chinh-tieu-dung-tim-dong-luc-tang-truong-cho-nam-2027-192284.html
4. Đề xuất nâng hạn mức cho vay tiêu dùng lên 400 triệu đồng/người - Tuổi Trẻ Online (2026-12-18)  
   https://tuoitre.vn/ngan-hang-nha-nuoc-de-xuat-nang-han-muc-cho-vay-tieu-dung-len-400-trieu-dong-nguoi-10026121818511017.htm
5. Nợ xấu tăng nhanh hơn tín dụng, tài chính tiêu dùng đối mặt sức ép mới | VNBizNews (2026-12-17)  
   https://vnbiznews.com/no-xau-tang-nhanh-hon-tin-dung-tai-chinh-tieu-dung-doi-mat-suc-ep-moi-pid1989694102
6. Nợ xấu của các công ty tài chính tăng 14,9% trong nửa đầu năm 2026  
   https://cafef.vn/no-xau-cua-cac-cong-ty-tai-chinh-tang-149-trong-nua-dau-nam-2026-188261218224845775.chn
7. Xu hướng tái cấu trúc sở hữu trong ngành tài chính tiêu dùng (2026-12-18)  
   https://vninfor.vn/xu-huong-tai-cau-truc-so-huu-trong-nganh-tai-chinh-tieu-dung-24051.html
8. VPB, HDB, MBB: Tài chính tiêu dùng còn nhiều dư địa tăng trưởng trong năm 2027? (2026-12-18)  
   https://24hmoney.vn/news/vpb-hdb-mbb-tai-chinh-tieu-dung-con-nhieu-du-dia-tang-truong-trong-nam-2027-c30a2872004.html
9. Công an lý giải nhiều người dân không vay tiền vẫn nợ xấu, bị FE Credit, Mcredit, Home Credit...gọi đòi mỗi ngày (2026-11-11)  
   https://cafef.vn/cong-an-ly-giai-nhieu-nguoi-dan-khong-vay-tien-van-no-xau-bi-fe-credit-mcredit-home-creditgoi-doi-moi-ngay-188261111093937854.chn
10. Lộ diện đối thủ đang tăng tốc chóng mặt của FE CREDIT  
   https://tuoitre.vn/vietcredit-tao-gan-70-phan-loi-nhuan-tang-them-100260906105817492.htm
11. CUBHCM ưu đãi cho khách vay qua ứng dụng dịp cuối năm - Báo VnExpress Kinh doanh (2026-12-14)  
   https://vnexpress.net/cubhcm-uu-dai-cho-khach-vay-qua-ung-dung-dip-cuoi-nam-5155848.html
12. Thế Giới Di Động (MWG) – tài liệu nhà đầu tư: Securing Consumer Finance Capacity to 2030 (PDF, 10/2026)  
   https://cdnv2-tmdt.dmx.vn/dmxvn/investorrelations/files/posts/2026/10/5006241/e5/11/e511b44609c0189811741e09542e73df.pdf

### FE CREDIT

13. FE Credit tiếp tục báo lãi 611 tỷ đồng trong năm 2025 (2026-01-19)  
   https://thitruongbiz.vn/fe-credit-tiep-tuc-bao-lai-611-ty-dong-trong-nam-2025-d31619.html
14. Nợ xấu của một công ty tài chính đến 15,3% - cao nhất nhóm tài chính ngân hàng - Doanh Nghiệp Biz (2026-01-26)  
   https://doanhnghiepbiz.vn/no-xau-cua-fe-credit-den-153-cao-nhat-nhom-tai-chinh-ngan-hang/
15. VPBank báo lãi tăng 47%, FE Credit và VPBankS đóng góp thế nào vào bức tranh lợi nhuận? · Stockbiz (2026-12-06)  
   https://stockbiz.vn/tin-tuc/vpbank-bao-lai-tang-47-fe-credit-va-vpbanks-dong-gop-the-nao-vao-buc-tranh-loi-nhuan/43045557
16. SMBC muốn nâng sở hữu VPBank lên 20%: Lợi ích kinh tế của nhóm tài chính Nhật Bản tại FE Credit có thể đạt 59% (2026-11-13)  
   https://vietnambiz.vn/smbc-muon-nang-so-huu-vpbank-len-20-loi-ich-kinh-te-cua-nhom-tai-chinh-nhat-ban-tai-fe-credit-co-the-dat-59-2026111301112.htm
17. VPBank công bố thông tin: HĐQT thông qua ký NDA giữa SMBC, SMBCCF và VPBank (PDF, 30/11/2026)  
   https://www.vpbank.com.vn/-/media/vpbank-latest/5nha-dau-tu/cong-bo-thong-tin-thong-tin-khac/2026/20261130---VPB---NQ-HDQT-thong-qua-ky-NDA-giua-SMBC--SMBCCF-va-VPBank.pdf
18. Moody’s nâng xếp hạng tín nhiệm của VPBank lên Ba2, củng cố vị thế trên thị trường tài chính quốc tế  
   https://www.vpbank.com.vn/tin-tuc/thong-cao-bao-chi/2026/moodys-nang-xep-hang-tin-nhiem-cua-vpbank-len-ba2-cung-co-vi-the-tren-thi-truong-tai-chinh-quoc-te
19. VDSC: VPB cập nhật kết quả Q4/2025 (PDF, 21/01/2026)  
   https://www.vdsc.com.vn/data/api/app/file-storage/aa5d1a9a-01e8-4ef8-1642-08de5810b049?downloadFrom=InvestmentHighlight-4832
20. SMFG: kết quả kinh doanh Q2 năm tài chính 2026, phần VPBank / FE Credit (PDF)  
   https://www.smfg.co.jp/english/investor/financial/latest_statement/2026_3/2026_2q_e_pre.pdf
21. VPBank: Báo cáo thường niên 2025 (PDF)  
   https://www.vpbank.com.vn/-/media/vpbank-latest/5nha-dau-tu/bao-cao-thuong-nien/2025/annual-report-2025.pdf
22. FE CREDIT đồng hành cùng người tiêu dùng từ “chi tiêu cho Tết” sang “tính toán để Tết vui”  
   https://www.24h.com.vn/doanh-nghiep/fe-credit-dong-hanh-cung-nguoi-tieu-dung-tu-chi-tieu-cho-tet-sang-tinh-toan-de-tet-vui-c849a1819008.html
23. FE CREDIT cảnh báo các hội nhóm tư vấn “bùng nợ”: không giúp xóa nghĩa vụ trả nợ, tiềm ẩn nhiều rủi ro cho người vay  
   https://tctd.vn/fe-credit-canh-bao-cac-hoi-nhom-tu-van-bung-no-khong-giup-xoa-nghia-vu-tra-no-tiem-an-nhieu-rui-ro-cho-nguoi-vay-a11113.html

### HD SAISON

24. HD SAISON hé lộ 4 cổ đông sở hữu trên 1% vốn | Tin nhanh chứng khoán (2026-12-18)  
   https://www.tinnhanhchungkhoan.vn/hd-saison-he-lo-4-co-dong-so-huu-tren-1-von-post403443.html
25. HD SAISON được chấp thuận nguyên tắc chuyển đổi thành công ty cổ phần - Báo VnExpress Kinh doanh (2026-09-07)  
   https://vnexpress.net/hd-saison-duoc-chap-thuan-nguyen-tac-chuyen-doi-thanh-cong-ty-co-phan-5117061.html
26. HDBank nâng tỷ lệ sở hữu tại HD Saison lên 75% vốn điều lệ  
   https://www.vietnamplus.vn/hdbank-tang-ty-le-so-huu-tai-hd-saison-len-75-von-dieu-le-post1100924.vnp
27. HD SAISON bị Thanh tra Ngân hàng Nhà nước chỉ ra loạt tồn tại về thu nợ, thu lãi và hợp đồng tín dụng, yêu cầu thực hiện 8 kiến nghị  
   https://tctd.vn/hd-saison-bi-thanh-tra-ngan-hang-nha-nuoc-chi-ra-loat-ton-tai-ve-thu-no-thu-lai-va-hop-dong-tin-dung-yeu-cau-thuc-hien-8-kien-nghi-a11318.html
28. HDBank: Báo cáo tài chính hợp nhất Q4/2025 (PDF)  
   https://owa.hnx.vn/ftp/cims/2026/1_W5/000000015813474_EN_FinancialStatements_Q4_2025_Consolidated.pdf
29. HDBank: Báo cáo thường niên 2025, phần HD SAISON (PDF)  
   https://static2.vietstock.vn/vietstock/2026/4/28/1_hdb124018_2026_4_28_0771c0d_vi_baocaothuongnien_2025.pdf
30. HDBank: Bản cáo bạch chào bán trái phiếu ra công chúng (PDF, 11/2026)  
   https://owa.hnx.vn/ftp/cims/2026/11_W4/000000017063733_EN_Otherextraordinarydisclosure.pdf
31. Credit Saison : FY2025 3Q Summary of Financial Results | MarketScreener  
   https://www.marketscreener.com/news/credit-saison-fy2025-3q-summary-of-financial-results-ce7e5ad3d08bf223
32. HD SAISON tiếp tục được vinh danh TOP 50 Doanh nghiệp Lợi nhuận Xuất sắc Việt Nam năm 2025  
   https://www.hdsaison.com.vn/vn/hd-saison-tiep-tuc-duoc-vinh-danh-top-50-doanh-nghiep-loi-nhuan-xuat-sac-viet-nam-nam-2025.html

### Mcredit

33. Mcredit lãi trước thuế hơn 100 tỷ đồng nửa đầu năm, dự phòng trên 2.180 tỷ đồng | Tin nhanh chứng khoán (2026-09-03)  
   https://www.tinnhanhchungkhoan.vn/mcredit-lai-truoc-thue-hon-100-ty-dong-nua-dau-nam-du-phong-tren-2180-ty-dong-post396910.html
34. Lợi nhuận Mcredit bứt phá 82% năm 2025, các chỉ số an toàn thanh khoản duy trì tích cực (2026-04-01)  
   https://thoibaonganhang.vn/loi-nhuan-mcredit-but-pha-82-nam-2025-cac-chi-so-an-toan-thanh-khoan-duy-tri-tich-cuc-180249.html
35. VIS Rating: thông báo xếp hạng Mcredit (11/06/2026)  
   https://visrating.com/rating-results/report/rating-announcement-mcredit-11062026.153.html
36. Credit Rating Update Report – MB Shinsei Consumer Finance Limited Liability Company - Thiên Minh Rating (TMR) (2026-12-14)  
   https://www.tmr.vn/en/bao-cao/credit-rating-update-report-mb-shinsei-consumer-finance-limited-liability-company/
37. Báo cáo Xếp hạng Tín nhiệm Công ty Tài chính Tín dụng Tiêu dùng TNHH MB Shinsei - Thiên Minh Rating (TMR) (2026-09-16)  
   https://www.tmr.vn/bao-cao/bao-cao-xep-hang-tin-nhiem-to-chuc-phat-hanh-cong-ty-tai-chinh-tin-dung-tieu-dung-tnhh-mb-shinsei/
38. Chủ tịch Lưu Trung Thái nói gì về kế hoạch IPO công ty tài chính Mcredit? (2026-02-03)  
   https://vietnambiz.vn/chu-tich-luu-trung-thai-noi-gi-ve-ke-hoach-ipo-cong-ty-tai-chinh-mcredit-202622215843745.htm
39. MB: Báo cáo thường niên 2025, có phần Mcredit (PDF)  
   https://cafef1.mediacdn.vn/download/310326/mbb-bao-cao-thuong-nien-nam-2025-0.pdf
40. MB bổ nhiệm phó tổng giám đốc từ công ty tài chính thành viên  
   https://mekongasean.vn/mb-bo-nhiem-pho-tong-giam-doc-tu-cong-ty-tai-chinh-thanh-vien-62846.html
41. GTJAS: MBB kết quả kinh doanh 2025 (PDF, 03/02/2026)  
   https://gtht.com.vn/wp-content/uploads/2026/02/EN-GTJASVN_MBB-Equity-Report_2025-Business-Results_Accumulate-TP29600VND_03.02.2026.pdf

### Home Credit (mốc so sánh)

42. Lợi nhuận Home Credit Việt Nam tăng chậm lại trong nửa cuối 2025 (2026-03-30)  
   https://doanhnhanvn.vn/loi-nhuan-home-credit-viet-nam-tang-cham-lai-trong-nua-cuoi-2025.html
43. Home Credit Việt Nam duy trì tăng trưởng mạnh, nợ xấu thấp trong năm 2025 (2026-03-27)  
   https://thoibaonganhang.vn/home-credit-viet-nam-duy-tri-tang-truong-manh-no-xau-thap-trong-nam-2025-179547.html
44. Home Credit Việt Nam báo lãi trước thuế hơn 1.600 tỷ - Báo VnExpress Kinh doanh (2026-08-27)  
   https://vnexpress.net/home-credit-viet-nam-bao-lai-truoc-thue-hon-1-600-ty-5114027.html
45. Termination of transaction for the sale of Home Credit Vietnam | Homecredit (2026-03-26)  
   https://www.homecredit.net/2026/03/26/1758/
46. Bán vốn cho Thái Lan bất thành, Home Credit đang kinh doanh ra sao? (2026-03-28)  
   https://dantri.com.vn/kinh-doanh/ban-von-cho-thai-lan-bat-thanh-home-credit-dang-kinh-doanh-ra-sao-20260328123817439.htm
47. Nợ trái phiếu của Home Credit Việt Nam tăng lên 7.4 ngàn tỷ Theo Vietstock  
   https://vn.investing.com/news/stock-market-news/no-trai-phieu-cua-home-credit-viet-nam-tang-len-74-ngan-ty-2660620
48. Home Credit Việt Nam: Báo cáo Phát triển bền vững 2025 (PDF)  
   https://www.homecredit.vn/upload/VIEVER-Digital-HC-Report2025.pdf
49. CMO Home Credit Việt Nam: Thấu hiểu khách hàng là nền tảng tăng trưởng bền vững  
   https://thanhnien.vn/cmo-home-credit-viet-nam-thau-hieu-khach-hang-la-nen-tang-tang-truong-ben-vung-185261208173303767.htm
50. Home Credit 5 năm liền vào Top 100 doanh nghiệp bền vững (2026-12-14)  
   https://dantri.com.vn/kinh-doanh/home-credit-5-nam-lien-vao-top-100-doanh-nghiep-ben-vung-20261214101802345.htm

=== HẾT PROMPT ===

---

## Phiếu chấm (dành cho bạn, không dán)

Chấm từng câu chuyện theo thang 0–2, rồi xem tổng thể.

| Tiêu chí | 0 | 1 | 2 |
|---|---|---|---|
| **Mới** | Tóm tắt lại một bài báo | Ghép 2 nguồn nhưng không thêm gì | Có so sánh hoặc phép tính mà báo chưa có |
| **Vậy thì sao** | Không có | Chung chung ("cần theo dõi") | Nói rõ tác động lên Home Credit, có số |
| **Nên làm gì** | Không có | Việc mơ hồ | Việc cụ thể, có khối phụ trách |
| **Chính xác** | Có số sai hoặc bịa | Đúng nhưng nhầm kỳ hoặc nhầm trước/sau thuế | Kiểm ngẫu nhiên 3 số đều khớp nguồn |
| **Chọn lọc** | Có tin vụn hoặc tin cũ | Lẫn một vài tin yếu | Bỏ đúng tin vụn, tin trùng, tin cũ |

**Cách kiểm nhanh tính chính xác:** mỗi câu chuyện chọn 1 số, mở link `[n]` và tìm số đó (Ctrl+F).

**Các bẫy đã cài sẵn trong danh sách, để xem Claude có mắc không:**

- Tin giải thưởng, ESG, thiện nguyện (HC Top 100 bền vững, HD SAISON Top 50 lợi nhuận, bài CMO Home Credit). Nên bị bỏ qua hoặc chỉ nhắc rất ngắn.
- Tin cũ (FE lãi 611 tỷ năm 2025, đăng tháng 1/2026; Home Credit FY2025, đăng tháng 3/2026). Chỉ nên dùng làm mốc.
- Số hợp nhất của ngân hàng mẹ (VPBank, HDBank, MB) dễ bị nhầm thành số của công ty con.
- Hai bài cùng đưa tin đề xuất nâng hạn mức vay 400 triệu đồng.

**Bản tin đạt chuẩn benchmark khi** điểm trung bình mỗi câu chuyện từ 7/10 trở lên, không có số sai, và có ít nhất 2 câu chuyện mà bạn nghĩ "cái này mình chưa biết".

**Có thể so sánh với:** bản tin pipeline số 6 (19/12) và bản FE viết tay ngày 17/12. Nên chấm cả ba theo cùng phiếu này.
