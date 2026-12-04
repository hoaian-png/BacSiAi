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


## 04/12/2026 — Kiểm thử hỏi đáp tiếng Việt dân gian trên web
- Hỏi riêng 40 câu trên đủ 3 dataset × 5 model tại localhost:8501: 600 cấu hình câu hỏi đã kiểm đếm; bổ sung 6 câu đối chứng bám mẫu/feature thật, mỗi câu trên 5 model tương ứng (30 lượt). Không xuất thêm CSV/JSON kết quả theo yêu cầu người dùng.
- Mỗi model trên hai bộ text từ chối 24/40 câu; mỗi model tabular từ chối 25/40. Đây là tỷ lệ không nhận diện, không phải tỷ lệ chẩn đoán sai. Tái hiện ánh xạ sai kiến bò thành kiến bu/triệu chứng tiết niệu, mất ho khạc đờm và mất mệnh đề sau phủ định.
- Đọc dữ liệu gốc, train/clean_full và encoder thật: 40 câu không có nguyên văn trong hai bộ text. Các triệu chứng liên quan được đối chiếu từng nhóm; không gán nhãn bệnh duy nhất cho câu mơ hồ. Bộ bảng hiện 52.750 mẫu, 50 nhãn, 193/377 feature luôn bằng 0 trong train và clean_full; tiểu đường/sốt xuất huyết/zona/đột quỵ không thuộc 50 nhãn đang phục vụ.
- Không train hoặc sửa mã sản phẩm. Bàn giao nhận xét và prompt sửa/train qua chat; cần ưu tiên parser, ánh xạ triệu chứng và kiểm tra phạm vi dữ liệu trước khi quyết định train lại.


## 04/12/2026 — Sửa Parser, Ánh xạ Tiếng Việt Dân Gian, Kiểm soát Phạm vi & Nghiệm thu 3×5 (`bo_tra_loi_chatbot.py`, `giao_dien.py`)
- **Xác minh phạm vi dữ liệu thật (`run_20261203_161213` / `split_20261203_161036`):**
  - Xác nhận `disease_symptom_extensive` có `193/377` cột luôn bằng `0` trong `train.csv` (chỉ `184` cột có dữ liệu học).
  - Xác định nguyên nhân lỗi UTI trên `symptom_to_diagnosis`: trước đây `"đau bụng"` ghép thêm `"sharp stomach pain"` kéo `LogisticRegression` về `peptic ulcer disease`; sau khi tách `"đau bụng dưới"` → `"lower abdominal pain pelvic pain"`, cả 5/5 mô hình `symptom2disease` trả `urinary tract infection`, `RF/XGB` của bộ bảng trả `cystitis`, còn `symptom_to_diagnosis` chỉ có `Naive Bayes` trả `urinary tract infection` do giao thoa từ vựng tự nhiên.
- **Sửa ánh xạ dân gian & phủ định (`bo_tra_loi_chatbot.py`):**
  - Loại bỏ `"bị kiến" → "kiến bu"` gây rò rỉ nhãn tiểu đường từ `"kiến bò"`; tách rõ `"kiến bò"` → `paresthesia tingling`.
  - Bổ sung 8 nhóm cách nói dân gian, hỗ trợ cụm đa từ thiếu dấu, tách mệnh đề phủ định `", chỉ..."` và `", vẫn còn..."` (`"không ho, không sốt, chỉ đau quặn bụng..."`, `"đã hết nôn, vẫn còn chóng mặt..."`).
  - Không tự nâng mức độ (`severe`, `high`) hay tự chêm triệu chứng ngoài câu hỏi.
- **Kiểm soát phạm vi & UI (`bo_tra_loi_chatbot.py`, `giao_dien.py`):**
  - Cảnh báo hoặc từ chối rõ feature thuộc `193` cột `0` trong train (`unsupported_zero_train_features`), từ chối quan niệm dân gian (`folk_concept_needs_symptoms`), tách luồng cảnh báo dấu hiệu nguy hiểm (`red_flag_detected`), giới hạn câu hỏi thuốc/liều dùng (`is_treatment_request`), và sinh câu hỏi làm rõ theo ngữ cảnh khi ít triệu chứng hoặc điểm `< 40%`.
