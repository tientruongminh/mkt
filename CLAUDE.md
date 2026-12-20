# Market Intelligence: hướng dẫn cho agent

Đọc trước khi làm việc: [docs/BAN_GIAO.md](docs/BAN_GIAO.md) (bàn giao, cài đặt, lịch chạy, vận hành) và [docs/KIEN_TRUC_HE_THONG.md](docs/KIEN_TRUC_HE_THONG.md) (kiến trúc).

## Quy tắc bắt buộc

- **Bí mật:**
  - Không in, log, commit hay gửi API key ra ngoài. Key chỉ nằm trong biến môi trường `OPENAI_API_KEY`.
  - Không mở, copy, nén hay chia sẻ `private/`, `.env`.
- **FiinGroup là dữ liệu tuyệt mật:**
  - Không đọc hay đưa bất kỳ file `.xlsx` nào vào pipeline, AI, UI hay GitLab.
  - Không bỏ chặn `fiingroup.vn` (`access: paid_demo` trong `config/sources.yaml`).
- **GitLab Pages chỉ nhận front end và JSON** (`site/`), qua `scripts/publish_pages.py`. Không bao giờ đẩy code hay dữ liệu thô.
- **Không chạy thử trên state thật** `var/live/state`:
  - Copy sang thư mục tạm rồi dùng `--state-dir <bản copy>`.
  - Muốn chạy trên state thật thì phải được chủ dự án đồng ý và backup `metadata.sqlite3` trước.
- **Không chạy `research_insights --refresh-stale` trên state thật**, vì lệnh này sinh thẻ trùng. Chỉ chạy sau khi đã sửa để thu hồi thẻ cũ.
- **Luôn truyền `--state-dir`** cho `scripts/run_pipeline.py`. Nếu thiếu, lệnh sẽ chạy vào `var/notebook-pilot`.
- **Tôn trọng robots.txt và trang chặn bot (403).** Không tìm cách vượt qua.
- **Gọi AI tốn tiền:**
  - Ưu tiên kiểm tra bằng cache và hàm thuần.
  - Báo trước khi chạy một lượt thật hay đọc lại nhiều lô.
- **Sửa prompt:**
  - Sửa `INSTRUCTIONS` của insight thì phải tăng `PROMPT_VERSION`.
  - Sửa `validate()` / `locate()` thì phải tăng `VALIDATOR_VERSION`.
- **Sau mỗi thay đổi giao diện,** gửi link trang cho chủ dự án.

## Nơi chạy chính: server `edge01` (từ 13/12/2026)

- Thư mục dự án: `/home/trang.nguyenth39/notebooks/test/demo`. Máy chủ: `bdp-edge01-pdc.vn.prod`, RHEL 8.
- **Python:** luôn dùng `.venv/bin/python` (3.9). Lệnh `python3` mặc định của server là 3.6, không chạy được pipeline.
- **Proxy:** server chỉ ra Internet qua `http://proxy-pdc.vn.prod:3128`. Đặt `HTTPS_PROXY`/`HTTP_PROXY` trước khi gọi mạng; `git.homecredit.net` đi thẳng, không qua proxy.
- **Lịch chạy:** cron `0 6 */3 * *` gọi `scripts/run_scheduled.sh`. Script này tự đặt proxy, đọc key từ `~/.mi_gateway_key` và ghi log vào `var/live/logs/scheduled.log`. Chi tiết từng lượt ở `var/live/logs/<run_id>.log`.
- **GitLab Pages:** push qua `var/pages` bằng khoá deploy `~/.ssh/mi_pages_deploy`.
- **Không chạy một lượt trên máy Windows cũ nữa.** Nếu chạy, hai nơi sẽ có hai lịch sử dữ liệu khác nhau và cùng push lên một repo Pages.
- **Không sửa crontab, khoá SSH hay file key** khi chủ dự án chưa đồng ý.

## Lệnh hay dùng (trên server)

```bash
PY=.venv/bin/python
$PY scripts/run_pipeline.py check-config
scripts/run_scheduled.sh                          # một lượt đầy đủ, giống cron: pipeline → tự duyệt → xuất UI → GitLab Pages (gọi AI thật)
PYTHONPATH=src $PY -m mi.eval.scorecard --state-dir <bản copy của var/live/state>   # bộ chấm chất lượng, không gọi AI
crontab -l                                       # xem lịch
tail -n 20 var/live/logs/scheduled.log           # các lượt đã chạy: START / END rc=…
```

Code dùng tiếng Anh trong tên biến và comment. Tài liệu cho người dùng viết bằng tiếng Việt. Pipeline phải chạy được trên Python 3.9.
