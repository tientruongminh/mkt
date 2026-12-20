# Kịch bản trình bày demo Market Intelligence

Khoảng 25 phút trình bày, cộng 5–10 phút hỏi đáp. Dựa trên hai trang `pipeline-ai.html` (kịch bản, số đánh giá, chi phí, next step) và `kien-truc-he-thong.html` (5 chặng, chốt an toàn, dữ liệu nằm ở đâu), cập nhật theo hệ thống đang chạy trên server edge01 ngày 14/12/2026.

Cách đọc file này:

- **[Màn hình]**: mở gì lên trước khi nói.
- **Nói**: đọc gần như nguyên văn, chỉnh lại theo giọng của bạn.
- **[Thao tác]**: việc làm trên máy trong lúc nói.
- **Chốt**: một câu để người nghe nhớ, nói chậm.

---

## Trước giờ demo (làm trước 30 phút)

1. Mở sẵn 4 tab trình duyệt:
   - Bản tin trên GitLab Pages (link do chủ dự án gửi).
   - `docs/presentation/pipeline-ai.html`
   - `docs/presentation/kien-truc-he-thong.html`
   - Terminal VS Code đã kết nối server edge01, đứng ở thư mục dự án.
2. Kiểm tra bản tin mới nhất là **#25** và thẻ bài có dòng "Đăng … · Thu thập …". Nhấn Ctrl+F5 nếu trang còn bản cũ.
3. Quyết định có **chạy thật** trong buổi demo hay không (mục 4). Chạy thật tốn tiền AI, mất khoảng 2–4 phút, và ghi vào state thật. Theo CLAUDE.md phải được chủ dự án đồng ý và backup `metadata.sqlite3` trước. Nếu chưa được đồng ý thì dùng cách B. Nếu chạy, chạy thử một lượt lúc sáng để cache tìm web còn nóng (cache giữ 6 giờ), lượt chạy trong buổi demo sẽ nhanh hơn.
4. Dự phòng nếu gateway AI hoặc mạng lỗi: dùng log lượt #24 (`var/live/logs/00e2dbcaeeda42ed8cc7e560cd9ff235.log`) và bản tin đang có trên GitLab.
5. Khi chia sẻ màn hình **không mở**: thư mục `private/`, file `.env`, file `~/.mi_gateway_key`, bất kỳ file `.xlsx` nào (dữ liệu FiinGroup).
6. Không chạy `research_insights --refresh-stale` trước demo: lệnh này đang sinh thẻ trùng.

---

## 0. Mở đầu · 0–1′

**[Màn hình]** Bản tin trên GitLab Pages, tab Trang nhất.

**Nói:**
> "Chào mọi người. Hôm nay em trình bày Market Intelligence: một bản tin đối thủ được tạo tự động từ nguồn công khai, trong đó mỗi con số và mỗi nhận định đều bấm về được câu gốc trong tài liệu gốc.
> Em sẽ đi theo thứ tự: vấn đề hiện tại, sáng kiến và tác dụng, demo bản tin, demo một lượt chạy, kiến trúc AI, kết quả đo được, chỗ còn yếu, và cuối cùng là những việc cần anh chị quyết định."

---

## 1. Vấn đề · 1–4′

**[Màn hình]** Giữ bản tin, hoặc chuyển sang tab "Kịch bản" của `pipeline-ai.html`.

**Nói:**
> "Hiện tại việc theo dõi các công ty tài chính tiêu dùng như FE CREDIT, HD SAISON, Mcredit, và Home Credit làm mốc so sánh, đang làm tay.
> Thông tin nằm rải rác ở nhiều nơi: báo tin tức, báo cáo thường niên, báo cáo tài chính, báo cáo xếp hạng tín nhiệm, trang của Ngân hàng Nhà nước, trang của chính các công ty.
> Có ba vấn đề:
> **Một là tốn công.** Mỗi lần cập nhật phải mở từng trang, đọc từng file PDF hàng trăm trang để tìm vài con số.
> **Hai là dễ sót.** Tin ra hằng ngày, người làm không thể đọc hết. Ví dụ tuần này có tin HD SAISON bị Thanh tra Ngân hàng Nhà nước chỉ ra loạt tồn tại; nếu không ai đọc trang đó thì mình không biết.
> **Ba là khó kiểm lại.** Một con số trong slide hay trong email thường không ghi lấy từ trang nào, file nào. Khi cần đối chiếu thì phải tìm lại từ đầu."

