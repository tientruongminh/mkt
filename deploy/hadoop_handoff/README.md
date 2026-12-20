# Bàn giao nạp Hadoop qua Spark

Giải nén gói này trên Jupyter và mở setup_hadoop.ipynb bằng kernel đã chạy được Spark/Hive trong notebook mẫu của bạn. Điền PIPELINE_ROOT, DATABASE và kiểm tra HDFS_ROOT ở ô cấu hình. Chạy lần lượt các ô tạo bảng, nạp Gold, nạp review và kiểm tra dữ liệu.

Notebook dùng lại SparkSession có enableHiveSupport và Hadoop FileSystem của Spark. Bạn cần quyền tạo bảng tại database đích và ghi vào HDFS_ROOT. Notebook mẫu chỉ thể hiện quyền đọc hiện có, nên quyền ghi cần được xác nhận trên cụm.

## Các bảng

- mi_observations_v1 — số đã duyệt.
- mi_documents_v1 — phiên bản PDF và metadata.
- mi_lineage_v1 — nối số với câu trích và trang PDF.
- mi_empty_cells_v1 — lý do ô thiếu thông tin.
- mi_companies_v1 — danh sách công ty trong lô Gold.
- mi_insights_v1 — insight đã duyệt theo hợp đồng Gold hiện tại.
- mi_review_figures_v1 — các bản ghi trích số cùng trạng thái, bao gồm excluded.
- mi_research_insights_v1 — insight khám phá, công ty/chủ đề mới và trạng thái duyệt.
- mi_review_batches_v1 — snapshot review đã nạp hoàn tất.

Sáu bảng Gold dùng batch_id. Ba bảng review dùng snapshot_id. Dữ liệu cập nhật bằng lô/snapshot mới. Chạy lại cùng input dùng lại snapshot đã có, giữ lịch sử các lượt trước. Bảng review có payload lưu đầy đủ bản ghi gốc; evidence_path trỏ đến bản gốc theo checksum trên HDFS. Khi đọc review, chọn snapshot mới nhất từ mi_review_batches_v1 rồi lọc cả hai bảng dữ liệu theo cùng snapshot_id. Để hiển thị ứng viên chờ duyệt, lọc status = 'under_review'; số đã bị loại có status = 'excluded'.

Pipeline cần hoàn tất trên Python 3.9 trước. Bước nạp Hadoop đọc các file đã xuất qua Spark SQL và Hadoop JVM, có cú pháp Python 3.6+. Giữ kernel Spark đang hoạt động trong môi trường công ty. Spark driver cần nhìn thấy các đường dẫn local của STATE.

## Phạm vi kiểm chứng

Đã đối chiếu schema Gold với mã ghi Parquet, kiểm tra ánh xạ dữ liệu review, liên kết bản gốc, ID snapshot ổn định và cú pháp notebook/helper cho Python 3.6. Chưa có quyền truy cập cụm để kiểm thử Spark SQL, quyền HDFS và metastore thực tế. Backend cần được nối thêm để đọc các bảng review mới. Gói này thực hiện bước tạo bảng và nạp dữ liệu.

Tài liệu API tham khảo
- https://downloads.apache.org/spark/docs/2.4.8/sql-data-sources-load-save-functions.html
- https://hadoop.apache.org/docs/r3.0.0/api/org/apache/hadoop/fs/FileContext.html
- https://commons.apache.org/proper/commons-codec/apidocs/org/apache/commons/codec/digest/DigestUtils.html
