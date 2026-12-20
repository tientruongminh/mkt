# Kiến trúc hệ thống Market Intelligence (POC)

*Cập nhật 12/12/2026: sau làn 1 (Eval, Freshness, Insight-consistency), tổ chức lại thư mục và thêm tự đăng GitLab Pages. Tài liệu viết từ việc đọc code; số dòng có thể lệch nhẹ khi code đổi.*

Quy ước đường dẫn: mọi đường dẫn tính từ gốc dự án `demo-poc-market-intelligence/`. Package Python chính là [`src/mi/`](../src/mi), cấu hình nằm trong [`config/`](../config). Cấu trúc thư mục tổ chức lại ngày 12/12/2026.

---

## 1. Hệ thống làm gì

Hệ thống theo dõi các công ty tài chính tiêu dùng ở Việt Nam. Công ty chuẩn so sánh (benchmark) là Home Credit (`hc`); đối thủ đang bật là FE CREDIT (`fe`), HD SAISON (`hds`) và Mcredit (`mc`). Ngoài ra còn 11 đối thủ tạm tắt và 17 ngân hàng mẹ.

Mỗi lượt chạy làm 6 việc:

1. **Tìm nguồn công khai.** Trang tin CafeF/VietnamBiz, trang báo cáo thường niên, trang xếp hạng tín nhiệm, kết quả web search qua AI.
2. **Tải và lưu bản gốc** bất biến (PDF/HTML), có kiểm SSRF, robots và chống trùng.
3. **Bóc chữ và chia đoạn** (chunk), OCR khi cần. Mỗi đoạn được gán công ty mà nó nói tới.
4. **Lọc tài liệu.** ACCEPT / HOLD / REJECT bằng luật cố định, không dùng AI.
5. **Dùng AI trích hai loại sản phẩm:**
   - **Số liệu**: 9 chỉ tiêu như tỷ lệ nợ xấu, dư nợ, giải ngân, lợi nhuận trước thuế. Mỗi số kèm câu trích nguyên văn và vị trí trong đoạn. Code kiểm lại từng số rồi mới cho vào hàng chờ duyệt.
   - **Insight**: thẻ nhận định định tính bằng tiếng Việt. Mỗi thẻ kèm quote, và code xác minh quote có trong đoạn gốc.
6. **Xuất bản:**
   - dashboard HTML (chạy local hoặc bản tĩnh trên GitLab Pages);
   - bộ bảng Gold dạng Parquet để nạp lên Hadoop/Hive.

Nguyên tắc xuyên suốt:
- AI chỉ đề xuất, code kiểm chứng.
- Mọi quyết định đều ghi log kèm lý do (`decisions`).
- Bản gốc và các batch bằng chứng là *write-once*.
- Trạng thái tài liệu chỉ đi tới, không quay lui.

---

## 2. Bản đồ thư mục

```
demo-poc-market-intelligence/
├─ README.md                    Cách chạy, cấu trúc thư mục
├─ pyproject.toml, requirements-python39.txt
├─ config/                      settings / sources / entities / indicators / indicator_competitor .yaml
├─ src/mi/                      Package pipeline
│  ├─ core/        models, status, storage, stage, config, llm, decision_log, runlock
│  ├─ reference/   entities, indicators, registry (M2)
│  ├─ collector/   researcher, runner, web_discovery, monitored_pages, published, history, watchlist (M12)
│  ├─ intake/      intake, stage, baseline_loader, internal_loader, artifacts, report (M3)
│  ├─ retrieval/   access_check, fetcher, public_url, stage (M4)
│  ├─ extraction/  text_extract, ocr, chunker, stage (M5)
│  ├─ validation/  dedup, readability, doc_classify, entity_role, validator, ocr_review (M6)
│  ├─ coverage/    expectations, gaps, stage (M7)
│  ├─ mapping/     prefilter, classify, extract_figures, numbers, records, dict_proposals (M8)
│  ├─ verify/      checks, conflicts, review_queue (M9)
│  ├─ publish/     aggregate, ui_contract, sink, batch_files, snapshot, gitlab_trigger (M10)
│  ├─ eval/        build_golden, run, metrics (bộ đo chất lượng)
│  ├─ integration.py, auto_review.py, research_insights.py, insights.py (cũ), funnel.py
│  ├─ pipeline.py  Thứ tự stage + build_context
│  └─ __main__.py  CLI `python -m mi ...`
├─ app/
│  ├─ server.py                 Server local: API chạy pipeline, upload, phục vụ giao diện, tự đăng GitLab
│  ├─ backend/                  dashboard.py (dựng latest.json), editions, sqlite_export, storage, watch
│  ├─ update_data.py            Xuất latest.json cho đường notebook Hadoop
│  └─ web/                      market-intelligence.html/js, live.html/js, market-demo-config.js, logos/
├─ scripts/
│  ├─ run_pipeline.py           Điểm chạy pipeline (sync / run / collect ...)
│  ├─ run_end_to_end.py         Đường notebook: pipeline → Hadoop → UI
│  ├─ make_site.py              Đóng gói bản tĩnh vào var/site/
│  ├─ publish_pages.py          Đẩy var/site/ lên repo GitLab Pages
│  └─ run_live.ps1              Khởi động server (nạp key mã hóa từ private/)
├─ deploy/
│  ├─ hadoop_handoff/           hadoop_loader, existing_tables_loader, schema_hadoop.sql
│  ├─ sql/market_intelligence_v1.sql   Hợp đồng đọc Hive
│  ├─ contracts/                market_crawl.schema.json (chưa dùng)
│  ├─ notebook/                 Notebook đẩy UI lên GitLab (hệ thống chính)
│  └─ pages/                    Mẫu .gitlab-ci.yml + README cho repo GitLab Pages
├─ eval/golden/, eval/results/  Bộ chuẩn + kết quả chấm (A1)
├─ vendor/tessdata/             Dữ liệu ngôn ngữ OCR
├─ docs/                        Tài liệu này, presentation/kien-truc-he-thong.html
├─ var/                         (sinh tự động) live/ = STATE THẬT + runs + logs, site/ = bản tĩnh, pages/ = bản sao repo GitLab Pages
└─ private/                     (không đưa lên git) API key mã hóa
```

**Mở nhanh** (bấm để mở file hoặc thư mục):

- **Giao diện và server:**
  - [market-intelligence.html](../app/web/market-intelligence.html)
  - [market-intelligence.js](../app/web/market-intelligence.js)
  - [live.js](../app/web/live.js)
  - [app/web/logos/](../app/web/logos)
  - [app/server.py](../app/server.py)
  - [scripts/make_site.py](../scripts/make_site.py)
  - [deploy/pages/.gitlab-ci.yml](../deploy/pages/.gitlab-ci.yml)
  - [docs/presentation/kien-truc-he-thong.html](presentation/kien-truc-he-thong.html)