*(Nếu có số liệu thật của nhóm, chèn ở đây: "Hiện nhóm mất khoảng [__] giờ mỗi tuần cho việc này.")*

**Chốt:** "Tốn công, dễ sót, và không truy được nguồn."

---

## 2. Sáng kiến và tác dụng · 4–7′

**[Màn hình]** Sơ đồ 5 chặng ở đầu `kien-truc-he-thong.html`.

**Nói:**
> "Sáng kiến là một hệ thống tự làm việc đó theo chu kỳ 3 ngày một lần.
> Hệ thống tự tìm tài liệu và tin tức công khai, tự tải về, tự đọc, dùng AI rút ra số liệu và nhận định, kiểm chứng bằng luật, rồi tự đăng thành bản tin lên GitLab Pages. Không cần ai bấm nút.
>
> Hệ thống có ba nguyên tắc:
> **Thứ nhất, chỉ dùng nguồn công khai.** Nguồn trả phí như FiinGroup bị chặn ngay từ cấu hình. Dữ liệu nội bộ Home Credit không bao giờ được gửi lên AI, code chặn ngay tại cửa gọi AI.
> **Thứ hai, AI chỉ đề xuất, luật quyết định.** AI chỉ làm 3 việc: tìm link, trích số liệu, viết thẻ nhận định. Mọi việc còn lại chạy bằng luật cố định, nên cùng đầu vào luôn cho cùng kết quả.
> **Thứ ba, mọi thứ đều truy được nguồn.** Mỗi số và mỗi thẻ phải trỏ về một câu trích có thật trong tài liệu gốc, đúng trang, đúng mã của file. Không có câu trích thì không lên bản tin."

**Tác dụng, nói tiếp:**
> "Hệ thống mang lại bốn tác dụng:
> **Tiết kiệm thời gian:** máy tìm và đọc, người chỉ đọc bản tin và duyệt những chỗ máy chưa chắc.
> **Không sót tin:** mỗi lượt quét hơn 300 link từ 18 trang tin cố định, 7 trang báo cáo và 10 câu tìm web; link chưa đọc được giữ lại để chấm lại ở lượt sau.
> **Kiểm chứng được:** bấm vào là thấy câu gốc và link bài gốc.
> **Chi phí thấp và đoán trước được:** mỗi lượt khoảng 18 lần gọi AI. Tài liệu nào đã đọc thì không đọc lại, kết quả tìm web được giữ 6 giờ."

**Chốt:** "Nhanh như AI, nhưng kiểm chứng được như người làm."

---

## 3. Demo bản tin · 7–12′

**[Màn hình]** Bản tin GitLab Pages.

**[Thao tác 1]** Tab **Trang nhất**.
> "Đây là bản tin số 25, chạy ngày 13/12. Bài mới của lượt nằm trên cùng và có nhãn Mới."

**[Thao tác 2]** Chỉ vào một thẻ bài, ví dụ thẻ HD SAISON và Đại học Lạc Hồng.
> "Mỗi bài ghi nguồn, **ngày đăng** và **ngày hệ thống thu thập về**. Ngày thu thập là thông tin mới thêm: nó cho biết hệ thống phát hiện tin này nhanh đến mức nào sau khi tin được đăng."

