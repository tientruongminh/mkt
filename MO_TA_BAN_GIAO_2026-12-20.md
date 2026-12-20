# Mô tả gói bàn giao: Market Intelligence (20/12/2026)

## 1. Dự án là gì

Pipeline tự động theo dõi các công ty tài chính tiêu dùng Việt Nam: **FE CREDIT, HD SAISON, Mcredit**. **Home Credit Việt Nam** là đơn vị so sánh, tức là công ty mình. Mỗi lượt chạy làm 4 việc:

1. Thu thập tin tức và báo cáo công khai.
2. Dùng AI trích số liệu và viết thẻ insight.
3. Kiểm chứng bằng luật: mỗi số và mỗi thẻ phải có câu trích nguyên văn từ nguồn.
4. Xuất bản tin HTML, đẩy lên GitLab Pages.

Đang chạy tự động trên server nội bộ 3 ngày một lần. Bản tin gần nhất là số #6, ngày 19/12/2026.

## 2. Việc cần nhờ: nâng giá trị nội dung bản tin

Phần kỹ thuật đã chạy ổn: thu thập, trích số và kiểm chứng đều hoạt động. **Vấn đề là nội dung bị nhận xét là "chưa đủ giá trị".** Kiểm tra bản tin #6 cho thấy các lỗi sau:

- **Mỗi bài chỉ tóm tắt một tài liệu nguồn.** Lý do: `app/backend/dashboard.py` (`build_news`) gom thẻ theo từng file nguồn. Không bài nào ghép nhiều nguồn hay so sánh giữa các công ty.
- **Prompt cấm suy luận.** `INSTRUCTIONS` trong `src/mi/research_insights.py` cấm so sánh và giải thích nguyên nhân, nên kết quả chỉ là nhắc lại sự kiện.
- **Lặp và mất cân đối.** 6 trên 11 bài về Home Credit nhắc lại cùng một tỷ lệ nợ xấu.
- **Có tin cũ và tin vụn.** Một số tin từ năm 2024 được đưa như tin mới; có tin vụn kiểu ký hợp tác với trường đại học, giải thưởng; một số thẻ viết bằng tiếng Anh.

### Hướng đã bàn (mới ở mức ý tưởng, chưa sửa code)

- **Định hướng bằng KIT (Key Intelligence Topics).** KIT là các câu hỏi người đọc cần trả lời, viết bằng lời thường trong file markdown. Ví dụ: "Đối thủ có kịp kế hoạch lợi nhuận năm không?". Mỗi KIT gồm:
  - câu hỏi con;
  - dữ liệu cần;
  - phép tính;
  - điều kiện khi nào đáng viết;
  - cách viết, kèm ví dụ tiêu đề tốt và tiêu đề xấu;
  - bẫy cần tránh.

  Danh sách KIT hiện là phỏng đoán, cần hỏi người nhận xét hai câu:
  - Họ dùng bản tin để ra quyết định gì?
  - Tin đối thủ nào họ ước đã biết sớm hơn?
- **Thêm bước Phân tích** giữa bước trích số và bước xuất bản, chia ba vai:
  - **Analyst:** phần lớn là code tính toán, không dùng AI.
  - **Writer:** viết bài theo khung *Chuyện gì xảy ra → Vậy thì sao với Home Credit → Nên làm gì*.
  - **Critic:** kiểm nguồn, kiểm tính mới, kiểm nhãn suy luận.
- **Thư viện "skill" phân tích:** các công thức phân tích dùng lại được, chọn theo dữ liệu đang có. Ví dụ: tốc độ so với kế hoạch, tách nguyên nhân thay đổi nợ xấu, so sánh cùng kỳ.
- **Phản hồi 👍/👎** của người đọc dùng để điều chỉnh mức ưu tiên.

### Benchmark để định nghĩa "thế nào là tốt"

File `docs/benchmark/benchmark-claude-2026-12-20.md` gồm:
- một prompt dán thẳng cho Claude;
- 50 link nguồn đã thu thập;
- phiếu chấm 5 tiêu chí.

Mục đích là có một bản tin mẫu làm mục tiêu cho pipeline. Nên chạy prompt này trước, chấm kết quả, rồi mới sửa code.

### Mẫu output tham khảo