- **UI backend:**
  - [dashboard.py](../app/backend/dashboard.py)
  - [editions.py](../app/backend/editions.py)
  - [sqlite_export.py](../app/backend/sqlite_export.py)
  - [watch.py](../app/backend/watch.py)
  - [update_data.py](../app/update_data.py)
- **Điểm chạy:**
  - [run_pipeline.py](../scripts/run_pipeline.py)
  - [run_end_to_end.py](../scripts/run_end_to_end.py)
  - [mi/\_\_main\_\_.py](../src/mi/__main__.py)
  - [mi/pipeline.py](../src/mi/pipeline.py)
- **Cấu hình** ([thư mục config/](../config)):
  - [settings.yaml](../config/settings.yaml)
  - [sources.yaml](../config/sources.yaml)
  - [entities.yaml](../config/entities.yaml)
  - [indicators.yaml](../config/indicators.yaml)
  - [indicator_competitor.yaml](../config/indicator_competitor.yaml)
- **Package `mi`:**
  - [core/](../src/mi/core)
  - [reference/](../src/mi/reference)
  - [collector/](../src/mi/collector)
  - [intake/](../src/mi/intake)
  - [retrieval/](../src/mi/retrieval)
  - [extraction/](../src/mi/extraction)
  - [validation/](../src/mi/validation)
  - [coverage/](../src/mi/coverage)
  - [mapping/](../src/mi/mapping)
  - [verify/](../src/mi/verify)
  - [publish/](../src/mi/publish)
  - [eval/](../src/mi/eval)
  - [integration.py](../src/mi/integration.py)
  - [auto_review.py](../src/mi/auto_review.py)
  - [research_insights.py](../src/mi/research_insights.py)
  - [insights.py](../src/mi/insights.py)
  - [funnel.py](../src/mi/funnel.py)
- **Hadoop và SQL:**
  - [hadoop_handoff/](../deploy/hadoop_handoff)
  - [deploy/market_intelligence_v1.sql](../deploy/sql/market_intelligence_v1.sql)
- **Bộ chuẩn:**
  - [eval/golden/REVIEW.md](../eval/golden/REVIEW.md)
  - [labels.json](../eval/golden/labels.json)

---

## 3. Luồng chạy từ đầu đến cuối

### 3.1 Khi bấm "Chạy" trên UI (demo local)

```
Trình duyệt ──POST /api/run──▶ app/server.py (thread)
   └─ python scripts/run_pipeline.py sync --state-dir var/live/state --limit 2   (MI_AUTO_APPROVE=0)
        └─ mi.__main__ main → khoá collect.lock + run.lock
             ├─ [1] collect      collector.runner.run_collector → researcher.search → intake.submit
             ├─ [2] pipeline.run_all (mỗi stage nhặt tài liệu theo DocStatus):
             │     intake → retrieval → extraction → validation → coverage → mapping → verify → publish
             ├─ [3] research_insights.run      (AI viết thẻ insight)
             ├─ [4] funnel.record              (thống kê lượt chạy)
             └─ [5] run_summary.json
        ├─ (nếu MI_AUTO_APPROVE=1) auto_review.run + publish lần 2
        ├─ export_review → review.json, source_history.json
        ├─ mi export → completed.json
        └─ mi.publish.batch_files → gold/ (Parquet)
   └─ server.export_local → dashboard.py → var/live/runs/<id>/data/latest.json + editions.json (nhãn "Mới")
   └─ scripts/publish_pages.py → var/site/ → var/pages/ (repo GitLab Pages) → push
Trình duyệt ◀─ live.js poll /api/logs mỗi 800 ms, tô 5 bước; xong thì tải lại latest.json
```

### 3.2 Vòng đời một tài liệu (`DocStatus`)

```
SUBMITTED ─intake→ QUEUED ─retrieval→ FETCHED ─extraction→ EXTRACTED ─validation→ ACCEPTED ─mapping→ MAPPED ─verify→ VERIFIED ─publish→ PUBLISHED
                     │                                                    ├→ HELD     (chờ người / insight vẫn đọc được nếu chỉ "subject_requires_review")
                     └→ NOT_ACCESSIBLE                                    └→ REJECTED (trùng, rỗng)
```

Tài liệu đã xử lý vẫn được tải lại khi collector thấy URL cần kiểm lại. Khi đó `retrieval_refresh` được ghi và tài liệu quay về QUEUED. Nếu nội dung không đổi, tài liệu giữ trạng thái cũ.

### 3.3 Ba đường chạy

| Đường | Lệnh | Lưu trữ | Gold |
|---|---|---|---|
| Demo local | [`app/server.py`](../app/server.py) hoặc `run_pipeline.py sync` | SQLite + file trong state dir | `<state>/gold` (LocalFiles) |
| Bản tĩnh | [`make_site.py`](../scripts/make_site.py), rồi [`publish_pages.py`](../scripts/publish_pages.py) push `var/site/` lên repo Pages (tự động sau mỗi lượt) | Không cần chạy pipeline | Không |
| Notebook Hadoop | [`run_end_to_end.py`](../scripts/run_end_to_end.py) | Metadata vẫn ở SQLite local | Upload Parquet lên HDFS và add partition Hive |

`storage.backend: hadoop` **chưa tồn tại**: `HiveMetadataStore` và `HdfsObjectStore` chỉ là stub. Hadoop chỉ nhận dữ liệu export ra.

---

## 4. Nền tảng chung (`mi/core`)