**[Thao tác 3]** Tìm và mở thẻ **"HD SAISON đạt 804 tỷ đồng lợi nhuận trước thuế nửa đầu năm 2026"**.
> "Đây là một thẻ nhận định do AI viết, đã qua kiểm tra và được tự duyệt. Thẻ ghi: HD SAISON đạt 804 tỷ lợi nhuận trước thuế nửa đầu năm 2026, tăng 13,4% so với cùng kỳ.
> Bấm vào là ra câu trích nguyên văn và link về bài gốc trên trang hdsaison.com.vn.
> Cùng bài đó còn có thẻ về giải ngân: hơn 19.300 tỷ, tăng 34,6%."

**[Thao tác 4]** Tab **Số liệu**.
> "Tab này là bảng số theo công ty và chỉ tiêu. Riêng con số 804 tỷ ở dạng số liệu thì **vẫn đang chờ duyệt**, chưa vào bảng. Lý do là luật kiểm tra chưa đủ chắc về kỳ và định nghĩa.
> Đây là cách hệ thống được thiết kế: thà để người xem còn hơn đưa một số sai vào bảng so sánh."

**[Thao tác 5]** Mở trang một công ty, ví dụ Home Credit, nếu có, để xem dòng thời gian. Sau đó mở tab **Nguồn và dữ liệu**.
> "Tab này cho biết hệ thống đã đọc từ đâu, bao nhiêu link, nguồn nào. Các nút Theo dõi và Bỏ qua cho phép người dùng thêm công ty hoặc chỉ tiêu mà AI mới phát hiện vào danh sách theo dõi ở lượt sau."

**Chốt:** "Câu nào trên bản tin cũng bấm về được nguồn."

---

## 4. Demo một lượt chạy · 12–15′

Chọn **một** trong hai cách.

### Cách A: chạy thật (tốn tiền AI, khoảng 2–4 phút)

**[Thao tác]** Trong terminal:

```bash
scripts/run_scheduled.sh &
sleep 3; tail -f "$(ls -t var/live/logs/*.log | grep -v scheduled | head -1)"
```

> "Đây đúng là lệnh mà lịch tự động chạy 3 ngày một lần. Em chạy tay để mọi người xem."

Lúc chờ, chỉ vào các khung trên màn hình:
> "Log chia thành 7 bước, mỗi bước có khung tiêu đề, giờ bắt đầu và mục đích:
> Bước 1 thu thập nguồn: các dòng FOUND là link tìm được, SCORE là điểm chấm, SKIP là nguồn bị chặn, ví dụ FiinGroup.
> Bước 2 tải và đọc tài liệu.
> Bước 3 AI trích số liệu và kiểm chứng.
> Bước 4 AI viết thẻ nhận định.
> Bước 5 tự duyệt và lưu lô dữ liệu.
> Bước 6 dựng bản tin.
> Bước 7 đăng lên GitLab.
> Cuối log có bảng **TÓM TẮT LƯỢT**: bao nhiêu link, bao nhiêu tài liệu, số liệu mới, thẻ mới, bản tin số mấy, commit GitLab và những dòng cần xem."

Nếu lượt chạy chưa xong:
> "Trong lúc chờ, em chuyển sang phần kiến trúc. Cuối buổi mình quay lại xem bản tin mới đã tự lên GitLab chưa."

### Cách B: không chạy thật, mở log lượt #24

```bash
less var/live/logs/00e2dbcaeeda42ed8cc7e560cd9ff235.log
```

> "Đây là log của lượt chạy thật số 24, chiều 13/12, mất 2 phút 23 giây."

Kéo xuống bảng tóm tắt:
> "Lượt này quét 302 link, chọn 2 tài liệu: một bài của HD SAISON và một báo cáo của VIS Rating. Kết quả là 3 số liệu mới và 8 thẻ nhận định được tự duyệt, bản tin số 24, tự đẩy lên GitLab."

**Chốt:** "Một lệnh, đúng lệnh lịch tự động sẽ gọi, chạy từ thu thập tới đăng bản tin."

---

## 5. Kiến trúc và vai trò của AI · 15–20′

**[Màn hình]** Sơ đồ pipeline trong `pipeline-ai.html` (ô hồng là bước gọi AI, ô viền tím là code).

