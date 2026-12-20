# Bàn giao dự án Market Intelligence

Tình trạng ngày 13/12/2026. Tài liệu dành cho người hoặc agent tiếp nhận dự án trên Jupyter server của công ty, nơi sẽ đặt lịch chạy tự động.

Đọc theo thứ tự: mục 1–3 trước khi copy file, mục 4–6 khi cài đặt và đặt lịch, mục 7–11 khi vận hành và phát triển tiếp.

Tài liệu liên quan:
- [KIEN_TRUC_HE_THONG.md](KIEN_TRUC_HE_THONG.md): kiến trúc chi tiết từng bước.
- [presentation/pipeline-ai.html](presentation/pipeline-ai.html): sơ đồ pipeline, kịch bản demo, bộ đánh giá.
- [presentation/prompt-examples/](presentation/prompt-examples/): prompt thật gửi lên AI và câu trả lời mẫu.
- [../README.md](../README.md): lệnh chạy nhanh.

---

## 1. Dự án làm gì

Theo dõi các công ty tài chính tiêu dùng Việt Nam. Home Credit là đơn vị so sánh; FE CREDIT, HD SAISON, Mcredit là 3 đối thủ chính; ngoài ra còn một số công ty khác trong `config/entities.yaml`.

Mỗi lượt chạy làm 4 việc:

1. **Thu thập** tin tức và báo cáo công khai.
2. **Dùng AI** để trích số liệu (NPL, lợi nhuận, dư nợ…) và viết thẻ insight.
3. **Kiểm chứng bằng luật:** mỗi số và mỗi thẻ phải có câu trích nguyên văn, đúng trang, đúng mã sha256 của file gốc.
4. **Xuất bản tin** lên dashboard HTML: chạy local, và đẩy lên GitLab Pages. Đồng thời xuất bảng Gold dạng Parquet cho Hadoop.

Nguyên tắc thiết kế:
- Chỉ dùng nguồn công khai.
- Dữ liệu nội bộ không bao giờ gửi lên AI; code chặn ở `core/llm.py`.
- AI chỉ đề xuất; luật kiểm tra quyết định cái gì lên bản tin.

---

## 2. Quy tắc bắt buộc

1. **Bí mật:**
   - Không in, log hay commit API key.
   - Không copy, nén hay chia sẻ thư mục `private/`.
   - Không commit `.env`.
2. **FiinGroup là dữ liệu TUYỆT MẬT:**
   - Không đưa file `.xlsx` nào vào pipeline, AI, UI hay GitLab.
   - `fiingroup.vn` có `access: paid_demo` trong `config/sources.yaml`, nên hệ thống tự bỏ qua link này khi thu thập và khi tải.
   - Chưa quyết định: có thêm `fiinratings.vn` (báo cáo xếp hạng công khai) vào danh sách hạn chế hay không.
3. **GitLab chỉ nhận front end và JSON** (`site/`), không bao giờ nhận code hay dữ liệu thô. `scripts/publish_pages.py` đã đảm bảo điều này.
4. **Thử nghiệm trên bản copy** của `var/live/state`, không chạy thử trên state thật.
5. **Không chạy `--refresh-stale` trên state thật.** Lệnh này đọc lại 49 lô insight cũ nhưng không thu hồi thẻ cũ, nên sinh thẻ trùng (đã thử trên bản copy: tỷ lệ trùng tăng từ 17% lên 27%).
6. **Tôn trọng robots.txt và trang chặn bot.** Không vượt 403. FE CREDIT và Mcredit đang chặn, nên không được thêm.
7. **Sau mỗi thay đổi giao diện,** gửi link trang cho chủ dự án.

---

## 3. Cấu trúc thư mục và những gì cần copy

```
config/        cấu hình: settings.yaml, entities.yaml, indicators.yaml, sources.yaml
src/mi/        package pipeline (Python ≥ 3.9)
app/           server.py (server local + chạy một lượt), backend/ (dựng JSON cho UI), web/ (giao diện)
scripts/       run_pipeline.py, make_site.py, publish_pages.py, run_end_to_end.py (cho Jupyter/Spark), run_live.ps1 (Windows)
deploy/        hadoop_handoff/ (nạp Hadoop qua Spark), pages/ (CI GitLab Pages), notebook/, sql/
eval/          bộ chuẩn (golden) và kết quả đánh giá
vendor/        dữ liệu ngôn ngữ OCR (tessdata)
docs/          tài liệu
var/           dữ liệu sinh ra khi chạy (không có trong git)
private/       key đã mã hoá (KHÔNG copy)
```