| Thành phần | File | Ghi chú |
|---|---|---|
| Model dữ liệu | [`core/models.py`](../src/mi/core/models.py) | `Document`: id, url, status, `how_found`, `claimed` (thông tin intake khai báo), `entity_ids`, `validation`, `reason_codes`, `file_version_id`... Ngoài ra có `Chunk`, `CandidateFigure`, `VerifiedFact`, `Decision` (frozen; actor `code` / `ai:` / `human:`). |
| Enum | [`core/status.py`](../src/mi/core/status.py) | `DocStatus`, `FigureDecision` (approved / under_review / excluded), `ValueType`, `EmptyCellReason`... |
| Lưu trữ | [`core/storage.py`](../src/mi/core/storage.py) | [`SqliteMetadataStore`](../src/mi/core/storage.py): bảng append-only `records(revision, collection, key, payload)`. `put_record` chỉ ghi khi payload đổi. `get_record` trả bản mới nhất. `transaction()` dùng `BEGIN IMMEDIATE`. [`LocalObjectStore`](../src/mi/core/storage.py) ghi file write-once (temp, fsync, rồi `os.link`). Thêm bảng mới chỉ cần đặt tên collection mới. |
| Khung stage | [`core/stage.py`](../src/mi/core/stage.py) | [`RunContext`](../src/mi/core/stage.py) (settings, reference, store, objects, log, llm, run_id). [`Stage.run`](../src/mi/core/stage.py): với mỗi tài liệu đúng trạng thái `consumes`, mở transaction, gọi `process()`, rồi [`integration.checkpoint`](../src/mi/integration.py), rồi ghi `checkpoints`. **Lỗi ở một tài liệu sẽ dừng cả stage.** |
| Cấu hình | [`core/config.py`](../src/mi/core/config.py) | Đọc YAML. Gộp `watch_overrides.yaml` (nút "Đề xuất theo dõi" trên UI) vào entities/indicators. |
| AI | [`core/llm.py`](../src/mi/core/llm.py) | `complete(prompt_id, inputs, contains_internal_data=False)` gọi gateway tương thích OpenAI (`/chat/completions`, JSON mode, 120 s); Anthropic là lựa chọn thay thế. `search_web` gọi `/responses` với tool `web_search` và chỉ lấy `url_citation`. Từ chối mọi dữ liệu nội bộ. **Không có retry, cache hay trần chi phí ở tầng này**: cache nằm ở từng module. |
| Nhật ký quyết định | [`core/decision_log.py`](../src/mi/core/decision_log.py) | [`ctx.log.record(stage, id, outcome, reason, **extra)`](../src/mi/core/decision_log.py) ghi vào `decisions`. |
| Khoá chạy | [`core/runlock.py`](../src/mi/core/runlock.py) | File `<state>/<job>.lock` tạo bằng `O_EXCL`. Khoá cũ hơn 12 giờ bị thay. Nếu bị khoá, mã thoát là 3. |

---

## 5. Từng phần của pipeline

### 5.1 Reference (M2): danh mục chuẩn
- **Làm gì:** nạp danh sách công ty, chủ đề, chỉ tiêu, hồ sơ so sánh và nguồn vào một `Reference`. Khớp tên công ty trong văn bản.
- **File:** [`reference/entities.py`](../src/mi/reference/entities.py), [`indicators.py`](../src/mi/reference/indicators.py), [`indicator_competitor.py`](../src/mi/reference/indicator_competitor.py), [`registry.py`](../src/mi/reference/registry.py).
- **Khớp tên công ty:**
  - `folded()` bỏ dấu, chuyển đ thành d, chuyển chữ thường;
  - `entity_pattern` tạo regex theo tên + tên pháp lý + alias, ưu tiên tên dài, có ranh giới từ;
  - `mention_matches` bỏ các match nằm lọt trong match dài hơn.
- **Kiểm chéo:** [`Reference.check()`](../src/mi/reference/registry.py) yêu cầu đúng một benchmark, ngân hàng mẹ phải tồn tại, chủ đề và chỉ tiêu phải khớp nhau.
- **Điểm yếu:**
  - alias ngắn dễ khớp nhầm;
  - overlay từ UI có thể đổi role/active của công ty mà không ai duyệt;
  - `reliability_tier` của nguồn không được dùng.

### 5.2 Collector (M12): tìm link
- **Làm gì:** gom link ứng viên, chấm điểm, chia suất (slot) rồi gửi vào intake. AI không được tự bịa URL: chỉ dùng link thực sự quan sát được.
- **Nguồn link** ([`researcher.search`](../src/mi/collector/researcher.py)):
  1. [`web_discovery.discover`](../src/mi/collector/web_discovery.py): 7 `entry_pages` (trang báo cáo thường niên, trang xếp hạng). Chỉ nhận nguồn `access: free` đã đăng ký, tôn trọng robots.txt, chỉ lấy link `.pdf` hoặc link tải báo cáo.
  2. [`monitored_pages.discover`](../src/mi/collector/monitored_pages.py): 10 trang chuyên mục CafeF/VietnamBiz. Lọc bằng `include_pattern` / `title_pattern`, tối đa 10 link mỗi trang. Ghi `web_search_sources` để retrieval chấp nhận các link này.
  3. Web search qua AI: `query_plan` tạo cho mỗi công ty một truy vấn "report" và một truy vấn "Tin tức … từ ngày dd/mm đến ngày …", cộng 2 chủ đề ngành. Kết quả cache 6 giờ theo hash của truy vấn.
  4. **Backlog** (`link_backlog`): link chưa dùng ở lượt trước. Tin giữ 7 ngày, báo cáo 90 ngày.
- **Ngày đăng** ([`published.py`](../src/mi/collector/published.py), không dùng AI):
  - nguồn theo độ tin: URL, rồi HTML meta / JSON-LD / `<time>`, rồi chữ trang 1–2 của PDF, rồi metadata PDF, rồi header `Last-Modified`;
  - `fill` GET tối đa 120 trang để lấy ngày;
  - tin cũ hơn `news_lookback_days` (6) bị loại với log `collector … stale`.
- **Chấm điểm và chọn:**
  - `score_news`: độ mới, nguồn uy tín, tên công ty trong tiêu đề, từ khoá sự kiện; tin không có ngày bị −2.
  - `score_report`: đuôi `.pdf`, từ khoá báo cáo, năm gần đây, công ty có gap; bị phạt nếu cùng `report_key` đã đọc.
  - `slot_quota` / `pick_slots`: suất tin 50%, báo cáo 35%, gap 15%; suất trống được nhường cho luồng khác.
  - `pick_new`: loại biến thể ngôn ngữ (`/vi/` và `/en/`); loại link trùng dung lượng khi cùng host hoặc cùng `report_key`.
- **Lịch sử URL** ([`history.py`](../src/mi/collector/history.py)):
  - `observe` ghi `source_history`;
  - `checked` đặt lịch kiểm lại: 7 ngày; lỗi tạm thời thì backoff từ 6 giờ; lỗi 404/410 thì 365 ngày;
  - `due` trả tối đa 3 URL cần kiểm lại mỗi lượt.
- **runner.py:**
  - `run_collector`: backfill ngày PDF, rồi `search`, rồi `_submit_links` vào intake (`how_found=collector:<run>`);
  - `coverage.gaps.record_search` ghi `search_attempts`.
