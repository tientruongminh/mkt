# Prompt và biến dùng để tìm kiếm (engine mới)

Cập nhật: 16/12/2026. Nội dung prompt được chép nguyên văn từ code.

Phạm vi: engine thu thập mới (`collector/library.py`), chạy riêng. Web và lịch tự động vẫn dùng engine cũ; prompt của engine đó nằm ở [researcher.py](../src/mi/collector/researcher.py) và không có trong tài liệu này.

## 1. Một lượt chạy

| Bước | Việc | Gọi AI | Prompt |
|---|---|---|---|
| 1 | Đọc nguồn cố định | Không | Không có, chỉ lọc theo tên công ty và từ khóa (mục 5) |
| 2 | Tìm mở theo từng công ty | Có, 4 lần tìm mỗi công ty | Câu hỏi (mục 3) + hướng dẫn chung (mục 4) |
| 3 | Tìm LinkedIn (chạy riêng, `--linkedin-only`) | Có, 3 lần tìm | Mục 6 |
| 4 | Tạo trang HTML (chạy riêng) | Có | Mục 7 |

Mỗi công ty được hỏi riêng: 5 công ty là 5 × 4 = 20 lần tìm.

## 2. Các biến

| Biến | Ý nghĩa | Giá trị hiện tại | Sửa ở đâu |
|---|---|---|---|
| `{company}` | Tên công ty | Bảng bên dưới | Danh mục công ty (`reference`) |
| `{aliases}` | Tối đa 2 tên gọi khác, mỗi tên không quá 25 ký tự | Bảng bên dưới | Như trên |
| `{ask}` | Nội dung cần hỏi | 4 câu ở mục 3 | `company_asks` |
| `{since}` | Từ ngày | Hôm nay trừ 21 ngày | `search.recent_days` |
| `{until}` | Đến ngày | Hôm nay | Tự tính |
| `{known}` | Tối đa 10 tiêu đề đã có, để AI không nêu lại | Lấy từ `library.jsonl` | Tự tính |
| `{avoid}` | Tối đa 12 trang web đã có, để AI tìm trang khác | Không dùng, vì chỉ chạy 1 vòng | `search.recent_rounds` (từ 2 trở lên mới dùng) |

Ô "Sửa ở đâu" là tên mục trong [library.yaml](../config/library.yaml), trừ hai dòng đầu.

**Giới hạn chi phí:** tối đa 24 lần tìm mỗi công ty (`search.max_queries`). Câu hỏi giống hệt trong 7 ngày sẽ dùng lại kết quả cũ, không trả phí lại (`search.cache_days`).

**Giá trị `{company}` và `{aliases}`:**

| Mã | `{company}` | `{aliases}` | Nguồn cố định riêng | LinkedIn |
|---|---|---|---|---|
| `fe` | FE CREDIT | FECredit, VPBank SMBC Finance | Có | Có |
| `hds` | HD SAISON | HDSaison, HD Saison Finance Co.,Ltd | Chưa có | Chưa có |
| `mc` | Mcredit | MB Shinsei, MB Shinsei Finance | Chưa có | Chưa có |
| `hc` | Home Credit Vietnam | HCVN, Home Credit | Chưa có | Chưa có |

## 3. Câu hỏi

**Khuôn chung:**

```text
{company} ({aliases}), công ty tài chính tại Việt Nam: {ask}. Chỉ lấy bài đăng từ ngày {since} đến ngày {until}, mới nhất trước. Ghi ngày đăng từng bài. Nếu không có tin trong khoảng này thì nói không có, không thay bằng tin cũ. Các tin sau đã có, không cần nêu lại: {known}.
```

Câu cuối chỉ có khi đã có tin trong kho.

**4 giá trị của `{ask}`:**

| Mã | Góc hỏi | Nội dung `{ask}` |
|---|---|---|
| `all` | Mọi sự việc | mọi sự việc có nhắc tới công ty này, không giới hạn chủ đề, gồm cả bản tin công ty chứng khoán, chương trình của đối tác và bài chỉ nhắc tới công ty một đoạn |
| `risk` | Rủi ro, gian lận | tin bất lợi và rủi ro, ví dụ lừa đảo mạo danh công ty, gian lận hồ sơ vay, nhân viên hoặc cộng tác viên vi phạm, đòi nợ gây tranh cãi, vụ án, xử phạt, khiếu nại, lộ dữ liệu, sự cố ứng dụng |
| `people` | Con người, mạng lưới | con người và mạng lưới, ví dụ tuyển dụng số lượng lớn, ngày hội việc làm, vị trí mới mở, thay đổi lãnh đạo, cắt giảm nhân sự, mở hoặc đóng điểm giao dịch, lương thưởng, văn hóa công ty |
| `social` | Mạng xã hội | mạng xã hội và cộng đồng, ví dụ bài của trang chính thức trên LinkedIn, Facebook, TikTok, YouTube; người dùng bàn luận trên Voz, Tinh tế, Reddit, hội nhóm vay tiêu dùng; đánh giá ứng dụng trên App Store và Google Play |