| Thư mục | Copy sang server? | Ghi chú |
|---|---|---|
| `config/`, `src/`, `app/`, `scripts/`, `deploy/`, `docs/`, `vendor/`, `README.md`, `pyproject.toml`, `requirements-python39.txt`, `CLAUDE.md` | **Có** | Toàn bộ code và cấu hình |
| `var/live/state/` (482 MB) | **Có**, nên copy | Lịch sử link đã thấy, tài liệu đã đọc, cache AI, các số bản tin (`editions.json`). Thiếu thư mục này thì lượt đầu sẽ đọc lại từ đầu, tốn AI và bản tin đánh số lại từ #1. |
| `var/live/runs/` (4,3 GB, 28 lượt) | **Không**, hoặc chỉ lượt mới nhất | Mỗi lượt là một bản xuất hoàn chỉnh cho UI. Lượt chạy sau sẽ tạo lại. |
| `var/live/logs/` | Tuỳ | Log cũ, chỉ để tham khảo |
| `var/pages/` | **Không**, clone lại (mục 4.5) | Bản clone repo GitLab Pages. Ngày 13/12/2026 đã đẩy hết lên GitLab (bản tin #22, commit `79e40f7`); trên server chỉ cần clone lại. |
| `var/site/`, `var/notebook-*` | Không | Thư mục build, tự tạo lại |
| `eval/golden/docs/` (~300 MB PDF công khai) | Tuỳ | Chỉ cần khi chạy `python -m mi.eval` |
| `private/`, `.env`, mọi file `.xlsx` | **KHÔNG BAO GIỜ** | Xem mục 2 |

Script sau copy đúng theo bảng trên: khoảng 490 MB, mất khoảng 20 giây. Script tự kiểm tra lại để không có `private/`, `.env` hay file bảng tính nào trong bản copy.

```powershell
# chạy trong thư mục dự án (demo-poc-market-intelligence); -Target là thư mục trên máy Windows này
powershell -ExecutionPolicy Bypass -File scripts\copy_handover.ps1 -Target C:\ban-giao\demo -Archive
#   -Archive     tạo thêm C:\ban-giao\demo.tar.gz (~300 MB) để tải lên Jupyter
#   -DryRun      chỉ liệt kê, không copy
#   -WithGolden  copy cả eval\golden\docs (~300 MB PDF công khai)
```

Script không copy thẳng sang máy chủ Jupyter được (đường dẫn `/home/...`). Làm theo 3 bước:

1. Chạy lệnh trên để tạo file `.tar.gz`.
2. Tải file lên Jupyter: trong JupyterLab, mở thư mục đích (ví dụ `notebooks/test`), bấm nút Upload. Nếu có SSH thì có thể dùng `scp` thay cho bước này.
3. Mở Terminal trên Jupyter và giải nén:
   ```bash
   cd ~/notebooks/test && tar -xzf demo.tar.gz && rm demo.tar.gz
   ```

Dùng `.tar.gz`, không dùng `.zip` của PowerShell 5.1: file `.zip` đó ghi đường dẫn bằng dấu `\`, giải nén trên Linux sẽ ra tên file hỏng.

---

## 4. Cài đặt trên Jupyter server

### 4.1 Python

Pipeline cần **Python 3.9 trở lên**. Kernel Spark của công ty dùng Python 3.6 và **không chạy được pipeline**; `scripts/run_end_to_end.py` gọi Python 3.9 trong một tiến trình riêng.

Lần cài trước dùng đường dẫn `/opt/apps/psl_deploy/slot-4-261/conda/bin/python`. Hãy kiểm tra lại đường dẫn thực tế trên server.

```bash
PY=/duong-dan/python3.9          # gọi là PYTHON39 trong các notebook
$PY -m pip install -r requirements-python39.txt     # PyYAML, PyMuPDF, beautifulsoup4, pyarrow (bản cố định)
$PY -c "import sys, yaml, pymupdf, bs4, pyarrow; print(sys.version)"
```

Code đã được rà: không dùng cú pháp hay hàm chỉ có từ Python 3.10. Tuy vậy dự án chủ yếu chạy trên 3.13, nên **lượt đầu trên 3.9 cần theo dõi kỹ**.

### 4.2 OCR (tuỳ chọn)

PDF dạng ảnh được đọc bằng Tesseract qua PyMuPDF (`src/mi/extraction/ocr.py`). Dữ liệu ngôn ngữ nằm ở `vendor/tessdata`. Nếu server chưa cài Tesseract thì các trang ảnh sẽ không đọc được; phần còn lại vẫn chạy bình thường.

### 4.3 Mạng ra ngoài

Kiểm tra từ server:
- Gateway AI: `https://tienkiep.com/v1`
- Các trang tin: cafef.vn, vietnambiz.vn, tctd.vn, homecredit.vn, hdsaison.com.vn, sbv.gov.vn…
- `git.homecredit.net` qua SSH

Server `edge01` không ra được Internet trực tiếp. Mọi kết nối ra ngoài phải qua proxy `http://proxy-pdc.vn.prod:3128`: đặt `HTTPS_PROXY` / `HTTP_PROXY`. Code dùng `urllib`, nên tự đọc các biến môi trường này. `scripts/run_scheduled.sh` đã đặt sẵn. Đã kiểm tra ngày 13/12/2026: gateway AI, cafef.vn, vietnambiz.vn, tctd.vn, homecredit.vn, hdsaison.com.vn và pypi.org đều truy cập được qua proxy này.

```bash
curl -sS -o /dev/null -w "%{http_code}\n" https://tienkiep.com/v1/models
curl -sS -o /dev/null -w "%{http_code}\n" https://cafef.vn/
```

### 4.4 API key

File `private/gateway-key.xml` chỉ giải mã được trên đúng tài khoản Windows cũ, **không dùng được trên Linux**. Trên server:
- Lưu key vào file `~/.mi_gateway_key` (quyền `chmod 600`), hoặc vào kho bí mật của công ty nếu có.
- Nạp vào biến môi trường `OPENAI_API_KEY` ngay trước khi chạy (xem script ở mục 6).
- `app/server.py --once` **bắt buộc** có biến môi trường này. File `.env` chỉ được `core/llm.py` đọc, không đủ cho server.
- Chỉ muốn xem giao diện và báo cáo đã có (không cần `pymupdf`, `pyarrow` hay key): `python app/server.py --view` rồi mở http://127.0.0.1:8765/v2/. Ở chế độ này nút chạy bị tắt.

Các biến môi trường khác:

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `OPENAI_API_KEY` | — | Key gateway (bắt buộc) |
| `OPENAI_BASE_URL`, `OPENAI_MODEL` | Lấy từ `settings.yaml` (`https://tienkiep.com/v1`, `gpt-6-luna`) | Đổi gateway hoặc model mà không sửa file |
| `MI_AUTO_APPROVE` | `1` trong `server.py` | `1` = thẻ qua kiểm chứng được tự duyệt (chủ dự án quyết định ngày 13/12/2026) |
| `MI_PUBLISH_PAGES` | `1` | `0` = không đẩy lên GitLab Pages |
| `MI_PAGES_REPO` | `var/pages` | Đường dẫn bản clone repo Pages |
| `TESSDATA_PREFIX` | — | Thư mục tessdata nếu không dùng `vendor/tessdata` |

### 4.5 Repo GitLab Pages

```bash
git clone git@git.homecredit.net:Trang.NguyenTH39/Market-Intelligent-demo.git var/pages
git -C var/pages config core.sshCommand "ssh -i ~/.ssh/<khoa_deploy> -o IdentitiesOnly=yes"
```

- Cần một SSH key có quyền push. Nên dùng deploy key riêng cho server, không dùng key cá nhân.
- CI (`deploy/pages/.gitlab-ci.yml`) cố ý **không khai báo `image:`**, vì runner nội bộ chặn Docker Hub. Job chỉ copy `site/` sang `public/`.

### 4.6 Kiểm tra nhanh sau cài đặt

```bash
cd <thu-muc-du-an>
$PY scripts/run_pipeline.py check-config                       # mong đợi: "config OK"
$PY scripts/run_pipeline.py run --state-dir /tmp/mi-dry        # chạy thử, không gọi AI, không ghi state thật
PYTHONPATH=src $PY -m mi.eval.scorecard --state-dir var/live/state --out /tmp/scorecard.json   # đọc state, không gọi AI
```

---

## 5. Cách chạy

### 5.1 Một lượt đầy đủ, không qua Hadoop (dùng cho lịch chạy)

```bash
OPENAI_API_KEY=... $PY app/server.py --once
```

Lệnh này chạy lần lượt:
1. `run_pipeline.py sync --limit 2 --state-dir var/live/state`: thu thập, rồi các bước intake → retrieval → extraction → validation → coverage → mapping → verify → publish, rồi insight.
2. Tự duyệt.
3. Xuất JSON cho UI vào `var/live/runs/<run_id>/`.
4. Tạo bản tin mới.
5. `publish_pages.py`: dựng `site/`, commit, rồi push lên GitLab Pages.

Kết thúc với exit code 0 nếu thành công. Riêng bước push GitLab lỗi thì **không** làm hỏng lượt chạy.

Thông tin thêm:
- Log của mỗi lượt nằm ở `var/live/logs/<run_id>.log`. Một lượt thường mất 1,5–5 phút.
- Dòng `extraction LINKS document=… ocr_pages=… vision_pages=… seconds=…` cho biết tài liệu nào đọc chậm và vì sao. Trang cần OCR được đọc song song (mỗi lõi CPU một trang). Trong PDF có sẵn chữ, trang ảnh (bìa, ảnh chụp) được OCR ở 150 dpi và không gửi sang mô hình vision.
- Dòng `auto-review HELD lý_do=số` cho biết vì sao số liệu còn chờ người duyệt (ví dụ trang đọc bằng OCR, số chưa đối chiếu được với câu gốc).
- Khi bước báo cáo xong, dòng `report OPEN http://127.0.0.1:…/v2/index.html?r=<kỳ>` là địa chỉ mở thẳng báo cáo vừa viết. Trang /v2/chay-pipeline.html cũng có nút "Mở báo cáo vừa viết".
- `collector.max_documents` trong `config/settings.yaml` (hiện là 12): số tài liệu mới mỗi lượt đọc. Chi phí AI tăng gần theo tỉ lệ số tài liệu. Muốn đổi tạm cho một lượt thì đặt biến môi trường `MI_DOCUMENTS_PER_RUN` (ví dụ `MI_DOCUMENTS_PER_RUN=2`).
- `--resume`: xử lý tiếp hàng đợi còn dở, không tìm kiếm mới.

### 5.2 Kèm nạp Hadoop (từ notebook có Spark)

`scripts/run_end_to_end.py` → `run_all(spark, root, python39, database, hdfs_root, limit=12, state=...)`:
1. Chạy pipeline bằng Python 3.9.
2. Nạp Gold và review vào Hive qua `deploy/hadoop_handoff/hadoop_loader.py`.
3. Xuất UI bằng `app/update_data.py`.

Lưu ý:
- **Chưa được kiểm thử trên cụm thật.** Quyền tạo bảng và ghi HDFS cần xác nhận; xem [deploy/hadoop_handoff/README.md](../deploy/hadoop_handoff/README.md).
- `run_all` mặc định dùng state `var/notebook-pilot`, **khác** với `var/live/state` mà `server.py` dùng. Khi gọi, hãy truyền `state=` trỏ tới đúng state muốn dùng, để không tách thành hai lịch sử riêng.
- `deploy/notebook/README.md` mô tả bố cục cũ (thư mục `ui/`, `RUN_PIPELINE.ipynb`). Bố cục hiện tại là `app/` và `scripts/`.

### 5.3 Lệnh khác

| Lệnh | Việc |
|---|---|
| `$PY scripts/run_pipeline.py sync --state-dir S --limit N` | Chỉ chạy pipeline, không xuất UI |
| `$PY scripts/run_pipeline.py auto-approve --state-dir S` | Tự duyệt lại toàn bộ thẻ và số đủ điều kiện. **Luôn truyền `--state-dir`**: nếu thiếu, lệnh chạy vào `var/notebook-pilot`. |
| `$PY scripts/make_site.py` | Dựng site tĩnh vào `var/site/` (chỉ nguồn `access: free`) |
| `$PY scripts/publish_pages.py [--run ID] [--no-push]` | Dựng site, commit và push lên Pages |
| `$PY app/server.py --port 8765` | Giao diện local tại `http://127.0.0.1:8765/live.html`. Chỉ nghe ở 127.0.0.1; trên server cần jupyter-server-proxy hoặc SSH tunnel. |
| `PYTHONPATH=src $PY -m mi.eval.scorecard` | Bộ chấm điểm (mục 8) |
| `PYTHONPATH=src $PY -m mi.eval` | Chấm theo bộ chuẩn golden (cần nhãn đã duyệt) |

---

## 6. Đặt lịch chạy

Cấu hình đang giả định **3 ngày chạy một lần** (`run_interval_days: 3`). Cửa sổ tin là 6 ngày (`news_lookback_days: 6`, gấp đôi chu kỳ), nên một lượt chạy trễ hay bị bỏ vẫn không làm sót tin.

### 6.1 Đã cài trên server `edge01` (`bdp-edge01-pdc.vn.prod`, RHEL 8.10) ngày 13/12/2026

| Thành phần | Giá trị |
|---|---|
| Thư mục dự án | `/home/trang.nguyenth39/notebooks/test/demo` |
| Python | `.venv/` tạo từ `/usr/bin/python3.9` (3.9.25), đã cài `requirements-python39.txt`. Lệnh `python3` mặc định của server là 3.6.8, **không dùng được**. |
| Proxy ra Internet | `http://proxy-pdc.vn.prod:3128`. Không có proxy thì server không ra được Internet. `git.homecredit.net` đi thẳng, không qua proxy. |
| Script chạy một lượt | [`scripts/run_scheduled.sh`](../scripts/run_scheduled.sh): đặt proxy, đọc key từ `~/.mi_gateway_key`, khoá `flock` chống chạy chồng, ghi log vào `var/live/logs/scheduled.log` |
| Lịch cron | `0 6 */3 * * …/scripts/run_scheduled.sh  # market-intelligence`, chạy 6:00 sáng mỗi 3 ngày, theo giờ Asia/Ho_Chi_Minh |
| SSH tới GitLab | Đã thêm khoá host của `git.homecredit.net` vào `~/.ssh/known_hosts`, sau khi đối chiếu khớp với máy cũ. Khoá deploy là `~/.ssh/mi_pages_deploy`. |
| OCR | Server chưa có Tesseract, nên các trang PDF dạng ảnh sẽ bị bỏ qua |

Đã kiểm tra trên server:
- `check-config` OK.
- Chạy thử các stage trên state tạm OK.
- Bộ chấm điểm ra đúng số như trên máy cũ.
- Script tự dừng gọn khi thiếu key (`SKIP`, exit 2).

**Còn 3 việc chủ dự án phải làm, trước khi lượt cron đầu tiên chạy được:**
1. **API key:** chạy `umask 077; read -rs K; printf %s "$K" > ~/.mi_gateway_key; unset K`, dán key rồi Enter. Cách này để key không nằm trong lịch sử lệnh.
2. **Deploy key GitLab:**
   - Vào project → Settings → Repository → Deploy keys.
   - Thêm nội dung `~/.ssh/mi_pages_deploy.pub` và **tích "Grant write permissions"**.
3. **Clone repo Pages:**
   ```bash
   cd ~/notebooks/test/demo
   GIT_SSH_COMMAND="ssh -i ~/.ssh/mi_pages_deploy -o IdentitiesOnly=yes" git clone git@git.homecredit.net:Trang.NguyenTH39/Market-Intelligent-demo.git var/pages
   git -C var/pages config core.sshCommand "ssh -i ~/.ssh/mi_pages_deploy -o IdentitiesOnly=yes"
   ```

Sau đó chạy tay một lượt `scripts/run_scheduled.sh`, rồi đọc `var/live/logs/scheduled.log`.

**Từ giờ server là nơi chạy chính.** Không chạy `app/server.py --once` trên máy Windows cũ nữa. Nếu chạy, hai máy sẽ có hai lịch sử dữ liệu khác nhau và cùng push lên một repo Pages.

### 6.2 Đổi lịch hoặc tắt lịch

- Xem lịch: `crontab -l`.
- Sửa lịch: `crontab -e`.
- Tắt lịch: xoá dòng có `# market-intelligence`.
- Chạy 2 lần/ngày: đổi thành `0 6,18 * * *`. Nên giảm `news_lookback_days` trong `settings.yaml` (ví dụ còn 2), và tính lại chi phí AI.

Nếu server không cho dùng cron:
- dùng `jupyter-scheduler` để chạy một notebook một ô `!bash run_scheduled.sh`;
- hoặc dùng trình lập lịch có sẵn của nền tảng.

**Lượt đầu tiên nên chạy tay** và đọc hết log trước khi bật lịch.

---

## 7. Vận hành và theo dõi

| Cần biết | Xem ở đâu |
|---|---|
| Lượt chạy thành công hay lỗi, lỗi ở bước nào | `var/live/logs/<run_id>.log`. Log chia thành 7 khung `BƯỚC n/7`, mỗi khung ghi giờ bắt đầu và kết thúc bằng dòng `── xong bước` kèm thời gian và cảnh báo; cuối file có khung `TÓM TẮT LƯỢT`. Các dòng gốc vẫn giữ dạng `  <bước> <TRẠNG THÁI> ...`, các trạng thái cần xem gồm `ERROR`, `STOPPED`, `WITHHELD`. Bố cục do `app/backend/runlog.py` tạo. Xem trực tiếp: `tail -f "$(ls -t var/live/logs/*.log \| grep -v scheduled \| head -1)"` |
| Tóm tắt lượt và số đếm từng bước | `var/live/state/run_summary.json` (khối `funnel`), `var/live/runs/<run_id>/run.json` |
| Thời gian, số lần thử lại, token của từng lượt gọi AI | `var/live/state/llm_calls.jsonl` (không chứa nội dung prompt hay key) |
| Chất lượng tổng thể | `PYTHONPATH=src $PY -m mi.eval.scorecard` → `var/live/state/scorecard.json` |
| Số bản tin | `var/live/state/editions.json` (hiện là #22) |
| GitLab Pages đã cập nhật chưa | Dòng `pages DONE commit=... pushed=1` trong log, và pipeline CI trên GitLab |

Xử lý lỗi đã có sẵn:
- **Gateway trả 408/429/5xx, mạng chập chờn:** tự thử lại sau 2 giây rồi 8 giây.
- **Một tài liệu lỗi:** tài liệu đó được ghi lỗi và giữ nguyên trạng thái để lượt sau thử lại; các tài liệu khác vẫn chạy tiếp.
- **Số liệu không xuất bản được:** bị giữ lại (`WITHHELD`) thay vì làm hỏng lượt.
- **Lock:** file lock còn lại sau khi lượt chạy bị treo sẽ tự hết hạn sau 12 giờ (`lock_max_age_hours`).
- **Push GitLab lỗi:** lượt sau sẽ đẩy cả các commit còn tồn.

---

## 8. Chất lượng hiện tại (bộ chấm ngày 13/12/2026)

| Chỉ số | Kết quả | Mục tiêu |
|---|---|---|
| Câu trích và con số có trong tài liệu gốc | 100% | ≥ 95% |
| Đề xuất của AI qua luật kiểm tra | 88% | ≥ 70% |
| Thẻ trùng nhau | 17% | ≤ 5% **(chưa đạt)** |
| Tin đã cũ hơn 6 ngày khi vào hệ thống | 30% | ≤ 10% **(chưa đạt)** |
| Lượt gọi API thành công | 100% (21/21) | ≥ 98% |
| Thời gian một lượt AI viết thẻ (p50 / p95) | 7,1 s / 27,1 s | ≤ 30 s |
| Thời gian một lượt chạy (trung vị / chậm nhất) | 83 s / 308 s | ≤ 5 phút |

Chưa đo được độ phủ (recall), vì cần người duyệt nhãn trong `eval/golden/REVIEW.md`.

---

## 9. AI trong hệ thống

Có 3 điểm gọi AI, đều qua `src/mi/core/llm.py`. Gateway tương thích OpenAI: dùng `/chat/completions` (trả JSON) và `/responses` (có công cụ web_search).

| Điểm gọi | File | Prompt hiện tại | Đầu vào → đầu ra |
|---|---|---|---|
| Tìm link | `collector/researcher.py` (`query_plan`) → `llm.search_web` | `NEWS_INSTRUCTION` / `REPORT_INSTRUCTION` | 10 truy vấn mỗi lượt → URL (chỉ giữ URL nằm trong `url_citation`) |
| Trích số liệu | `mapping/extract_figures.py` | `mapping.figures.v1` | 1 đoạn văn, công ty và chỉ tiêu ứng viên → giá trị, đơn vị, kỳ, quote |
| Viết thẻ insight | `research_insights.py` | `research-cards-v1`, `PROMPT_VERSION = research-prompt-v1`, `VALIDATOR_VERSION = card-validator-v2` | Lô ≤ 16 đoạn (~18.000 ký tự) → tối đa 6 thẻ |

Quy tắc khi sửa:
- **Sửa nội dung `INSTRUCTIONS` thì phải tăng `PROMPT_VERSION`.** Các lô cũ sẽ thành "stale" và chỉ được đọc lại khi có `--refresh-stale`.
- **Sửa `validate()` / `locate()` thì phải tăng `VALIDATOR_VERSION`.** Hệ thống kiểm lại từ câu trả lời đã lưu, không gọi lại AI.
- Cache trích số tính theo toàn bộ đầu vào, gồm cả alias công ty. Sửa alias trong `entities.yaml` có thể làm vài đoạn bị đọc lại một lần.
- `contains_internal_data` phải luôn là `False`. Dữ liệu nội bộ không bao giờ được gửi đi.

---

## 10. Nguồn dữ liệu và cấu hình hay chỉnh

Thu thập (`config/settings.yaml`, khối `collector`) gồm 4 nguồn:

1. **`monitor_pages`, 18 trang danh sách:**
   - CafeF và VietnamBiz: tag của 4 công ty và chuyên mục tài chính tiêu dùng.
   - Trang tin trên web Home Credit và HD SAISON.
   - tctd.vn: tag của 4 công ty.
   - SBV: Tin tức - Sự kiện và Thông cáo báo chí.
2. **`entry_pages`:** trang báo cáo của Home Credit, VPBank, HDBank, VIS Rating, TMR.
3. **AI tìm web:** mỗi công ty 2 truy vấn (báo cáo + tin tức có khoảng ngày), cộng 2 truy vấn chung về thị trường. Cache 6 giờ.
4. **Backlog:** link tốt chưa được chọn được giữ lại, tin tức 7 ngày, báo cáo 90 ngày.

Sau đó hệ thống lấy ngày đăng, loại tin cũ hơn `news_lookback_days`, rồi chấm điểm:
- cộng điểm cho báo uy tín, tên công ty trong tiêu đề, từ khoá sự kiện;
- trừ điểm cho tin không rõ ngày và trang sao chép lại báo khác.

Cuối cùng chia suất theo `slots` (tin 50% / báo cáo 35% / chỗ thiếu dữ liệu 15%).

| Muốn | Sửa ở |
|---|---|
| Thêm hay bớt nguồn tin | `monitor_pages`. Mỗi mục gồm `url`, `company_id`, `include_pattern` (regex URL bài), `title_pattern` (regex trên tiêu đề đã bỏ dấu), `link_selector` (nếu trang lẫn menu), `max_links`. **Kiểm robots.txt và chạy thử trước khi thêm.** |
| Thêm công ty, sửa alias | `config/entities.yaml` (`role: competitor` để được viết thẻ) |
| Thêm chỉ tiêu | `config/indicators.yaml`. Đổi `version` sẽ làm mới cache. |
| Đánh dấu nguồn trả phí hay hạn chế | `config/sources.yaml` (`access`) |
| Số tài liệu mỗi lượt | `collector.max_documents` trong `config/settings.yaml`; ghi đè tạm bằng `MI_DOCUMENTS_PER_RUN` |
| Cửa sổ tin, chu kỳ chạy | `news_lookback_days`, `run_interval_days` |

Kiểm tra cấu hình sau khi sửa: `$PY scripts/run_pipeline.py check-config`.

Nguồn **không** thêm được:
- FE CREDIT và Mcredit: chặn truy cập tự động (403 / robots).
- HNX: trang dựng bằng JavaScript.
- Tag của Thời báo Ngân hàng: robots cấm.
- SBV: đọc được, nhưng tự chặn tạm thời nếu gửi nhiều yêu cầu liên tục.

---

## 11. Vấn đề đã biết và việc tiếp theo

**Vấn đề đã biết**

- **Số liệu chờ duyệt: 197/198.**
  - 76% là số của ngân hàng mẹ (VPBank, MB, HDBank) lấy từ báo cáo của ngân hàng mẹ.
  - Phần còn lại thiếu kỳ, thiếu đơn vị hoặc chưa rõ phạm vi, vì AI trích từng đoạn nên mất tiêu đề bảng.
  - Tự duyệt chỉ áp dụng cho số không có lỗi kỹ thuật.
- **Thẻ insight:**
  - 16/105 thẻ viết tiếng Anh, vì prompt chưa bắt buộc tiếng Việt.
  - 17% thẻ trùng nhau, vì chưa gộp theo sự kiện.
  - 30% tin vào hệ thống khi đã cũ.
- **Tin không có ngày đăng:** trang tin của Home Credit và HD SAISON không có ngày đăng ở dạng đọc được, nên bị trừ điểm "không rõ ngày".
- **Công ty mới do AI phát hiện:** được tự duyệt và **tự động thêm vào truy vấn tìm kiếm** (tối đa 4 công ty), không cần người bấm "Theo dõi".
- **Thẻ Mcredit cũ:** còn thẻ VIS Rating năm 2025 mâu thuẫn với thẻ rút xếp hạng năm 2026.

**Việc tiếp theo, theo mức ưu tiên**

1. Bỏ việc trích số của chính ngân hàng mẹ; gửi kèm ngữ cảnh bảng (tiêu đề cột, kỳ, đơn vị) khi trích số.
2. Prompt insight: bắt buộc tiếng Việt, thêm ngày sự kiện, gộp thẻ trùng. Sau đó sửa `--refresh-stale` để thu hồi thẻ cũ, rồi mới đọc lại 49 lô stale.
3. Màn hình duyệt trên UI, để đo tỷ lệ người duyệt chấp nhận.
4. Duyệt bộ nhãn `eval/golden/REVIEW.md` để đo được độ phủ.
5. Bỏ giới hạn 64 đoạn / 6 thẻ; đưa prompt và truy vấn ra file cấu hình.
6. Tuỳ chọn: embedding để gộp sự kiện, nếu gateway có `/v1/embeddings`.

**Đang chờ chủ dự án quyết định:**
- quyền dùng dữ liệu FiinGroup;
- ngân sách AI hằng tháng (`monthly_budget_usd: TBD`);
- người duyệt nội dung;
- có hạn chế `fiinratings.vn` không;
- công ty mới có cần người bấm "Theo dõi" trước khi được tìm kiếm không.

---

## 12. Thay đổi gần nhất (12–13/12/2026)

- **Chạy trên server `edge01` (13/12/2026):**
  - Lượt đầu tiên chạy bằng `scripts/run_scheduled.sh` mất 4 phút 40 giây, ra bản tin #23 (21 thẻ insight mới), push lên Pages commit `f1acb50`.
  - Lượt này lộ ra một lỗi, đã sửa:
    - Đường "kiểm tra lại link cũ" (`history.due`) bỏ qua bộ lọc nguồn bị hạn chế, nên đã chọn lại một link PDF của FiinGroup.
    - Bước tải về vẫn từ chối link đó, nên không có gì bị tải hay đăng ra ngoài.
    - Giờ `history.restricted()` được dùng ở cả hai đường: chọn link mới và kiểm tra lại link cũ.

- **Độ ổn định:**
  - Thử lại khi gateway lỗi.
  - Một tài liệu lỗi không làm dừng cả lượt.
  - Số liệu không xuất bản được thì bị giữ lại thay vì làm hỏng lượt.
  - Tự đẩy các commit Pages còn tồn.
- **Gán đúng công ty:**
  - Tài liệu của ngân hàng mẹ được gắn `parent_bank_document`, và chỉ đọc các đoạn nói về công ty con.
  - Thêm alias "MB Shinsei" cho Mcredit.
- **Thu thập:**
  - Thêm từ khoá sự kiện lớn.
  - Trừ điểm trang sao chép lại báo khác.
  - Sắp theo ngày đăng.
  - Bỏ qua nguồn trả phí.
  - Thêm 8 nguồn mới (Home Credit, HD SAISON, tctd.vn ×4, SBV ×2).
- **Đo đạc:** ghi `llm_calls.jsonl`; thêm bộ chấm `mi.eval.scorecard`.
- **Tự duyệt:** bật mặc định; đã duyệt 105/105 thẻ hiện có.
- **Giao diện:**
  - Bỏ nhãn "Chờ duyệt/Đã duyệt" trên các bài.
  - Hiển thị giờ đăng.
  - File bằng chứng của bài báo là chữ đọc được, không còn là mã HTML thô.
  - Tên công ty mới hiển thị đúng.

---

## 13. Checklist bàn giao

- [ ] Copy code, cấu hình và `var/live/state/` sang server (không copy `private/`, `.env`, `.xlsx`, `var/live/runs/`).
- [ ] Cài Python 3.9 + `requirements-python39.txt`; kiểm tra import.
- [ ] Kiểm tra mạng: gateway AI, các trang tin, `git.homecredit.net` (SSH).
- [ ] Lưu API key an toàn (`chmod 600`); kiểm tra `OPENAI_API_KEY` có trong môi trường khi chạy.
- [ ] Clone repo Pages vào `var/pages` với deploy key.
- [ ] `check-config` → `config OK`; chạy thử không gọi AI; chạy `scorecard`.
- [ ] Chạy tay một lượt `app/server.py --once`, đọc hết log, kiểm tra bản tin trên GitLab Pages.
- [ ] Bật lịch chạy (cron hoặc jupyter-scheduler) mỗi 3 ngày.
- [ ] Sau 2–3 lượt: chạy `scorecard`, so với mục 8.