- **Config:** khối `collector:` trong [`settings.yaml`](../config/settings.yaml) (history, monitor_pages, slots, backlog_days, trusted_news_hosts, news_event_terms, max_documents 12, web_search...).
- **Điểm yếu:**
  - danh sách CORE {hc, fe, hds, mc} viết cứng trong code;
  - truy vấn có ngày nên cache chỉ dùng lại được trong cùng ngày;
  - regex năm chỉ phủ 2010–2029;
  - không bao giờ ghi kết quả `not_found`;
  - `response["attempts"]` là code chết;
  - `_fetch_robots` không kiểm SSRF.

### 5.3 Intake (M3): cửa vào duy nhất
- **File:** [`intake/intake.py`](../src/mi/intake/intake.py), [`stage.py`](../src/mi/intake/stage.py), [`baseline_loader.py`](../src/mi/intake/baseline_loader.py), [`internal_loader.py`](../src/mi/intake/internal_loader.py), [`artifacts.py`](../src/mi/intake/artifacts.py), [`report.py`](../src/mi/intake/report.py).
- **`normalise_url`:** chỉ nhận http(s); bỏ `utm_*`, `fbclid`, `gclid` và fragment; host chuyển sang IDNA chữ thường.
- **`submit`:** id = `doc-` + sha256(`is_internal:url`)[:24]. Nếu URL đã có, ghi `repeat_submission` và **không cập nhật claims**.
- **[`IntakeStage`](../src/mi/intake/stage.py):** SUBMITTED → QUEUED, gán `access` và `publisher` theo [`sources.yaml`](../config/sources.yaml) (khớp hậu tố domain dài nhất).
- **Nguồn khác:**
  - manifest CSV (`baseline_loader`);
  - tài liệu nội bộ (`internal_loader`, `is_internal=True`, không bao giờ gửi AI);
  - upload từ UI (`public_upload`).
- **Điểm yếu:** tìm tài liệu trùng bằng cách quét toàn bộ `all_documents()` (O(N)).

### 5.4 Retrieval (M4): tải bản gốc
- **[`access_check.check`](../src/mi/retrieval/access_check.py):**
  - file local thì OK;
  - nguồn trả phí thì `source_access_restricted`;
  - nguồn chưa đăng ký và không có trích dẫn web search thì `source_not_registered`.
- **[`fetcher.download`](../src/mi/retrieval/fetcher.py):**
  - timeout 30 s; `PublicRedirects` chặn chuyển hướng sang host lạ; `check_public_url` chỉ cho https:443 và IP công khai;
  - giới hạn 256 MB, đọc hết vào RAM;
  - PDF nhận theo magic bytes, không được mã hoá;
  - HTML bị loại nếu là trang chặn (captcha, login, 404) hoặc nếu link `.pdf` trả về HTML.
- **Chống trùng:**
  - digest của HTML tính trên nội dung chính (bỏ khung trang);
  - digest giống phiên bản trước thì `unchanged`;
  - digest giống tài liệu khác (`content_index`) thì REJECTED `duplicate_content`.
- **Ghi:** `originals/{sha256}`, `file_versions["{doc}-{sha}"]` (kèm `http_last_modified`), `retrieval_results`.
- **Phân loại lỗi** (`classify_failure`): permanent (404/410), transient (429, 5xx, timeout), other.

### 5.5 Extraction (M5): bóc chữ và chia đoạn
- **[`text_extract.extract_pdf`](../src/mi/extraction/text_extract.py):**
  - TOC dùng làm `section_path`;
  - chữ lặp lại ở ≥30% số trang bị coi là boilerplate;
  - OCR khi trang ít chữ hoặc chữ lỗi mà có ảnh lớn (Tesseract `vie+eng`, 220 dpi);
  - bảng native và bảng heuristic từ OCR;
  - lấy ngày PDF.
- **`extract_html`:** lấy main/article/body; h1–h4 tạo mục; p/li/figcaption thành khối; giữ bảng.
- **[`chunker.chunk`](../src/mi/extraction/chunker.py):**
  - id `{version}:p{page}:{n}`; loại đoạn: paragraph, note, table, chart;
  - `resolve_subject`: nhắc đúng một công ty thì gán công ty đó; báo cáo hợp nhất thì gán nhà phát hành; nếu không thì theo heading. Kết quả lưu vào `inherited_entity_id`;
  - `scope` nhận ba giá trị: consolidated / bank_only / standalone.
- **Ghi:** batch bất biến `mi-evidence/chunks/{id}.json`, record `chunks`, và evidence.
- **Điểm yếu:**
  - không giới hạn số trang;
  - OCR toàn trang chậm;
  - có vài luật tách câu "may đo" cho đúng một số tài liệu cụ thể;
  - lỗi bóc chữ vẫn trả EXTRACTED, rồi validator mới HOLD.

### 5.6 Validation (M6): ACCEPT / HOLD / REJECT
- **Bước kiểm:** `dedup` (sha giống tài liệu đã duyệt), `readability` (số trang đọc được, trang OCR), `doc_classify` (tiêu đề, kỳ, loại nguồn từ claims hoặc registry), [`entity_role.detect`](../src/mi/validation/entity_role.py) (đếm `inherited_entity_id` theo chunk).
- **[`validator.decide`](../src/mi/validation/validator.py):** luật đầu tiên khớp sẽ quyết định.

| Thứ tự | Điều kiện | Kết quả |
|---|---|---|
| 1 | Trùng tài liệu đã duyệt | REJECT `exact_duplicate` |
| 2 | Lỗi bóc chữ | HOLD |
| 3 | Không có trang đọc được | HOLD `no_readable_evidence`, hoặc REJECT `empty_document` |
| 4 | Chỉ có trang OCR | HOLD `ocr_only_requires_review` |
| 5 | Không xác định được chủ thể, hoặc công ty khai báo không khớp | HOLD `subject_requires_review` |
| 6 | Còn lại | ACCEPT `readable_subject_confirmed` |

- **[`ocr_review.approve`](../src/mi/validation/ocr_review.py):** người duyệt mở khoá tài liệu đang HOLD vì OCR (actor `human:<tên>`).
- **Điểm yếu:**
  - tin về công ty không theo dõi bị HOLD; researcher lại dựa vào nhóm này để "phát hiện công ty mới";
  - chưa có lọc độ liên quan (off-topic), chưa có near-duplicate, chưa có `freshness`. Ba việc này thuộc B1.

### 5.7 Coverage (M7): ô trống và gap
- **Đầu vào:** [`expectations.expected_documents`](../src/mi/coverage/expectations.py) lấy 10 báo cáo kỳ vọng trong `coverage.expected_reports`.
- **[`gaps.compare`](../src/mi/coverage/gaps.py):** so kỳ vọng với tài liệu thực có, ra danh sách gap. `send_to_collector` ghi gap để slot `gap` của collector dùng.
- **`empty_cells`:** lý do cho từng ô trống trên UI (not_searched, not_accessible, under_review...).
- **Điểm yếu:**
  - `NO_DISCLOSURE_FOUND` không bao giờ xảy ra (không có `not_found`);
  - `NOT_YET_DUE` không dùng vì chưa có `due_on`;
  - tin tức không lấp được gap vì không có kỳ báo cáo.