**Nói:**
> "Một lượt chạy đi qua 5 chặng. Chỉ có 3 chỗ gọi AI, các ô màu hồng. Mọi ô khác là code và luật cố định."

**AI #1, tìm link.** Chuyển sang mục **Tìm link**.
> "Mỗi lượt gom link từ 4 nguồn: trang báo cáo của nhà phát hành, 18 trang tin cố định như CafeF, VietnamBiz, tctd.vn, Ngân hàng Nhà nước, danh sách link chờ từ lượt trước, và **AI tìm web**.
> Với AI tìm web, code ghép 10 câu tìm: mỗi công ty 1 câu tìm báo cáo và 1 câu tìm tin 6 ngày gần nhất, cộng 2 câu về toàn ngành.
> Ví dụ câu: 'Tin tức HD SAISON từ ngày 07/12 đến 13/12: lợi nhuận, nợ xấu, giải ngân…'. AI trả về 5 link, trong đó có bài Thanh tra Ngân hàng Nhà nước và bài tài trợ Đại học Lạc Hồng.
> **Điểm quan trọng:** hệ thống bỏ toàn bộ phần chữ AI viết, chỉ giữ những URL mà công cụ tìm kiếm thực sự đã mở. Vì vậy AI không bịa được link.
> Sau đó việc chọn link là luật. Chấm điểm theo độ mới, báo uy tín, có tên công ty, có sự kiện quan trọng. Ví dụ bài 'HD SAISON vinh danh Top lợi nhuận' được 8 điểm, bài tài trợ Lạc Hồng được 6 điểm. Mỗi lượt đọc 1 tin và 1 báo cáo."

**Đọc và chia đoạn (code).**
> "Tài liệu được tải về và lưu bản gốc theo mã sha256, không bao giờ sửa. Code đọc chữ PDF theo từng trang, chạy OCR nếu là bản scan, rồi chia thành các đoạn: mỗi đoạn văn, mỗi bảng, mỗi biểu đồ là một đoạn. Mỗi đoạn nhớ nó thuộc file nào, trang nào, nói về công ty nào."

**AI #2, trích số liệu.**
> "Code lọc ra những đoạn có tên công ty và từ khóa chỉ tiêu, tối đa 40 đoạn mỗi tài liệu, để giữ chi phí thấp. AI đọc từng đoạn và đề xuất: công ty, chỉ tiêu, kỳ, giá trị, đơn vị, kèm câu trích nguyên văn.
> Sau đó **luật kiểm tra lại từng số**: câu trích có thật trong file không, con số có khớp câu trích không, đơn vị và kỳ có hợp lệ không, có hai giá trị khác nhau cho cùng một kỳ không. Thiếu bất kỳ điều kiện nào thì số đó đi vào hàng chờ duyệt, kèm lý do."

**AI #3, viết thẻ nhận định.**
> "AI đọc các đoạn theo lô, tối đa 16 đoạn mỗi lô, và viết thẻ tiếng Việt: tiêu đề, tóm tắt, câu trích, công ty. Code tìm lại câu trích trong văn bản gốc; không tìm thấy thì loại thẻ. Câu trả lời gốc của AI được lưu lại, nên khi sửa luật kiểm tra, các lô cũ được kiểm lại mà không cần gọi AI lần nữa."

**Chốt an toàn.** Chuyển sang bảng **"Các chốt an toàn"** trong `kien-truc-he-thong.html`.
> "Dọc đường đi có 9 chốt: chỉ tải từ trang công khai; tôn trọng robots.txt; loại tin cũ; chặn bản sao trước khi tốn tiền AI; giữ lại tài liệu không rõ công ty; bắt buộc có câu trích; duyệt; kiểm đủ dữ liệu trước khi đăng; và chỉ nguồn miễn phí mới được lên trang công khai."

