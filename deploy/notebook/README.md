# UI — dữ liệu từ pipeline Jupyter

Folder này là bản FE riêng, không thay folder data_strategy_hub cũ. Không cần database local, Spark hoặc server API để xuất/hiển thị UI. `backend/` chứa các hàm đọc file và tạo JSON, được update_data.py gọi lúc xuất.

## Chạy tự động

RUN_PIPELINE.ipynb có UI_DIR = PACKAGE / "ui". Khi Hadoop đã nạp thành công, run_end_to_end.py tự chạy update_data.py bằng PYTHON39. Có log `ui-export START/DONE` và trạng thái output/ui_export.json. Chưa thực hiện Git push.

## Chạy riêng, không collect/AI/nạp Hadoop lại

Trong Terminal, đứng ở folder ui:

```bash
/opt/apps/psl_deploy/slot-4-261/conda/bin/python update_data.py --state ../output
```

Nếu copy folder ui vào repo đã clone trên server, truyền đường dẫn tuyệt đối tới output thật:

```bash
/opt/apps/psl_deploy/slot-4-261/conda/bin/python update_data.py --state /duong-dan/market-intel-jupyter-final/output
```

Đường dẫn Python là ví dụ từ môi trường đã dùng; thay bằng PYTHON39 thực tế nếu khác. Cần pyarrow trong Python đó. Không dùng Python 3.6 cho lệnh xuất.

## Input

- output/hadoop_loaded.json: mã Gold batch và review snapshot đã nạp xong.
- output/review.json: số liệu, insight và thông tin nguồn.
- output/gold/: commit marker, Parquet và nguồn Gold.
- output/originals/originals/: PDF/HTML gốc.

Chương trình so khớp hash review với snapshot Hadoop và checksum Parquet/nguồn. Dừng nếu dữ liệu không khớp; không thay latest.json khi kiểm tra thất bại.

## Output

- public/data/latest.json: JSON mà FE tự đọc và kiểm tra lại mỗi 60 giây.
- public/data/snapshots/<version>.json: bản cố định, ghép định danh Gold và review.
- public/evidence/<sha256>.pdf: bản PDF gốc, URL có #page=N.
- public/evidence/<sha256>.txt: HTML gốc phục vụ dạng text để không thực thi script.

File JSON chỉ chứa trường phục vụ UI; không chứa API key, đường dẫn local hoặc database. Bản ghi review vẫn giữ nhãn chờ duyệt, không được chuyển thành số đã duyệt.

## GitLab

Đưa nội dung folder ui vào repo, giữ cả backend/, scripts/, update_data.py, public/ và .gitlab-ci.yml. Không copy .git từ nơi khác, không đưa output/ hoặc khóa API vào repo. Để xuất thẳng vào bản clone, notebook đặt UI_DIR tới repo sau khi đã copy đủ các file trên.

CI mặc định static, dùng Shell Runner có Python, không cần Docker. Push là bước tiếp theo, chưa tự động trong gói này. PDF/JSON có phạm vi truy cập giống Pages; dùng quyền Pages nội bộ theo quy định công ty.