### 5.8 Mapping (M8): AI trích số liệu
- **Lọc đoạn** ([`prefilter.select`](../src/mi/mapping/prefilter.py)): chỉ gửi đoạn có từ chỉ tiêu và công ty. Trọng số = chỉ tiêu ×3 + số lượng con số + 4 nếu là bảng. Tối đa 40 đoạn; nếu tài liệu chỉ nói về một công ty, có thêm 10 đoạn dự phòng (`fallback`).
- **Prompt** `mapping.figures.v1` ([`extract_figures.py`](../src/mi/mapping/extract_figures.py)): gửi từng chunk kèm danh mục công ty và chỉ tiêu.
  - AI trả `figures[]`: metric, company, raw_value, raw_unit, quote, period, comparison...
  - AI trả thêm `other_metrics[]`: các chỉ tiêu ngoài danh mục, dùng làm gợi ý.
- **Kiểm đề xuất** (`_proposal`):
  - quote phải xuất hiện đúng một lần trong chunk;
  - [`numbers.parse`](../src/mi/mapping/numbers.py) chuẩn hoá đơn vị (%, tỷ VND, số lượng) và xử lý dấu chấm/phẩy kiểu Việt.
- **Cache:** `model-responses/<stable_id(prompt, inputs)>`. Đổi prompt là cache mất hiệu lực. Có 1 lần retry khi lỗi mạng.
- **Ghi:** batch `candidates`, `mapping_stats`, `metric_suggestions`, `mapping_proposal_errors`.
- **Điểm yếu:**
  - AI trả JSON hỏng làm hỏng cả lượt chạy;
  - trần 40 đoạn có thể bỏ sót số;
  - đơn vị "vnd" trơn bị nhân 1e-9, nên đọc nhầm đơn vị sẽ lệch thang mà không báo;
  - không gửi ngữ cảnh bảng (tiêu đề cột, dòng đơn vị). Việc này thuộc C1.

### 5.9 Verify (M9): code kiểm từng số, không tự duyệt
- **[`checks.assess`](../src/mi/verify/checks.py)** trả một trong ba kết quả:
  - **Exclude** khi: chủ thể khác công ty; NPL không chuẩn; lợi nhuận sau thuế bị gán vào trước thuế; tỷ lệ thay vì số tiền; số kế hoạch/mục tiêu; số khách hàng; số phái sinh.
  - **Review** khi: không định vị được quote; đơn vị lệch; NPL ngoài 0–100; kỳ không khớp (FY phải từ 01-01 đến 12-31...); thiếu cơ sở so sánh; bảng/biểu đồ chưa rõ dòng-cột; OCR...
  - **Candidate** khi không có lý do nào.
- **[`conflicts.detect`](../src/mi/verify/conflicts.py):** cùng công ty, chỉ tiêu và kỳ mà giá trị khác nhau thì gắn cờ. Thuật toán O(N²) vì so với toàn bộ lịch sử.
- **[`review_queue.route`](../src/mi/verify/review_queue.py):** mọi số không bị Exclude đều vào UNDER_REVIEW, kèm `analyst_approval_required` và các lý do "confirm_*".
- **Ghi:** batch `decisions`. [`integration.checkpoint`](../src/mi/integration.py) chép sang `figure_decisions` / `verification_decisions`.

### 5.10 Integration và Auto-review
- **[`integration.py`](../src/mi/integration.py):**
  - `_source_kind` gán `value_type` (audited / company / parent / rating / press / unverified...);
  - `revise` cho người duyệt đổi quyết định qua CLI `mi review` (kiểm đúng `decision_id` và phiên bản file).
- **[`auto_review.py`](../src/mi/auto_review.py)** (`REVIEWER=auto-review-v1`):
  - số liệu: Candidate chỉ còn các lý do "confirm_*" thì được tự duyệt;
  - insight: quote `locate()` được trong chunk, đúng trang và đúng sha256 thì được tự duyệt.
- **Lưu ý môi trường:** [`run_pipeline.py`](../scripts/run_pipeline.py) mặc định `MI_AUTO_APPROVE=1`; server demo đặt `0`.
- **Điểm yếu:**
  - tự duyệt luôn cả những số được đánh dấu "cần xác nhận gross/net, mẫu số NPL";
  - Gold không phân biệt duyệt bởi người hay bởi máy;
  - nếu tự duyệt một số có `value_type` press/unverified, **publish sẽ lỗi cả stage**.

### 5.11 Research insights: AI viết thẻ nhận định (đường chính)
- **File:** [`research_insights.py`](../src/mi/research_insights.py). Chạy sau `run_all` nếu lượt chạy thành công.
- **Chọn đoạn** (`select_passages`):
  - nhận tài liệu ACCEPTED trở lên, hoặc HELD chỉ vì `subject_requires_review`;
  - đoạn dài ≥60 ký tự; khoảng một nửa suất dành cho đoạn "phát triển" (sản phẩm, hợp tác, vốn...).
  - Mỗi batch ≤16 đoạn và ≤18.000 ký tự; tối đa 4 luồng song song.
- **AI trả** `insights[]`: chunk_id, company, `lender_evidence`, indicator, headline, summary, quote, period, period_evidence.
- **`validate`:**
  - quote phải `locate()` được trong đoạn (cho phép lệch dấu nháy, gạch nối, khoảng trắng);
  - công ty phải được nhắc trong đoạn, hoặc là chủ thể kế thừa, hoặc tài liệu là báo cáo của chính công ty đó;
  - công ty mới phải có bằng chứng người cho vay, khi đó nhận id `discovered-<hash>`;
  - chỉ tiêu lạ nhận id `discovered-<hash>`, chủ đề `other`.
- **Version và cache** (A3):
  - `cache_id` tính theo phiên bản bóc chữ, file version, dictionary và danh sách chunk;
  - phản hồi thô của AI lưu ở `research-responses/`;
  - đổi `VALIDATOR_VERSION`: chạy lại validate mà **không gọi AI** (log `REVALID`);
  - đổi prompt: batch thành "stale" và chỉ được làm mới khi chạy `--refresh-stale`.