- **Quyết định không train lại:** Lỗi đến từ ánh xạ và parser; không cần train lại `15` mô hình (`run_20261203_161213` được giữ nguyên).
- **Nghiệm thu & Kiểm thử:**
  - Chạy bộ nghiệm thu độc lập 12 câu mới (`02_du_lieu/03_du_lieu_app/tap_nghiem_thu_doc_lap.json`) + bộ dev + lịch sử chat trên đủ `3 × 5` mô hình (`05_ket_qua/ket_qua_nghiem_thu_tieng_viet.json`).
  - Toàn bộ `pytest 06_kiem_thu/`: **52/52 PASSED** (`341.18s`), không có test bị skip hay `xfail`.


## 04/12/2026 (Lần 2) — Đóng toàn bộ lỗi kiểm toán kỹ thuật & Nghiệm thu Đạt/Trượt V2
- **Thống nhất kiểm soát 193 feature = 0 trong train (`feature_scope_metadata.json`, `train_15_to_hop.py`, `bo_tra_loi_chatbot.py`):**
  - Đóng gói `supported_feature_cols` (184 cột) và `zero_train_feature_cols` (193 cột) kèm `run_id`, `split_run_id`, `feature_schema_hash` (`c58e54876b24...`) vào `03_mo_hinh/disease_symptom_extensive/feature_scope_metadata.json` và pipeline `train_15_to_hop.py`.
  - `get_tabular_supported_features(bundle)` kiểm tra chặt `run_id`/`split_run_id`/`feature_schema_hash` (lệch hoặc thiếu sẽ raise `ValueError`), không phụ thuộc đọc `train.csv` lúc chạy app.
  - Thống nhất chính sách cho Chat, nhiều dòng, CSV nhị phân và Ensemble: thực sự loại bỏ cột chưa học khỏi vector `X` (`_zero_unsupported_tabular_columns`) trước khi gọi model, và từ chối `unsupported_zero_train_features` nếu toàn bộ đặc trưng đều thuộc nhóm `0` trong train.
- **Sửa phủ định thiếu dấu, thời điểm triệu chứng, Red-Flag & bộ phận cơ thể (`bo_tra_loi_chatbot.py`, `giao_dien.py`):**
  - `parse_symptom_clauses` xử lý thống nhất có dấu / thiếu dấu / trộn dấu (`khong sot cao, chi dau bung`, `khong ho nhung van sot`, `khong chi dau dau ma con buon non`), tránh va chạm `"ợ chua"` vs `"chưa"`.
  - Tách `current_text` vs `past_resolved_symptoms` (không biến tiền sử `"mấy hôm trước"` / `"hôm qua"` / `"đã hết"` thành triệu chứng hiện tại).
  - `red_flag_detected` chỉ kích hoạt trên triệu chứng hiện tại (loại trừ phủ định, tiền sử đã hết, câu hỏi thông tin chung) và vẫn sàng lọc dấu hiệu nguy hiểm khi trộn khái niệm dân gian (`trúng gió, méo miệng...`).
  - Gỡ `"bắp chân": "leg pain"` đứng riêng; chỉ ánh xạ khi có biểu hiện đi kèm.
- **Kiểm tra câu tiết niệu gốc & Nghiệm thu độc lập V2:**
  - Câu `"Bị tiểu rắt, tiểu buốt, đi tiểu xong vẫn thấy buồn tiểu là bệnh gì?"`: `disease_symptom_extensive` 5/5 mô hình xếp `urinary tract infection` / `cystitis` ở Top-1 & Top-2; `symptom2disease` 3/5 mô hình (`NB/LR/SVC`) trả `urinary tract infection` Top-1; `symptom_to_diagnosis` trả `GERD` / `peptic ulcer` do `"urination"` có `0` mẫu trong train và `"burning"` xuất hiện chủ yếu ở nhóm tiêu hóa (`GERD: 9`, `peptic ulcer: 8` vs `UTI: 2`). Không thêm luật ép nhãn; giữ nguyên 15 model `run_20261203_161213`.
  - Tập nghiệm thu độc lập V2 (`02_du_lieu/03_du_lieu_app/tap_nghiem_thu_doc_lap_v2.json`, 10 ca): `Extraction Recall = 1.0, Precision = 0.8235, F1 = 0.9032`, `status_accuracy = 1.0`, `flag_accuracy = 1.0`, `Top-1 = 0.75 (3/4)`, `Top-3 = 1.0 (4/4)` (`05_ket_qua/ket_qua_nghiem_thu_doc_lap_v2.json`).
  - Toàn bộ `pytest 06_kiem_thu/`: **63/63 PASSED** (`380.71s`), 0 failed, 0 skipped, 0 xfail.