**Dữ liệu nằm ở đâu**, nói ngắn:
> "Mọi lượt ghi vào cùng một kho và chỉ ghi thêm, không lượt nào xóa lượt trước. Nếu một bước lỗi, lượt đó dừng, bản tin giữ nguyên lượt thành công gần nhất, và phần đã đọc được dùng lại ở lượt sau."

**Chốt:** "AI không bịa được link, cũng không bịa được câu trích."

---

## 6. Kết quả và đánh giá · 20–22′

**[Màn hình]** Mục **Đánh giá** và **Chi phí API** trong `pipeline-ai.html`.

**Nói:**
> "Hệ thống đang chạy trên server, đã ra 25 bản tin, và lịch tự động 3 ngày một lần đã được cài. Lượt chạy mất khoảng 2 đến 4 phút.
> Bộ chấm tự động không gọi AI, số đo ngày 13/12:
> **100%** câu trích và con số có trong tài liệu gốc, 105 trên 105 thẻ.
> **88%** đề xuất của AI qua được luật kiểm tra.
> **100%** lượt gọi API thành công.
> Viết một thẻ mất trung vị **7 giây**.
>
> Về chi phí: mỗi lượt khoảng 18 lần gọi AI, khoảng 320 nghìn token đầu vào. Khoảng 90% số token đó nằm ở bước tìm web, không phải ở bước đọc tài liệu. Tính 10 lượt một tháng thì khoảng 3,2 triệu token đầu vào. Giá cụ thể phụ thuộc bảng giá của gateway, hiện chưa có."

**Chốt:** "Đo được và kiểm chứng được."

---

## 7. Hạn chế, nói thẳng · 22–23′

**[Màn hình]** Mục **Chỗ còn yếu**.

**Nói:**
> "Có những chỗ chưa đạt, em nói thẳng:
> **Thẻ trùng** 17%, mục tiêu là dưới 5%: cùng một tin trên Tuổi Trẻ và Thanh Niên vẫn ra 2 thẻ.
> **Tin cũ** 30%, mục tiêu là dưới 10%. Phần lớn là bài đã vào kho trước khi có bộ lọc ngày đăng.
> **Trích số chỉ nhìn một đoạn**, nên số trong bảng hay thiếu kỳ hoặc đơn vị và rơi vào hàng chờ duyệt. Hiện có khoảng 200 số đang chờ duyệt.
> **Gán công ty dựa vào khớp tên**, nên đôi khi nhầm. Ví dụ một báo cáo về VPBank bị gắn sang FE CREDIT.
> Có một số thẻ từ nguồn tiếng Anh vẫn được viết bằng tiếng Anh.
> **Chưa đo được độ phủ**, tức hệ thống bỏ sót bao nhiêu, vì bộ nhãn chuẩn còn đang chờ duyệt."

**Chốt:** "Mình biết chính xác chỗ cần sửa."

---

## 8. Bước tiếp theo và những việc cần quyết định · 23–25′

**[Màn hình]** Mục **Next step**.

**Nói:**
> "**Ngắn hạn, 2–4 tuần:** gộp thẻ trùng, không viết thẻ cho tin cũ, bắt buộc tiếng Việt, duyệt bộ nhãn khoảng 30 tài liệu để đo độ chính xác, sửa gán công ty. Lịch tự động đã cài xong; lượt theo lịch đầu tiên là 06:00 ngày 16/12.
> **Trung hạn, 1–2 tháng:** trích số kèm ngữ cảnh của bảng để giảm số chờ duyệt, gộp sự kiện, thêm nguồn như trang nhà đầu tư, Ngân hàng Nhà nước, HNX, và duyệt trực tiếp trên giao diện.
> **Dài hạn:** chuyển lên hạ tầng Hadoop của công ty (gói nạp dữ liệu đã chuẩn bị sẵn), hỏi đáp trên toàn bộ kho tài liệu, mở rộng cho thêm người dùng.
>
> Để đi tiếp, em cần anh chị quyết định **4 việc**:
> **Một**, có được dùng dữ liệu FiinGroup không; hiện đang để ngoài hệ thống.
> **Hai**, ngân sách AI hằng tháng.
> **Ba**, ai là người duyệt nội dung trước khi phát hành.
> **Bốn**, hệ thống chạy chính thức ở đâu: giữ trên server hiện tại hay chuyển lên Hadoop."