- **Ghi:** `research_insights` (status `under_review`), `research_insight_runs`, `research_insight_errors`.
- **Điểm yếu:**
  - thẻ insight mới **không vào bảng Gold `insights`**: Gold vẫn lấy từ [`insights.py`](../src/mi/insights.py) cũ (`insight_decisions`), còn thẻ mới chỉ đi Hadoop qua `review.json`;
  - trùng sự kiện giữa các bài (B2 sẽ gom);
  - id công ty "discovered" là hash của tên, nên mỗi cách viết khác thành một công ty khác;
  - giới hạn summary: prompt nói 500, validator cho tới 900.

[`insights.py`](../src/mi/insights.py) (cũ, chỉ chạy bằng CLI `mi insights`): chỉ đọc PDF, prompt `insights.public.v2`, duyệt tay. Đây là nguồn duy nhất của bảng Gold `insights`. Nó trùng khái niệm với đường chính, nên cần hợp nhất.

### 5.12 Publish (M10): edition và Gold
- **[`aggregate.build_cells`](../src/mi/publish/aggregate.py):** chỉ lấy số **approved**, đúng file version và dictionary hiện tại, kỳ ≥ `period_from` (FY2023).
  - Cùng ô (công ty, chỉ tiêu, kỳ) mà khác giá trị thì đưa vào `publication_review` ("conflicting approved disclosures").
  - `_evidence` kiểm nghiêm: value_type phải thuộc {audited, company, parent, rating}; quote khớp offset; trang PDF hợp lệ; sha256 bản gốc khớp.
- **[`ui_contract.build_tables`](../src/mi/publish/ui_contract.py):** dựng 12 bảng (obs, docs, companies, lineage, empty_cells, insights...) và tự kiểm liên kết giữa chúng.
- **[`sink.write_tables`](../src/mi/publish/sink.py):** `batch_id = pilot-<sha256 nội dung>`, idempotent; trỏ `publication.current`.
- **[`batch_files.publish`](../src/mi/publish/batch_files.py):** ghi `gold/v1/releases/<uuid>/<bảng>/part-0.parquet`, rồi commit marker sau cùng.
  - Quan sát (observation) **bắt buộc có nguồn PDF**.
  - Insight phải có người duyệt và `review_id`.
- **Điểm yếu:**
  - một số approved không qua được `_evidence` làm **hỏng cả publish** thay vì chỉ giữ lại số đó;
  - số approved từ HTML qua được aggregate nhưng làm hỏng bước Gold.

### 5.13 Funnel và Eval (A1)
- **[`funnel.py`](../src/mi/funnel.py):** sau mỗi sync, đếm theo `run_id`: link → tải → ACCEPT/HOLD/REJECT (kèm top lý do) → mapping → Candidate/Review/Exclude → insight. Kết quả ghi `run_funnel` và khối `funnel` trong `run_summary.json`, kèm dòng log `funnel DONE`. Hạn chế: funnel chạy trước auto-review nên `auto_approved` luôn bằng 0.
- **[`mi.eval`](../src/mi/eval):**
  - `build_golden` chọn bộ chuẩn: 19 PDF + HTML + bài gây nhiễu, kèm nhãn **nháp** sinh từ output hiện tại;
  - `run` chạy các stage trên state tạm, với [`BudgetLLM`](../src/mi/eval/run.py) (mặc định 0 lượt AI mới, dùng cache);
  - `metrics` tính P/R cho công ty, độ liên quan, ngày, số liệu và insight. Kết quả ghi [`eval/results/*.json`](../eval/results).
  - **Chỉ số chỉ có nghĩa sau khi người dùng xác nhận nhãn** trong [`REVIEW.md`](../eval/golden/REVIEW.md).

### 5.14 Lớp UI, server, bản tĩnh
- **[`app/server.py`](../app/server.py):**
  - **API GET:** `/api/run`, `/api/editions`, `/api/logs`, `/runs/<id>/{run.log, latest.json, review.json, source_history.json, batch.json}`, evidence, asset, `logos/*`.
  - **API POST:**
    - `/api/run` chạy sync trong thread;
    - `/api/upload` nhận PDF/HTML ≤64 MB (kiểm magic bytes, header `X-MI-Public-Document`);
    - `/api/watch` ghi `watch_overrides.yaml`.
  - POST phải đúng Host/Origin và có header `X-MI-Demo: local`.
  - Chạy xong thì `export_local` dựng dữ liệu cho UI, rồi `publish_pages` tự đăng lên GitLab (xem 5.16).
  - `--once`: chạy một lượt từ dòng lệnh rồi thoát, dùng cho lịch chạy tự động sau này.
  - Log mỗi lượt ở `var/live/logs/<run id>.log`; kết quả ở `var/live/runs/<run id>/`.
- **[`app/backend/dashboard.py`](../app/backend/dashboard.py):** dựng `latest.json` gồm các khối topics, companies, records, cells, signals, news, documents, watch, ops, quality, run_edition.
  - Records dedup theo (công ty, chỉ tiêu, kỳ, giá trị, đơn vị).
  - Ô chọn theo thứ tự approved > scope > evidence.
  - Tin tức lấy từ `source_history`; công ty của tin chỉ đoán từ tiêu đề.
  - Bài viết gom theo sha256; `_merge_repeated_points` gộp ý lặp.
- **[`editions.py`](../app/backend/editions.py):** sổ edition. Nhãn "Mới" là mục chưa có trong edition trước. Lỗi đã biết: dựa vào `first_seen_at` nên bài cũ vẫn có thể bị gắn "Mới". B2 sẽ sửa.
- **[`market-intelligence.js`](../app/web/market-intelligence.js):**
  - các route `#home`, `#news`, `#data/indicator/<id>`, `#data/company/<id>`, `#sources`;
  - drawer bằng chứng; tìm kiếm không dấu;
  - logo công ty qua `logo(id)` (file trong [`logos/`](../app/web/logos), nếu không có thì huy hiệu chữ cái);
  - chế độ tĩnh với `window.MI_STATIC` và `window.MI_DATA`.
- **[`live.js`](../app/web/live.js):** đọc log định dạng `  {stage:<11} {TAG:<8} key=value`, ánh xạ thành 5 bước tiến độ. Bước 5 "Lên bản tin" gồm cả dòng `pages` (đăng lên GitLab).
- **Bản tĩnh:** xem 5.16.
- **Điểm yếu:**
  - `/api/watch` ghi cấu hình mà không cần khoá;
  - biến toàn cục `CORE_ORDER` không an toàn khi chạy nhiều luồng;
  - lượt upload không vào sổ edition;
  - link `#brief` không có route;
  - có code chết (`matrix()`, `showTip`); các file cũ (`index.html`, `output.*`, `demo*.js`, `schema.js`, `ui/public/`, `RUN_LIVE.md`) đã chuyển ra `market intell_v2/_old/`;
  - bản tĩnh publish cả dữ liệu đang chờ duyệt (người dùng chọn hiện kèm nhãn "Chờ duyệt");
  - không có API key trong môi trường thì server dừng chờ nhập key, nên lịch chạy tự động phải luôn đặt `OPENAI_API_KEY`.