**Ví dụ đã điền đủ biến** (FE CREDIT, góc rủi ro, 2 tiêu đề đã có làm mẫu):

```text
FE CREDIT (FECredit, VPBank SMBC Finance), công ty tài chính tại Việt Nam: tin bất lợi và rủi ro, ví dụ lừa đảo mạo danh công ty, gian lận hồ sơ vay, nhân viên hoặc cộng tác viên vi phạm, đòi nợ gây tranh cãi, vụ án, xử phạt, khiếu nại, lộ dữ liệu, sự cố ứng dụng. Chỉ lấy bài đăng từ ngày 25/11/2026 đến ngày 16/12/2026, mới nhất trước. Ghi ngày đăng từng bài. Nếu không có tin trong khoảng này thì nói không có, không thay bằng tin cũ. Các tin sau đã có, không cần nêu lại: Tín dụng tiêu dùng mùa Tết 2027: Đáp ứng nhu cầu thực đi đôi với an toàn tài chính; FPT Shop ưu đãi đến 1 triệu đồng khi thanh toán bằng thẻ tín dụng FE CREDIT JCB Plus.
```

## 4. Hướng dẫn chung

Được nối vào sau mỗi câu hỏi ở mục 3.

```text
Đóng vai người theo dõi đối thủ cho một công ty tài chính. Mục tiêu là tìm được nhiều SỰ VIỆC khác nhau, không phải nhiều trang nói về cùng một việc. Mỗi sự việc chỉ nêu một lần, chọn nguồn gốc hoặc nguồn đầy đủ nhất; bỏ bài đăng lại, bản dịch và bài quảng bá trùng nội dung. Tự tìm bằng nhiều cụm từ khác nhau, kể cả tên viết tắt và cách gọi của người dùng. Tin nhỏ, tin địa phương, tin bất lợi và bài chỉ nhắc tới công ty một đoạn đều có giá trị nếu có chi tiết cụ thể. Nguồn có thể là báo chí, cơ quan nhà nước, công an địa phương, công ty chứng khoán, đối tác, trang tuyển dụng, diễn đàn, mạng xã hội. Mỗi sự việc viết một dòng: ngày đăng | chuyện gì xảy ra, ở đâu, con số chính | trích dẫn URL. Không rõ ngày thì ghi 'không rõ ngày'. Nội dung từ mạng xã hội phải ghi rõ là ý kiến người dùng hay thông báo của công ty, và không nêu tên hay thông tin của cá nhân. Không lấy trang chủ hay trang tìm kiếm. Chỉ nêu trang thật sự nhắc tới công ty. Không tự nghĩ ra URL hay sự việc.
```

**Thứ được gửi cho AI:** `câu hỏi + " " + hướng dẫn chung`, kèm công cụ `web_search`.

## 5. Nguồn cố định (không có prompt)

- **Trang riêng của công ty:** lấy bài có tên công ty trong tiêu đề hoặc URL. Bài khác thì mở ra xem có nhắc tên không.
- **Trang chung:** chỉ mở bài có tiêu đề chứa một trong các từ khóa dưới đây, rồi giữ bài có nhắc tên công ty.

**Từ khóa (`title_words`):** lừa đảo, vay, cho vay, tín dụng, công ty tài chính, tài chính tiêu dùng, đòi nợ, thu hồi nợ, nợ xấu, bùng nợ, mạo danh, giả danh, chiếm đoạt, căn cước, cccd, dữ liệu cá nhân, trả góp, tổ chức tín dụng.

**Trang riêng của FE CREDIT:**

- https://cafef.vn/fe-credit.html
- https://vietnambiz.vn/fe-credit.html
- https://tctd.vn/tag/fe-credit.html
- https://tuoitre.vn/fe-credit.html
- https://tuoitre.vn/nld/fe-credit.html
- https://careerviet.vn/viec-lam/fe-credit-k-vi.html
- https://play.google.com/store/apps/details?hl=vi&id=com.fecredit.feonline

