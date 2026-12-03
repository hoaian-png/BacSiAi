# Nhật Ký Tiến Độ Dự Án

## 03/12/2026 — Hoàn thành Khắc phục Toàn bộ Phát hiện Tái Kiểm Tra (`run_20261203_161213`)
- **Phủ định & Từ chối thống nhất (`bo_tra_loi_chatbot.py`, `khu_vuc_hang_loat.py`):**
  - Đã sửa `strip_negated_clauses` xử lý đúng ngoại lệ `"không chỉ / not only"`, danh sách phủ định (`sốt, ho hay khó thở`), mệnh đề khẳng định mới (`và tôi bị sốt cao`), và ánh xạ `cough coughing`.
  - Áp dụng hợp đồng `status` (`ok`/`rejected`) + `reason` (`empty_input`, `all_negated`, `no_symptom_detected`) thống nhất cho Chat, nhập nhiều dòng và CSV (từ chối `"hello"`, `"Tôi không ho, không sốt"` ở mọi lối nhập, giữ thứ tự batch hỗn hợp).
- **Ensemble & Bảo vệ Artifact (`app_streamlit.py`, `train_15_to_hop.py`):**
  - Chấp nhận và chạy đúng mô hình đơn khi trọng số Validation chỉ có 1 model dương (`degraded_to_single_model=True`), kiểm tra `run_id`, thứ tự lớp và tổng trọng số `= 1.0`.
  - Cách ly `--dataset` đơn lẻ vào `runs/<run_id>/`; full run dùng staging nguyên tử và ghi `git_commit`, `git_dirty`, `source_hash` vào `manifest_run.json`.
- **Chính sách Nhãn mâu thuẫn (`split_20261203_161036`):**
  - Giữ `40` vector majority thực sự, loại bỏ `1.255` vector hòa phiếu khỏi benchmark đơn nhãn (`audit_vector_mau_thuan_tabular.json`), còn `52.750` mẫu bảng (`54.880` tổng 3 bộ).
- **Evaluator Tiếng Việt (`danh_gia_chatbot_tieng_viet.py`):**
  - Chuẩn hóa đối chiếu theo symptom ID, tính `TP/FP/FN` trên mọi câu (`Precision=1.0`, `Recall=0.9429`, `F1=0.9706`, `negation_violations=0`, `rejection_rate=1.0`, `false_rejection_rate=0.1333`, `E2E Top-1=0.4286`, `Top-3=0.7143`).
- **Kiểm thử toàn diện (`pytest`):** **39/39 PASSED** (`384.31s`), không có test nào bị skip hoặc `xfail`.


## 03/12/2026 — Kiểm tra thư mục và đồng bộ GitHub
- Rà soát các file đưa lên Git: mã nguồn, cấu hình giao diện, 3 bộ dữ liệu và split manifest, 15 mô hình, notebook EDA, kết quả thực nghiệm, kiểm thử và nhật ký.
- Chặn lịch sử chat cá nhân, secrets, môi trường ảo, cache, log và file tạm bằng .gitignore; không xóa dữ liệu cá nhân tại máy.
- Lưu 15 tệp .joblib bằng Git LFS, tổng tải khoảng 1,6 GB; không đưa blob trên 100 MiB vào Git thường.
- Đồng bộ số mẫu trong README/PROJECT từ 05_ket_qua/thong_ke_du_lieu.json; bổ sung hướng dẫn Git LFS và chạy app cổng 8501.
- Kiểm tra: cú pháp Python và JSON hợp lệ; AppTest khởi động 3 tab không lỗi; pytest đạt 39/39 trong 358,83 giây. Còn 190 cảnh báo sklearn về tổng xác suất, chưa xử lý trong phạm vi đồng bộ này.
- Quét mẫu khóa bí mật trong các tệp văn bản phù hợp không thấy kết quả; danh sách stage không chứa file tạm/cache/log/lịch sử chat hoặc secrets. Giữ nguyên byte file dữ liệu gốc, không sửa khoảng trắng nguồn.