### 5.15 Hadoop handoff
- **[`run_end_to_end.py`](../scripts/run_end_to_end.py):**
  - chạy pipeline, rồi ghi `pipeline_ready.json` (SHA-256);
  - [`HadoopLoader.load_gold`](../deploy/hadoop_handoff/hadoop_loader.py) upload Parquet lên `HDFS_ROOT/v1/...` và `ALTER TABLE ADD PARTITION`;
  - `load_review` biến `review.json` thành 3 bảng review.
- **[`ExistingTablesLoader`](../deploy/hadoop_handoff/existing_tables_loader.py):** chỉ ghi vào bảng đã có sẵn (prefix mặc định đang viết cứng theo một người dùng cụ thể).
- **SQL:**
  - [`deploy/market_intelligence_v1.sql`](../deploy/sql/market_intelligence_v1.sql): 6 bảng Gold + view `mi_observation_sources_v1`;
  - [`hadoop_handoff/schema_hadoop.sql`](../deploy/hadoop_handoff/schema_hadoop.sql): thêm 3 bảng review, LOCATION `catalog/`;
  - hai file **không thống nhất** về LOCATION.
- **Khoá:** `end_to_end.lock` không có hạn tuổi. Nếu kernel chết giữa chừng, phải xoá tay.
- **Lưu ý:** sau khi tổ chức lại thư mục, `run_end_to_end` nhận gốc dự án làm `root`, `update_data.py` xuất ra `var/notebook-public/`. Đường này **chưa chạy thử lại** trên Jupyter.

### 5.16 Đăng GitLab Pages (tự động sau mỗi lượt)
- **Mục đích:** người xem mở bản tin trên GitLab Pages, không cần máy chạy pipeline. GitLab **chỉ nhận giao diện và JSON**, không nhận code hay dữ liệu thô.
- **Luồng:**
  1. [`app/server.py`](../app/server.py) chạy xong một lượt (không áp dụng cho lượt upload), gọi [`scripts/publish_pages.py`](../scripts/publish_pages.py) `--run <id>`.
  2. [`scripts/make_site.py`](../scripts/make_site.py) dựng `var/site/`:
     - chép HTML/JS/logo từ `app/web/`;
     - lấy `latest.json` của lượt đó;
     - đổi link evidence sang link gốc công khai;
     - **bỏ mọi mục từ nguồn không có `access: free`** trong [`sources.yaml`](../config/sources.yaml) (FiinGroup là `paid_demo` nên không bao giờ lên trang);
     - bật chế độ tĩnh (`window.MI_STATIC`).
  3. `publish_pages` thay `site/` trong `var/pages/` (bản sao repo GitLab), chép kèm `.gitlab-ci.yml` và README từ [`deploy/pages/`](../deploy/pages), rồi `git commit` và `git push`. Dữ liệu không đổi thì không push.
  4. Job `pages` trên GitLab chép `site/` thành `public/`, trang cập nhật sau khoảng 1 phút.
- **Repo:** `git.homecredit.net:Trang.NguyenTH39/Market-Intelligent-demo`. Push qua SSH key `id_ed25519_homecredit`, cấu hình riêng cho repo này (`core.sshCommand`).
- **CI:** không ghi `image:` vì runner nội bộ ở nhiều vùng với registry khác nhau và bị chặn Docker Hub; dùng image mặc định của runner.
- **Tắt / chạy tay:** `MI_PUBLISH_PAGES=0` để tắt; `python scripts/publish_pages.py [--no-push]` để chạy tay.
- **Lỗi khi đăng** (mạng, SSH) chỉ ghi `pages STOPPED` trong log; lượt chạy vẫn tính là xong.
- **Kiểm chứng 12/12/2026:** lượt `cbf82b93` trên state thật chạy hết 14 bước trong 5 phút, tạo bản tin #15 và push thành công.

---

## 6. Các collection chính trong store

| Collection | Ai ghi | Ai đọc |
|---|---|---|
| `documents` | intake, mọi stage, runner, ocr_review | hầu hết |
| `decisions` | mọi stage (`ctx.log.record`) | ui_contract, funnel |
| `checkpoints` | Stage.run, publish, ocr_review | funnel |
| `file_versions` | fetcher, extraction, validation | researcher, aggregate, insights |
| `chunks` | extraction | integration, aggregate |
| `source_history`, `source_checks` | collector.history, published, fetcher | researcher, dashboard (tin tức), export_review |
| `link_backlog` | history (keep/drop, có tombstone) | researcher |
| `web_search_queries` / `_cache` / `_sources` | researcher, monitored_pages | researcher, access_check, fetcher |
| `retrieval_results`, `retrieval_refresh` | retrieval, runner | coverage, access_check |
| `search_attempts`, `coverage` | runner, coverage | coverage, collector |
| `mapping_stats`, `metric_suggestions`, `mapping_proposal_errors` | mapping | `__main__`, funnel, review.json |
| `figure_decisions`, `verification_decisions`, `candidates` | integration | aggregate, auto_review, funnel, dashboard |
| `research_insights`, `research_insight_runs`, `research_insight_errors` | research_insights, auto_review | dashboard, funnel, researcher |
| `insight_decisions`, `insight_runs` | insights.py (cũ) | Gold insights |
| `publication_tables`, `publication_batches`, `publication`, `publication_runs` | publish | export, batch_files |
| `runs`, `stage_results`, `run_funnel` | `__main__`, pipeline, funnel | funnel, UI |

**Object store (write-once):**
- `originals/{sha256}`
- `evidence/{version}/{sha}.json`
- `mi-evidence/{chunks, candidates, decisions}/…`
- `mi-evidence/model-responses/…` (cache mapping)
- `mi-evidence/research-responses/<id>/…` (phản hồi thô của insight)

---

## 7. Cấu hình và biến môi trường