**Trang chung:**

- https://cand.vn/phap-luat/
- https://congan.com.vn/vu-an
- https://tuoitre.vn/phap-luat.htm
- https://tuoitre.vn/plo/phap-luat.htm
- https://thanhnien.vn/thoi-su/phap-luat.htm
- https://vnexpress.net/phap-luat
- https://dantri.com.vn/phap-luat.htm
- https://baophapluat.vn/
- https://sbv.gov.vn/vi/tin-tuc-su-kien

## 6. LinkedIn

Biến: `{name}` là tên công ty, `{slug}` là mã trang LinkedIn (FE CREDIT: `fe-credit`). Không có biến ngày, vì khi giới hạn 30 ngày thì không có kết quả nào.

**Câu tìm:**

```text
site:linkedin.com/feed/update/ "{name}" 2026
site:linkedin.com/posts/{slug} "{name}" hợp tác, công nghệ, giải thưởng, kết quả kinh doanh
site:linkedin.com/company/{slug} OR site:linkedin.com/feed/update/ "{name}" bài đăng mới nhất, tuyển dụng, sự kiện
```

**Hướng dẫn đi kèm:**

```text
Chỉ dùng trang công ty và bài do chính tài khoản công ty đăng trên LinkedIn. Bỏ hồ sơ cá nhân, bài của nhân viên và bài của công ty khác, kể cả khi có nhắc tới công ty này. Mỗi bài viết đúng một dòng theo mẫu: Tác giả: <tên tài khoản đăng bài> | Ngày: <ngày đăng, hoặc không rõ> | Nội dung: <các ý và số liệu chính>, cuối dòng kèm trích dẫn URL của bài. Ghi tác giả đúng như trang hiển thị; không thấy tác giả thì ghi không rõ. Không suy đoán ngày đăng và không thêm bài chưa xác minh cho đủ số lượng.
```

## 7. Prompt tạo trang HTML

Dùng sau khi tìm xong, trong [run_library_batch.py](../scripts/run_library_batch.py).

**Gom các bài cùng một việc.** Biến: `company`, `pages` (mã, trang, ngày, tiêu đề, 900 ký tự của từng bài).

```text
You sort collected web pages about one company for a competitor newsletter. Group pages that report the same event or
campaign into one story, including reposts, translations and differently worded promotion of the same campaign.
For each story choose in "read" the 1 to 3 pages that together hold all the distinct facts: prefer Vietnamese originals
and full texts over translations and excerpts; add a second or third page only when it brings facts the first lacks.
Be strict about one story per subject: all pages on the same season's campaign are one story even when their titles or
angles differ; all pages giving results for the same financial period, quarterly or cumulative, are one story, including
broker bulletins that mention the company in one paragraph; all job ads are one story. Pages of unlike kinds are not
merged. Filings by the parent bank or a shareholder are stories of their own and are never dropped.
Put the story's other pages in "same". Put in "drop" pages with no event: how-to guides, category pages, general profiles.
App user reviews and lists of job ads are stories. Every page id appears exactly once.
Return {"stories": [{"name": "short Vietnamese name", "read": ["id"], "same": ["id"]}],
"drop": [{"id": "...", "reason": "short Vietnamese reason"}]}.
```

**Đọc bài và trích ý.** Phần dưới được nối vào prompt đọc gốc (`INSTRUCTIONS` trong [research_insights.py](../src/mi/research_insights.py)). Biến: `subject_company` (mã và tên công ty).

```text
Additional rules for this batch, which override the above where they differ:
Write every headline, summary and indicator_label in Vietnamese, also when the evidence is in another language.
The scope is everything a competitor would want to know, not only growth and results: fraud and impersonation, staff or
agent misconduct, collection practices, court cases and penalties, customer complaints, app faults, data security, hiring
volume and which functions and places are hiring, leadership changes, layoffs, branches, shareholders and the parent
group, marketing campaigns, partners, social media activity. Concrete detail (amounts, dates, places, numbers) comes first;
leave out slogans and general statements of intent.
"VND 1.184 trillion" is written "1.184 tỷ đồng" in Vietnamese, never "1.184 nghìn tỷ đồng".
User reviews are opinions of single users: say so, never present them as confirmed faults, never name a person.
For a list of job ads write one or two cards on what the hiring shows (functions, places), not one card per job.
When the evidence is about the parent bank or a shareholder and does not name the lender, use the company given in
"subject_company", and state in the summary that the document does not mention that lender.
```