`samples/fe-ban-tin-insight-2026-12-17.html` là bản tin FE CREDIT **viết tay** ngày 17/12, dựng bằng `scripts/build_fe_insight_merged.py`. Bản này cho thấy kiểu nội dung mong muốn: bài ghép nhiều nguồn, có phép tính, có phần "vậy thì sao". Bố cục và giao diện giữ nguyên như bản tin gốc.

## 3. Cấu trúc thư mục

| Thư mục | Nội dung |
|---|---|
| `config/` | Cấu hình: nguồn (`sources.yaml`), công ty (`entities.yaml`), chỉ tiêu, model AI (`settings.yaml`) |
| `src/mi/` | Package pipeline: collector → intake → retrieval → extraction → validation → mapping → verify → publish, cùng `research_insights.py` (thẻ insight) và `eval/` |
| `app/` | `server.py`, `backend/dashboard.py` (dựng JSON và bài cho giao diện), `web/` (front end) |
| `scripts/` | `run_pipeline.py`, `run_scheduled.sh` (lượt chạy theo lịch), `make_site.py`, `publish_pages.py`, các script dựng bản tin FE |
| `docs/` | `BAN_GIAO.md` (vận hành, **đọc trước**), `KIEN_TRUC_HE_THONG.md` (kiến trúc), `presentation/`, `insight-packs/` (một gói insight viết tay đáng tham khảo), `benchmark/` |
| `eval/` | Bộ chuẩn (golden labels) và kết quả đánh giá |
| `vendor/tessdata` | Dữ liệu OCR |
| `library_sample.zip` | Text của 238 trang nguồn công khai, để thử mà không phải thu thập lại |
| `samples/` | Bản tin mẫu ngày 17/12 |

## 4. Những gì KHÔNG có trong gói

| Không có | Lý do | Muốn có thì |
|---|---|---|
| `var/` (khoảng 1,9 GB: state, các lượt chạy, file tải về, site đã build) | Dữ liệu thô, trong đó có file của FiinRatings | Chạy lượt mới để tạo lại, hoặc xin chủ dự án một bản copy state đã lọc |
| `.venv/` | Môi trường Python, tự cài lại được | `pip install -r requirements-python39.txt` |
| API key, `private/`, `.env`, file `.xlsx` | Bí mật | Dùng key gateway của riêng bạn |

## 5. Cài đặt và chạy thử

```bash
python3.9 -m venv .venv && .venv/bin/pip install -r requirements-python39.txt
export OPENAI_API_KEY=...            # key của bạn, không ghi vào file trong dự án
export HTTPS_PROXY=... HTTP_PROXY=... # nếu mạng cần proxy
.venv/bin/python scripts/run_pipeline.py check-config
.venv/bin/python scripts/run_pipeline.py sync --state-dir var/test/state --limit 2   # chạy thử trên state mới
```

- Gateway AI và model được đặt trong `config/settings.yaml`. Có thể đổi bằng biến môi trường `OPENAI_BASE_URL` / `OPENAI_MODEL`.
- Gọi AI tốn tiền, nên dùng `--limit` nhỏ khi thử.
- Chi tiết vận hành xem `docs/BAN_GIAO.md`.

## 6. Quy tắc bắt buộc (xem đủ trong `CLAUDE.md`)

- Không in, log hay commit API key.
- **FiinGroup là dữ liệu tuyệt mật:**
  - Không đưa file `.xlsx` nào vào pipeline, AI hay giao diện.
  - Không bỏ chặn `fiingroup.vn`.
  - Số liệu FiinRatings chỉ được dùng khi báo chí đã đăng, và phải ghi nguồn.
- Chỉ dùng nguồn công khai. Tôn trọng robots.txt và trang chặn bot (403), không tìm cách vượt qua.
- GitLab Pages chỉ nhận front end và JSON, qua `scripts/publish_pages.py`.
- Sửa `INSTRUCTIONS` của insight thì phải tăng `PROMPT_VERSION`. Sửa `validate()` thì phải tăng `VALIDATOR_VERSION`.
- Code viết tên biến và comment bằng tiếng Anh. Tài liệu cho người dùng viết bằng tiếng Việt. Pipeline phải chạy được trên Python 3.9.