| File | Nội dung chính |
|---|---|
| [`settings.yaml`](../config/settings.yaml) | `project` (owner hc, `period_from` FY2023), `storage` (local), `runtime` (lock 12 h, 4 luồng AI), `llm` (gateway tương thích OpenAI, model, `allow_internal_data: false`), `mapping` (40/10 đoạn), `collector` (xem 5.2), `coverage` (kỳ FY2023–2025, 10 báo cáo kỳ vọng) |
| [`sources.yaml`](../config/sources.yaml) | 14 domain kèm `access` free/paid và publisher |
| [`entities.yaml`](../config/entities.yaml) | benchmark hc; fe, hds, mc đang bật; 11 đối thủ tắt; ngành; 17 ngân hàng mẹ |
| [`indicators.yaml`](../config/indicators.yaml) | 6 chủ đề, 9 chỉ tiêu, từ đồng nghĩa VI/EN; `version` = dictionary version |
| [`indicator_competitor.yaml`](../config/indicator_competitor.yaml) | hồ sơ so sánh (màu xanh/vàng/đỏ, ghi chú) |

Biến môi trường:
- **AI:** `OPENAI_API_KEY` (không in, không commit), `OPENAI_BASE_URL`, `OPENAI_MODEL`.
- **Chạy pipeline:** `MI_AUTO_APPROVE`, `TESSDATA_PREFIX`, `OMP_THREAD_LIMIT`.
- **Đăng GitLab Pages:** `MI_PUBLISH_PAGES` (mặc định bật; `0` để tắt), `MI_PAGES_REPO` (mặc định `var/pages`).
- **Hadoop/GitLab:** `MI_HADOOP_ROOT`, `MI_GITLAB_TRIGGER_URL`, `MI_GITLAB_REF`, `MI_GITLAB_TRIGGER_TOKEN`.

---

## 8. Điểm yếu ưu tiên và nơi xử lý

| # | Vấn đề | Ảnh hưởng | Xử lý |
|---|---|---|---|
| 1 | Lỗi ở một tài liệu dừng cả stage và mọi stage sau | Một PDF lỗi chặn cả lượt chạy | Chưa giao; nên bắt lỗi theo tài liệu và cho HOLD |
| 2 | Transaction SQLite giữ khoá ghi trong lúc tải mạng hoặc chạy OCR | Có thể gặp "database is locked" | Chưa giao |
| 3 | Số approved không qua `_evidence`, hoặc nguồn HTML, làm hỏng publish/Gold | Mất cả edition | C1 (phần publish) |
| 4 | Thẻ insight mới không vào Gold; còn hai hệ insight song song | Hadoop thiếu insight | Chưa giao; cần hợp nhất |
| 5 | Auto-review mặc định bật và duyệt cả mục "cần xác nhận" | Gold lẫn số máy duyệt | C1 đề xuất tầng A/B/C |
| 6 | Gán công ty theo tiêu đề/heading; chưa lọc off-topic và near-duplicate | Sai công ty, tin rác | **B1** |
| 7 | Trùng sự kiện; nhãn "Mới" theo `first_seen_at` | UI lặp tin, "Mới" sai | **B2** |
| 8 | Prefilter trần 40 đoạn, thiếu ngữ cảnh bảng, đơn vị "vnd" | Bỏ sót hoặc lệch số | **C1** |
| 9 | Prompt thu thập viết cứng; `not_found` không bao giờ có; tin không lấp gap | Coverage thiếu chính xác | **C2** |
| 10 | Không có trần chi phí AI; mapping không bắt JSON hỏng | Chi phí, lỗi lượt chạy | Chưa giao |
| 11 | Quét O(N) `all_documents()`, conflicts O(N²) | Chậm dần khi dữ liệu lớn | Chưa giao |
| 12 | Hai file SQL Hive lệch nhau; lockfile notebook không hết hạn | Rủi ro khi triển khai | Chưa giao |
| 13 | Code chết ở lớp UI (`matrix()`, `showTip`) | Khó bảo trì | Dọn dẹp sau (file cũ đã chuyển ra `_old/`) |
| 14 | Quote số liệu từ bài HTML báo "chưa định vị được"; số thiếu kỳ (lượt 12/12) | Số hợp lệ vẫn kẹt chờ duyệt | **C1** |
| 15 | 49 batch insight cũ "stale", chỉ làm mới khi chạy `--refresh-stale` | Thiếu insight từ tài liệu cũ | Chờ người dùng quyết |

Đã xong:
- A1: bộ đo chất lượng (eval) và funnel;
- A2: ngày đăng, lọc tin cũ, slot, backlog, phân loại lỗi tải;
- A3: dùng chung `locate`, cache insight có version;
- tổ chức lại thư mục theo cấu trúc chuẩn; tự đăng GitLab Pages sau mỗi lượt.

---

## Phụ lục: Kho theo công ty (`collector/library.py`, 16/12/2026)

Engine thu thập mới, chạy riêng, **không nằm trong lịch cron** và không ghi vào state thật (chỉ đọc lịch sử link).

- **Bước 1, nguồn cố định (không gọi AI):** đọc các trang trong `fixed_sources` của `config/library.yaml`. Trang riêng của công ty (CafeF, VietnamBiz, tctd.vn, Tuổi Trẻ, NLĐ, CareerViet, Google Play) xét mọi bài. Trang chung (công an, pháp luật, NHNN) lọc tiêu đề theo `title_words`, rồi mở bài xem có nhắc tên công ty không. `fixed_log.jsonl` ghi từng nguồn đã đọc được hay không; `fixed_checks.jsonl` nhớ bài đã mở. Hiện mới khai báo trang riêng cho FE CREDIT.
- **Bước 2, tìm mở (có phí):** mặc định hỏi toàn bộ nội dung về công ty trong 21 ngày gần nhất bằng 4 câu: một câu mở không giới hạn chủ đề, và ba góc dễ bị tin quảng bá lấn át (rủi ro, con người và mạng lưới, mạng xã hội). Tin đã có được báo cho AI để không tìm lại. Không chỉ định báo. Thêm `--history` để tìm từ 2023, chia theo 11 chủ đề. Trần chi phí: `search.max_queries` trong [`config/library.yaml`](../config/library.yaml).
- **Đọc:** hỏi robots.txt trước, giãn cách theo từng trang. Trang từ chối bot chỉ giữ đoạn trích từ kết quả tìm kiếm. Các tên miền Fiin và file Excel bị loại ngay từ khâu tìm.
- **LinkedIn:** chỉ lấy qua kết quả tìm kiếm, không mở LinkedIn. Chỉ giữ trang và bài của công ty, bỏ hồ sơ cá nhân.
- **Kết quả:** một file `var/library/library.jsonl`, mỗi dòng một URL, có toàn văn. Trường `status`: `ok`, `search_only`, `blocked`, `thin_text`, `off_topic`, `duplicate`, `not_found`, `error`.
- **Lệnh:** xem đầu file [`scripts/collect_library.py`](../scripts/collect_library.py). `--plan` in câu tìm, `--no-search` chỉ chạy bước 1, không gọi AI. Cần đặt `HTTPS_PROXY` trước khi chạy.