**Chốt:** "Em xin quyết định về dữ liệu, ngân sách, người duyệt và nơi chạy."

*(Nếu ở mục 4 có chạy thật: quay lại bản tin GitLab, nhấn Ctrl+F5, chỉ số bản tin mới.)*

---

## 9. Hỏi đáp: câu trả lời chuẩn bị sẵn

| Câu hỏi | Trả lời |
|---|---|
| Độ chính xác bao nhiêu? | "100% câu trích và con số có thật trong tài liệu gốc, theo bộ chấm tự động. Độ phủ, tức bỏ sót bao nhiêu, cần bộ nhãn chuẩn đang duyệt. Số nào chưa chắc thì nằm ở hàng chờ duyệt, không vào bảng." |
| AI có bịa không? | "Link thì không: chỉ giữ URL công cụ tìm kiếm thực sự mở. Câu trích cũng không: code tìm lại câu đó trong file gốc, không thấy thì loại." |
| Dữ liệu nội bộ có ra ngoài không? | "Không. Cấu hình `allow_internal_data: false`, và code chặn ngay ở cửa gọi AI. Trang GitLab chỉ chứa giao diện và một file JSON từ nguồn công khai, không có code, không có file gốc." |
| FiinGroup thì sao? | "Domain fiingroup.vn bị chặn trong cấu hình nguồn. Log mỗi lượt có dòng SKIP cho nguồn này. Không file .xlsx nào được đưa vào hệ thống." |
| Chạy chậm không? | "Một lượt 2–4 phút. Viết thẻ trung vị 7 giây, một câu tìm web khoảng 26 giây. Lịch chạy 3 ngày một lần nên tốc độ không phải vấn đề." |
| Tốn bao nhiêu tiền? | "Khoảng 18 lần gọi AI mỗi lượt, khoảng 320 nghìn token vào. 90% là phần tìm web. Tài liệu đã đọc không đọc lại; kết quả tìm web được giữ 6 giờ." |
| Lỗi giữa chừng thì sao? | "Lượt đó dừng, bản tin giữ nguyên lượt thành công gần nhất. Phần đã đọc được dùng lại ở lượt sau, không đọc lại từ đầu." |
| Thêm công ty mới có khó không? | "Không cần sửa code: thêm vào file cấu hình `entities.yaml` và các trang tin của công ty đó. Người dùng cũng có thể bấm Theo dõi trên bản tin khi AI phát hiện công ty mới." |
| Ai duyệt? | "Số liệu đủ điều kiện được tự duyệt theo luật, số chưa chắc chờ chuyên viên duyệt bằng lệnh review, có ghi tên và lý do. Ai là người duyệt chính thức là một trong 4 việc cần quyết định." |

---

## Phụ lục: số liệu cần nhớ

| Mục | Số |
|---|---|
| Bản tin hiện tại | #25 (chạy tay tối 13/12); lượt cron đầu tiên: 06:00 ngày 16/12 |
| Chu kỳ chạy | 3 ngày một lần, 06:00 sáng |
| Link quét mỗi lượt | khoảng 300 |
| Tài liệu đọc mỗi lượt | 2 (1 tin + 1 báo cáo) |
| Câu tìm web mỗi lượt | 10 |
| Chỗ gọi AI | 3 (tìm link, trích số, viết thẻ) |
| Chốt an toàn | 9 |
| Đúng nguồn | 100% (105/105) |
| Đề xuất AI qua kiểm tra | 88% |
| API thành công | 100% |
| Thẻ trùng / tin cũ | 17% / 30%, chưa đạt |
| Số chờ duyệt | khoảng 205 |
| Token mỗi lượt | khoảng 320 nghìn vào, 90% ở bước tìm web |