## 04/12/2026 (Lần 3) — Sửa 3 lỗi Parser (Ca A, B, C), Kiểm thử trình duyệt & Nghiệm thu độc lập V3
- **Sửa `parse_symptom_clauses()` trong `bo_tra_loi_chatbot.py` (không train lại model):**
  - **Ca A (Chủ thể & đuôi câu hỏi):** Mở rộng nhận diện chủ thể không bắt buộc có `"bị/có/thấy"` (`Tôi đau ngực...`, `Em nhức đầu...`), tách đuôi câu hỏi (`có nguy hiểm không?`, `chỉ muốn hỏi ... là gì?`) để giữ triệu chứng khẳng định và kích hoạt sàng lọc `red_flag_detected=True` cho `"Tôi đau ngực dữ dội và khó thở, có nguy hiểm không?"`.
  - **Ca B (Thời gian tiếp diễn):** Thêm `ongoing_cue` (`từ ... đến giờ/nay`, `vẫn`, `liên tục`, `chưa hết`, `trở lại`) ưu tiên trước `resolved_cue` để `"Từ hôm qua đến giờ tôi vẫn sốt cao liên tục."` giữ `high fever` ở hiện tại.
  - **Ca C (Thành ngữ mức độ):** Loại trừ `"hết sức"`, `"hết cỡ"`, `"hết mức"` khỏi `resolved_cue` để `"Tôi hết sức mệt mỏi, người cứ lả đi."` giữ `fatigue` ở hiện tại.
- **Chuẩn hóa báo cáo V2 & Nghiệm thu độc lập V3 (`tap_nghiem_thu_doc_lap_v3.json`):**
  - V2 (`10` câu duy nhất, `30` cặp câu–dataset, đánh giá bằng **`1` mô hình `Logistic Regression`**): chỉ `2` câu có **nhãn QA kỹ thuật nội bộ** (`4` cặp câu–dataset, `Top-1 = 3/4 = 0.75`, `Top-3 = 4/4 = 1.0`), chưa thẩm định lâm sàng.
  - V3 (`8` câu mới không dùng để tuning, đánh giá trên đủ **`15` tổ hợp = `120` lượt**): `Extraction Precision = 1.0, Recall = 1.0, F1 = 1.0`, `status_accuracy = 1.0`, `flag_accuracy = 1.0`, `1` câu có nhãn QA kỹ thuật (`10` lượt ở `symptom2disease` & `symptom_to_diagnosis`: `Top-1 = 1.0, Top-3 = 1.0`) (`05_ket_qua/ket_qua_nghiem_thu_doc_lap_v3.json`).
- **Kiểm thử tích hợp `http://localhost:8501`:** Xác nhận thực tế 3 ca A, B, C đạt trên Tab 1 Chat (`Naive Bayes`), chế độ Hội chẩn 3 mô hình (Ensemble) và Tab 3 nhiều dòng.




## 04/12/2026 — Làm mới dự đoán hàng loạt
- Thêm nút Làm mới cạnh tiêu đề trang Dự đoán hàng loạt: xóa nội dung nhập, tệp CSV đã chọn và kết quả cũ; giữ nguyên dataset/model và cách nhập.
- Kiểm thử riêng 2/2 đạt: xóa nội dung/kết quả và khởi tạo lại uploader CSV. Xác nhận nút hiển thị tại localhost:8501.
- Chưa commit/push.


## 04/12/2026 — Đồng bộ thay đổi mới lên GitHub
- Rà soát 18 file mã nguồn, dữ liệu kiểm thử, metadata, kết quả nghiệm thu và nhật ký; giữ nguyên các quy tắc loại cache/log/file tạm/secrets/lịch sử chat.
- Kiểm thử: 84 passed, 1 deselected trong 21,18 giây; không chạy lại test partial_dataset_run_preserves_main_artifacts_and_failure_safety có huấn luyện thật, tránh huấn luyện dài trong tác vụ đồng bộ.
- Commit tiếng Việt có dấu, mô tả riêng thay đổi của từng file.