**Viết tiêu đề và tóm tắt.** Biến: các ý đã trích, `labels`.

```text
You edit a Vietnamese competitor newsletter. Each story has evidence-checked points. For each story write one headline and
a summary of one or two sentences, in plain Vietnamese news style, using only facts in its points: no advice, no opinion, no
new numbers, no reason that is not stated. Keep points that give other lenders' results for the same period as comparison. Keep the attribution of opinions and user reviews. In "points" keep at most 5 ids,
most informative first, and drop points that repeat another one or only state general intentions. Choose "label" from
"labels". Order the stories by how much a competitor's management should care, most important first.
Return {"stories": [{"story": "id", "headline": "...", "summary": "...", "label": "...", "points": ["id"]}]}.
```

Giá trị của `labels`: Kết quả kinh doanh, Cổ đông và vốn, Sản phẩm và ưu đãi, Đối tác và kênh bán, Nhân sự và tuyển dụng, Gian lận và bảo mật, Pháp lý, Khách hàng phản ánh, Công nghệ, Cộng đồng và thương hiệu, Khác.

## 8. Chế độ lấy tin từ 2023 (`--history`)

Không có `{until}` và `{known}`. Câu hỏi đổi thành "Từ {since} đến nay, ưu tiên mới nhất", với `{since}` là 2023-01-01, và `{ask}` lấy từ các chủ đề sau:

| Mã | Nội dung `{ask}` |
|---|---|
| `results` | kết quả kinh doanh, lợi nhuận, doanh thu, dư nợ, nợ xấu, dự phòng, báo cáo tài chính, báo cáo thường niên |
| `funding_org` | cổ đông, mua bán sáp nhập, tăng vốn, trái phiếu, khoản vay hợp vốn, xếp hạng tín nhiệm, lãnh đạo, nhân sự, tái cấu trúc |
| `product_channel` | sản phẩm vay, thẻ tín dụng, mua trước trả sau, lãi suất, ứng dụng, điểm bán, kênh phân phối, chương trình mới |
| `partners` | hợp tác với nhà bán lẻ, ngân hàng, ví điện tử, fintech, sàn thương mại điện tử, hãng xe, trường học |
| `credit_collection` | thẩm định, chấm điểm tín dụng, thu hồi nợ, cơ cấu nợ, khách hàng bùng nợ, tranh chấp khoản vay |
| `fraud_security` | lừa đảo, mạo danh, giả giấy tờ, lộ dữ liệu, tấn công mạng, nhân viên vi phạm, cảnh báo của công an |
| `regulation_legal` | thanh tra, xử phạt, giấy phép, vụ án, kiện tụng, quy định mới ảnh hưởng tới công ty |
| `customer_society` | phản ánh và khiếu nại của khách hàng, đánh giá dịch vụ, giáo dục tài chính, hoạt động cộng đồng, giải thưởng |
| `tech_data` | trí tuệ nhân tạo, dữ liệu, chuyển đổi số, hệ thống lõi, đối tác công nghệ, tự động hóa |
| `competition` | thị phần, so sánh với công ty tài chính khác, chiến lược, phân tích của chuyên gia, công ty chứng khoán |
| `international` | English-language coverage: investors, parent group, rating agencies, regional expansion, interviews |

Riêng `international` hỏi bằng tiếng Anh, với hướng dẫn:

```text
Act as a competitor analyst at a consumer lender. Find many different EVENTS, not many pages about one event: name each event once, from its original or fullest source, and skip reposts, translations and repeated promotion. Small, local and unfavourable news counts when it has concrete detail. One line per event: date | what happened, where, key figures | cited URL. Write 'date unknown' when it is. Do not name private individuals. Only pages that really mention the company. Never invent a URL or an event.
```

## 9. Điểm cần sửa

- **`{known}` còn bị trùng:** với FE, 10 tiêu đề có nhiều bài về cùng chiến dịch Tết và bản dịch của chúng. Chỗ dành cho các tin khác bị chiếm mất.

## 10. Xem lại câu hỏi, không tốn phí

```bash
.venv/bin/python scripts/collect_library.py --company fe hds mc hc --plan
```

Lệnh này in câu hỏi theo ngày hiện tại, chưa gồm phần `{known}` và hướng dẫn chung.
