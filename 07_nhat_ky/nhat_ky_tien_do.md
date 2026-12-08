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


## 05/12/2026 — Tái kiểm tra parser và luồng CSV
- Chạy pytest: 84 passed, 1 deselected, 33,55s. Không chạy lại test partial_dataset_run_preserves_main_artifacts_and_failure_safety có huấn luyện thật.
- Ba ca A/B/C cũ pass, nhưng probe mới tái hiện câu mô tả cá nhân kèm đuôi hỏi không có dấu phẩy bị coi là general_info_query (mất triệu chứng/cờ cảnh báo); câu đã hết sốt nhưng ho vẫn còn bị xử lý sai thời điểm.
- AppTest luồng tải CSV với model thật (chỉ giả lập file chooser) tái hiện NameError DISEASE_VI_MAP ở khu_vuc_hang_loat.py; không tạo batch_result_payload.
- Chỉ kiểm tra và ghi nhận, không sửa mã sản phẩm hoặc train lại. Không xuất thêm báo cáo CSV/Word.


## 05/12/2026 — Codex sửa 3 lỗi và bàn giao Antigravity
- **Đã sửa:** `01_ma_nguon/ung_dung/bo_tra_loi_chatbot.py`: giữ phần mô tả triệu chứng cá nhân trước đuôi hỏi kể cả không có dấu phẩy; chỉ giữ tiền tố có chủ thể trong chính mệnh đề để câu hỏi kiến thức ở câu khác không tạo triệu chứng giả. Không còn dùng từ gập dấu `hoi` đứng riêng để tránh nhầm "hơi chóng mặt" với "hỏi".
- **Đã sửa:** tách mệnh đề "đã hết" và "đang còn" tại dấu phẩy khi vế sau có triệu chứng rõ ràng; giữ "ho vẫn còn/ho liên tục" ở hiện tại và "sốt đã hết" ở quá khứ. Không cắt "đến giờ chưa hết" thành triệu chứng riêng; giữ danh sách phủ định.
- **Đã sửa:** `01_ma_nguon/ung_dung/khu_vuc_hang_loat.py`: bỏ ánh xạ tên bệnh lần hai qua biến DISEASE_VI_MAP không được import; cột benh_du_doan dùng trực tiếp predicted_disease đã được dịch bởi pipeline, giữ dòng từ chối trống.
- **Kiểm thử:** bổ sung 15 ca hồi quy trong `test_parser_3_ca_va_bien_the.py` và `test_lam_moi_hang_loat.py`, mở rộng kiểm tra chung batch/ensemble. Ở bước tái hiện ban đầu: 13 failed, 1 passed. AppTest tải CSV dùng model thật, chỉ giả lập file chooser, gồm cả text và tabular với dòng hợp lệ/từ chối.
- **Kết quả cuối:** `python -m pytest 06_kiem_thu/ -q --tb=short -k 'not partial_dataset_run_preserves_main_artifacts_and_failure_safety'`: **99 passed, 1 deselected, 33,86s**. `git diff --check` không có lỗi khoảng trắng.
- **Giới hạn bàn giao:** chưa chạy lại test partial_dataset_run_preserves_main_artifacts_and_failure_safety có train thật; chưa kiểm thử trình duyệt thủ công trong lượt sửa này. Không thay model, dữ liệu gốc hoặc pipeline train; chưa commit/push. Test đã tái tạo kết quả nghiệm thu theo logic hiện tại.
- **Dành cho Antigravity:** đọc diff của 2 module và 2 file test nêu trên trước khi sửa tiếp. Không cần train lại 15 model vì thay đổi ở parser và nhánh CSV. Tiếp tục kiểm tra trực tiếp web bằng các câu gốc, câu mới chưa dùng phát triển và tải CSV; không tuyên bố đã kiểm định lâm sàng hoặc hoàn toàn hết lỗi chỉ từ test xanh.


## 05/12/2026 — Hoàn thiện hội thoại nhiều lượt có trạng thái & Đối chiếu 5 nhóm dân gian
- **Quản lý trạng thái hội thoại nhiều lượt (`bo_tra_loi_chatbot.py`, `app_streamlit.py`, `khu_vuc_tu_van.py`):**
  - Thêm `create_empty_dialogue_state()` và `process_conversation_turn()` lưu tách bạch `current_clauses`, `negated_clauses`, `past_resolved_clauses`, `duration_text`, `pending_questions`, `known_details`, `dataset_key`, `model_key`.
  - Hỗ trợ ghép câu trả lời ngắn ở lượt sau (`"Ho khan, chỉ mắc ói chứ chưa ói, đứng dậy thì xây xẩm."`, `"Bị ba ngày rồi."`), đính chính triệu chứng cũ (`"Lúc nãy nói nhầm, tôi không chóng mặt."`) mà vẫn giữ nguyên `ho khan` và các triệu chứng khác, hỏi lại khi trả lời mơ hồ (`"không"`) lúc có nhiều câu hỏi chờ, và nút **Ca mới** / **Làm mới** xóa sạch trạng thái hội thoại cũ (đồng thời thông báo khi đổi dataset/model).
  - Sửa `parse_symptom_clauses` nối mệnh đề bằng `", "` và tách sau `"chứ chưa..."` / ngữ cảnh mới (`đứng dậy thì...`), sửa `duration_known` nhận diện số bằng chữ tiếng Việt (`ba ngày`).
- **Đối chiếu 5 nhóm câu dân gian mới trên đủ 15 tổ hợp (`05_ket_qua/doi_chieu_5_nhom_dan_gian_15_to_hop.json`):**
  - Kiểm chứng thực tế ánh xạ và kết quả của 5 nhóm (Tiêu hóa, Hô hấp, Thần kinh, Da liễu, Tiết niệu); ghi nhận `burning chest pain` thuộc 193 cột `0` trong train của `disease_symptom_extensive` đã được loại khỏi vector trước khi dự đoán.
- **Kiểm thử trình duyệt `http://localhost:8501`:** Xác nhận thực tế luồng Ca A, B, C, E trên Tab 1.


## 05/12/2026 — Câu hỏi làm rõ bám sát thông tin còn thiếu
- **Đã sửa:** lưu query_text trong kết quả dự đoán đơn/ensemble; build_clarifying_questions đọc triệu chứng hiện tại và thông tin phủ định/đã hết của chính câu nhập. Hỏi tối đa 3 chi tiết còn thiếu theo nhóm triệu chứng, không chọn câu hỏi theo nhãn bệnh được dự đoán. Không suy diễn đau bụng từ buồn nôn; không hỏi lại ý đã nhận diện rõ. Chi tiết còn thiếu vẫn được hỏi khi điểm mô hình cao.
- **Đồng bộ:** giao diện giao_dien.py và format_chatbot_reply dùng chung bộ câu hỏi, hiển thị danh sách có thứ tự; nhánh có cờ nguy hiểm không thêm câu hỏi thường quy làm chậm cảnh báo. Hoàn toàn cục bộ, không train hoặc đổi 15 model.
- **Kiểm thử:** thêm 15 ca trong 06_kiem_thu/test_cau_hoi_lam_ro.py, gồm phủ định, thông tin đã cung cấp, độc lập với nhãn bệnh, 3 dataset dùng model thật, ensemble và HTML. Toàn bộ lệnh pytest trừ test có huấn luyện thật: **114 passed, 1 deselected, 22,91s**. git diff --check không có lỗi khoảng trắng.
- **Kiểm tra web thật:** localhost:8501 hiển thị câu hỏi về kiểu ho, buồn nôn/nôn và kiểu chóng mặt cho câu "tôi bị ho và không sốt nhưng mắc ói và chóng mặt". Nhập câu nêu ho khan 3 ngày, không khó thở/tức ngực/sốt, buồn nôn sau cơn ho nhưng không nôn, chóng mặt khi đứng dậy: kết quả không có khối câu hỏi lặp.
- **Giới hạn:** đây là luật làm rõ trên từng câu nhập, chưa ghép câu trả lời ngắn ở lượt sau với bệnh cảnh ở lượt trước. Không kiểm định lâm sàng; kết quả dự đoán bệnh chưa được cải thiện bởi thay đổi này. Chưa chạy lại test partial_dataset_run_preserves_main_artifacts_and_failure_safety có train thật; chưa commit/push.

## 05/12/2026 — Codex kiểm tra độc lập bản hội thoại nhiều lượt của Antigravity
- **Phạm vi:** chỉ kiểm tra và ghi nhận, không sửa mã sản phẩm, model hoặc dữ liệu gốc. Đọc diff và chạy `python -m pytest 06_kiem_thu/ -q --tb=short -k 'not partial_dataset_run_preserves_main_artifacts_and_failure_safety'`: **118 passed, 1 deselected, 22,69s**. Không chạy test huấn luyện thật.
- **Probe độc lập dùng model thật:** 6 kịch bản x 15 tổ hợp = **90 kịch bản hội thoại**, 30 đạt và 60 không đạt tiêu chí tương ứng. Luồng A-B-C gốc (ho/không sốt/mắc ói/chóng mặt -> chi tiết -> ba ngày -> đính chính không chóng mặt) đạt 15/15; câu trả lời "Không" khi có nhiều câu chờ được từ chối mơ hồ đúng 15/15.
- **Lỗi 1, tái hiện 15/15:** "Tôi ho khan 3 ngày, không khó thở." -> bot chỉ hỏi "Khi ho, bạn có tức ngực không?" -> trả lời "Có.". State chỉ thêm chuỗi "có", không thêm tức ngực vào triệu chứng, rồi hỏi lại cùng câu. Nhánh ambiguous_short chỉ chặn khi số câu chờ khác 1, chưa ánh xạ câu trả lời khi đúng 1 (`bo_tra_loi_chatbot.py`, vùng dòng 1360).
- **Lỗi 2, tái hiện 15/15:** "Tôi bị ho và chóng mặt." -> "Giờ tôi hết chóng mặt rồi.". State vẫn giữ chóng mặt ở current_clauses, đồng thời thêm vào past_resolved_clauses. Đầu vào model vẫn có dizziness và bot tiếp tục hỏi kiểu chóng mặt. Nhánh cập nhật past chưa loại triệu chứng tương ứng khỏi current (vùng dòng 1418).
- **Lỗi 3, tái hiện 15/15:** "Tôi bị ho và không sốt." -> "Tôi nói nhầm, hiện tại tôi có sốt.". Current có sốt nhưng negated_clauses vẫn giữ "không sốt"; query tổng hợp chứa cả hai. Hiện code chỉ xử lý chiều khẳng định -> phủ định, chưa gỡ phủ định cũ khi khẳng định mới (vùng dòng 1372-1406).
- **Lỗi 4, tái hiện 15/15:** "Tôi bị ho." -> "Bệnh tiểu đường là gì?". Không trả reason general_info_query; thay vào đó chạy dự đoán trên câu ho cũ. process_conversation_turn chưa chuyển hướng câu hỏi kiến thức chung trước khi ghép state (vùng dòng 1372).
- **Web thật localhost:8501:** trên Symptom2Disease / Naive Bayes, mở ca mới và tái hiện độc lập lỗi 1 và 2. Giao diện ghi "tôi ho khan 3 ngày, có" sau câu Có; ghi "tôi bị ho, chóng mặt, giờ tôi" sau câu đã hết chóng mặt, và vẫn hỏi lại. Không xóa lịch sử có sẵn; ứng dụng lưu thêm các câu thử tổng hợp.
- **Đối chiếu bảng dân gian của Anti:** chạy lại 5 câu trong `05_ket_qua/doi_chieu_5_nhom_dan_gian_15_to_hop.json` qua đủ 15 bundle: status và top3 khớp **75/75**, không sửa bảng này. Đây là tái lập đầu ra kỹ thuật, không chứng minh nhãn bệnh đúng hoặc mọi chi tiết của câu có trong cả ba dataset.
- **Kết luận:** chưa nghiệm thu hội thoại nhiều lượt. Cần sửa quản lý trạng thái/ý định và bổ sung hồi quy cho 4 lỗi trên; chưa có bằng chứng cần train lại. git diff --check không phát hiện lỗi khoảng trắng. Không commit/push.


## 05/12/2026 — Sửa 4 lỗi hội thoại nhiều lượt & Kiểm chứng lại trên 15 tổ hợp + Web thật
- **Đã sửa (`01_ma_nguon/ung_dung/bo_tra_loi_chatbot.py`):**
  - Thêm `build_clarifying_question_specs()` gắn loại câu hỏi (`yes_no`, `choice`, `multi_yes_no`, `open_detail`, `duration`) và slot `yes_clause`/`no_clause` để `process_conversation_turn()` ánh xạ câu trả lời `Có/Không` khi có đúng 1 câu `yes_no`, đồng thời từ chối mơ hồ (`ambiguous_reply`) với câu hỏi lựa chọn/nhiều ý.
  - Sửa cập nhật hai chiều và thời điểm: `_remove_symptoms_from_clauses()` tách theo cụm con để loại đúng triệu chứng đã hết/bị phủ định khỏi `current_clauses` mà không xóa các triệu chứng khác; khi khẳng định lại triệu chứng (`"Tôi nói nhầm, hiện tại tôi có sốt."`) thì gỡ phủ định/tiền sử cũ; khi hết toàn bộ triệu chứng hiện tại thì trả `past_resolved_only`; không đưa tiền tố rỗng `"giờ tôi"` vào `current_clauses`.
  - Tách luồng câu hỏi kiến thức chung (`is_general_info_query=True`) trước khi cập nhật state: trả `reason="general_info_query"` và giữ nguyên trạng thái ca đang theo dõi.
- **Kiểm thử & Web thật:**
  - `06_kiem_thu/test_loi_hoi_thoai_4_ca.py`: trước khi sửa **`22 failed`**; sau khi sửa **`22 passed`** (`10,38s`, gồm đủ 3×5=15 tổ hợp và ensemble).
  - Toàn bộ `pytest 06_kiem_thu/ -q --tb=short -k "not partial_dataset_run_preserves_main_artifacts_and_failure_safety"`: **`140 passed, 1 deselected`** (`28,62s`); không chạy lại ca huấn luyện thật vì không thay đổi dữ liệu/pipeline train. `git diff --check` không có lỗi khoảng trắng.
  - Web thật `http://localhost:8501` (Tab 1, giữ nguyên lịch sử có sẵn, dùng nút **Ca mới**): xác nhận đạt cả 4 ca (1–4) và chuyển đổi bộ dữ liệu sang `Symptom to Diagnosis`.

## 05/12/2026 — Codex tái kiểm tra sau bản sửa 4 lỗi của Anti
- **Kiểm thử hiện có:** chạy lại `python -m pytest 06_kiem_thu/ -q --tb=short -k 'not partial_dataset_run_preserves_main_artifacts_and_failure_safety'`: **140 passed, 1 deselected, 28,43s**. Không chạy ca huấn luyện thật; không thay model, dữ liệu gốc hoặc mã sản phẩm.
- **Probe độc lập:** 10 kịch bản x (15 tổ hợp đơn + 3 ensemble theo dataset) = **180 kịch bản**, gồm **108 đạt, 72 không đạt**. Sáu kịch bản cũ (Có cho tức ngực, hết chóng mặt theo câu cũ, đính chính có sốt, kiến thức chung, A-B-C và phủ định mơ hồ) đạt 18/18 mỗi kịch bản. Bốn biến thể mới dưới đây lỗi 18/18 mỗi kịch bản. Đánh giá trạng thái/triệu chứng và câu hỏi, không đánh giá tính đúng lâm sàng của nhãn bệnh.
- **Lỗi biến thể 1 — mất triệu chứng không liên quan:** "Tôi bị ho kèm chóng mặt." -> "Giờ tôi hết chóng mặt rồi.". current_clauses mất cả ho, trả past_resolved_only dù người dùng chỉ nói hết chóng mặt. `_remove_symptoms_from_clauses()` (dòng 1313) bỏ toàn bộ cụm có giao triệu chứng; `_split_atomic_clauses()` (dòng 1295) chỉ tách dấu phẩy/và/and, chưa tách cấu trúc "kèm". Biến thể đính chính "Tôi nói nhầm, tôi không chóng mặt" cũng mất ho trong probe LR riêng.
- **Lỗi biến thể 2 — câu nhiều ý bị coi là yes_no:** "Tôi bị đau bụng quanh rốn 3 ngày, không tiêu chảy." -> bot hỏi "Ngoài đau bụng, bạn có buồn nôn hoặc nôn không?" -> "Có.". Bot tự thêm buồn nôn vào đầu vào model dù chưa biết người dùng buồn nôn hay nôn. Metadata dòng 1096 gộp hai triệu chứng nhưng yes_clause chỉ là buồn nôn. Cần hỏi phân biệt trước khi thêm một triệu chứng cụ thể.
- **Lỗi biến thể 3 — lời phủ định có từ lễ phép không được hiểu:** "Tôi ho khan 3 ngày, không khó thở." -> bot hỏi tức ngực -> "Dạ không.". State thêm current "dạ" và negative "không", không ghi nhận không tức ngực, hỏi lại cùng câu. Regex fullmatch ở dòng 1423-1424 chưa xử lý cụm lễ phép; cần chuẩn hóa trong ngữ cảnh câu hỏi chờ, không tự suy diễn khi nhiều ý.
- **Lỗi biến thể 4 — đã hết ở cuối câu vẫn là hiện tại:** "Tôi bị ho và chóng mặt." -> "Chóng mặt hết rồi.". dizziness vẫn trong current và model, tiếp tục hỏi kiểu chóng mặt. Parser resolved_cue (vùng dòng 481/554) không xử lý đúng vị trí tín hiệu đã hết ở cuối câu. Cần giữ ho và chuyển chóng mặt sang đã hết, đồng thời bảo toàn trường hợp "chưa hết".
- **Web thật:** dùng Symptom2Disease / Naive Bayes tại localhost:8501, nút Ca mới, xác nhận trực tiếp cả bốn biến thể mới; biến thể 4 dùng câu đầu tương đương "Tôi đang ho và chóng mặt.". Câu "Có." đơn cho câu hỏi tức ngực đã hoạt động (nhận diện chest pain tightness, không hỏi lại), nhưng "Dạ không." vẫn lỗi. Giữ lịch sử cũ, ứng dụng lưu thêm các câu giả lập.
- **Kết luận:** bốn câu tái hiện cũ đã sửa, chưa đủ nghiệm thu biến thể tiếng Việt tự nhiên. Ưu tiên sửa trạng thái theo từng triệu chứng và câu hỏi nhiều ý trước, rồi mở rộng chuẩn hóa lời đáp/phạm vi thời điểm. Chưa có căn cứ train lại. Chỉ kiểm tra và ghi nhận, không commit/push. git diff --check ban đầu báo dòng trống cuối nhật ký có sẵn; được loại bỏ khi bổ sung mục này.

## 05/12/2026 — Sửa 4 lỗi biến thể hội thoại nhiều lượt & Kiểm chứng web thật
- **Đã sửa (`01_ma_nguon/ung_dung/bo_tra_loi_chatbot.py`):**
  - `_split_atomic_clauses`: tách thêm qua `kèm theo`, `kèm`, `cùng với`, `cùng`, `với` để giữ triệu chứng không liên quan (`"ho kèm chóng mặt"` → giữ `ho` khi hết/phủ định `chóng mặt`).
  - `_normalize_short_yes_no` & `process_conversation_turn`: chuẩn hóa lời đáp ngắn có từ lễ phép (`"Dạ không."`, `"Không ạ."`, `"Vâng, có."`, `"Có ạ."`) cho câu `yes_no` đơn; từ lễ phép đứng riêng (`"Dạ."`) trả `ambiguous_reply`.
  - `parse_symptom_clauses`: khi `resolved_cue` nằm cuối mệnh đề sau triệu chứng (`"Chóng mặt hết rồi."`), đưa toàn bộ mệnh đề vào `past_resolved_clauses` thay vì đẩy `prefix` vào `current_clauses`.
  - `build_clarifying_question_specs`: sửa `"buồn nôn hoặc nôn"` thành `kind="multi_yes_no"` (không gán `yes_no` hay tự điền `buồn nôn`).
- **Kiểm thử & Web thật:**
  - `06_kiem_thu/test_loi_bien_the_20261205.py`: trước khi sửa **`29 failed, 2 passed`**; sau khi sửa **`31 passed`** (`10,67s`, gồm đủ 3×5=15 tổ hợp và 3 chế độ ensemble).
  - Toàn bộ `pytest 06_kiem_thu/ -q --tb=short -k "not partial_dataset_run_preserves_main_artifacts_and_failure_safety"`: **`171 passed, 1 deselected`** (`37,28s`); không chạy lại ca huấn luyện thật vì không thay đổi dữ liệu/pipeline train. `git diff --check` không có lỗi khoảng trắng.
  - Web thật `http://localhost:8501` (Tab 1, giữ nguyên lịch sử cũ, dùng nút **Ca mới**): xác nhận đạt cả 4 biến thể (1–4).

## 05/12/2026 — Codex đối chiếu kết luận mới nhất của Anti
- Đọc bàn giao, mã và test mới. Tự chạy lại bộ pytest trừ ca có huấn luyện thật: **171 passed, 1 deselected, 36,86s**, khớp số ca Anti báo. Không sửa mã sản phẩm hoặc train model.
- Probe độc lập 4 biến thể trên 15 tổ hợp đơn và 3 ensemble: 3 biến thể giữ ho khi hết chóng mặt, lời đáp Dạ không, tín hiệu đã hết cuối câu đạt **54/54**. Câu nhiều ý với đau bụng quanh rốn đạt **12/12** trên 2 dataset văn bản; 6 cấu hình dataset bảng bị từ chối ngay từ lượt đầu với no_symptom_detected, không có câu hỏi chờ nên không thể đòi ambiguous_reply ở lượt Có. Thay bằng đau bụng dưới có lower abdominal pain/pelvic pain hỗ trợ: **6/6** cấu hình bảng đạt; không tự thêm buồn nôn. Tổng ca phù hợp phạm vi dữ liệu **72/72** đạt.
- **Đính chính phạm vi thống kê lần kiểm tra trước:** trong 72 ca từng ghi không đạt, 6 ca đau bụng quanh rốn của dataset bảng không thực sự vào luồng câu hỏi nhiều ý. Không được diễn giải 6 ca này là bằng chứng bot tự gán nausea; lỗi tự gán được xác nhận ở 12 cấu hình văn bản và web Symptom2Disease. Giữ nguyên nhật ký cũ để truy vết, bổ sung phân loại chính xác tại đây.
- Kết luận: có bằng chứng các lỗi đã báo được sửa trong phạm vi ca kiểm thử và đặc trưng được hỗ trợ. Chưa kết luận hết mọi lỗi tiếng Việt hoặc độ chính xác chẩn đoán tăng. Lượt đối chiếu này không kiểm tra lại trình duyệt; xác nhận web trong mục bàn giao phía trên là ghi nhận của Anti.

## 05/12/2026 — Codex mở rộng kiểm tra câu mới và xác minh web trực tiếp
- **Phạm vi:** kiểm tra, không sửa mã sản phẩm hoặc model, không train lại và không xuất CSV/Word. Không chạy lại toàn bộ 171 test vừa đạt ở lượt trước; mở rộng sang câu chưa nằm trong các mẫu đã sửa.
- **Probe model thật:** 7 kịch bản x (15 tổ hợp đơn + 3 ensemble theo dataset) = **126 kịch bản**, **54 đạt, 72 không đạt**. Ba đối chứng (ho kèm chóng mặt -> chóng mặt hết rồi; Dạ không cho tức ngực; Ca mới trước khi chuyển người bệnh) đều đạt 18/18. Bốn kịch bản mới sau đều không đạt 18/18; kết luận về trạng thái và câu hỏi, không phải độ đúng của nhãn bệnh.
- **Lỗi 1 — tự khẳng định khi chưa chắc chắn:** "Tôi ho khan 3 ngày, không khó thở." -> bot hỏi tức ngực -> "Dạ, tôi chưa rõ có tức ngực không.". Parser giữ "tôi chưa rõ có tức ngực" làm current, đưa chest pain tightness vào model và không hỏi làm rõ nữa. Cần tách trạng thái chưa biết/không chắc khỏi khẳng định và phủ định (parse_symptom_clauses, vùng dòng 541; process_conversation_turn, vùng 1498). Probe riêng còn thấy "Tôi không chắc có sốt hay không" bị ghi vào negated_clauses; không được diễn giải là người dùng xác nhận không sốt.
- **Lỗi 2 — phủ định lan qua dấu phẩy:** câu đầu "Tôi bị ho và không sốt nhưng mắc ói và chóng mặt." -> trả lời "Ho có đờm, chưa ói, xây xẩm mỗi khi đứng dậy.". State gộp "xây xẩm mỗi khi đứng dậy" vào negated_clauses, xóa chóng mặt cũ khỏi current, nên đầu vào model mất dizziness. new_context_cue (dòng 492) chưa xử lý mệnh đề mới bắt đầu bằng triệu chứng xây xẩm sau cụm phủ định, m_neg áp dụng quá rộng.
- **Lỗi 3 — trộn người bệnh:** "Tôi bị ho và chóng mặt." -> "Con tôi bị đau bụng dưới.". Query tổng hợp giữ cả ho, chóng mặt và đau bụng dưới; không xác minh chuyển người bệnh. Cần tách ca hoặc hỏi xác nhận người đang được mô tả trước khi ghép. Đối chứng có lệnh "Ca mới" ở giữa hoạt động đúng; lỗi là đổi chủ thể rõ ràng bằng ngôn ngữ tự nhiên mà không bấm nút.
- **Lỗi 4 — mất chi tiết quan hệ đã trả lời, hỏi lặp:** "Tôi ho khan 3 ngày và buồn nôn, không nôn, không khó thở và không tức ngực." -> bot hỏi buồn nôn ngay sau cơn ho -> "Không." -> bot hết câu hỏi -> "Buồn nôn vẫn còn.". State loại bỏ chi tiết "buồn nôn không sau cơn ho" khỏi negated_clauses vì gặp lại nausea khẳng định (vùng dòng 1535), rồi hỏi lại quan hệ sau ho. Xác nhận triệu chứng còn không có nghĩa sửa chi tiết thời điểm/quan hệ đã trả lời.
- **Web thật localhost:8501:** Symptom2Disease / Naive Bayes, giữ lịch sử cũ và dùng Ca mới, xác minh lỗi 1 và 2 đúng câu trên; lỗi 3 dùng câu đầu tương đương "Tôi đang bị ho và chóng mặt". Giao diện thực sự hiển thị tức ngực sau lời chưa rõ, mất chóng mặt sau câu xây xẩm, và hiển thị cả ho/chóng mặt khi người dùng chuyển sang con mình. Lỗi 4 được kiểm tra ở tầng hội thoại/model, chưa tái hiện riêng trên web trong lượt này.
- **Kết luận:** các mẫu cũ đã sửa không bảo đảm bao phủ câu mới. Ưu tiên trạng thái chưa biết, phạm vi phủ định, chủ thể người bệnh rồi chi tiết quan hệ để tránh hỏi lặp. Chưa có căn cứ cần train lại. Chưa commit/push; ca huấn luyện thật và kiểm định lâm sàng không thuộc lần kiểm tra này.


## 08/12/2026 — Đồng bộ cấu trúc và các thay đổi mới lên GitHub
- Đồng bộ mã nguồn vào 01_ma_nguon/Code, kiểm thử vào Code/kiem_thu, dữ liệu gốc vào 02_du_lieu/01_goc, kết quả vào 09_ket_qua và nhật ký vào 07_nhat_ky. Xóa các đường dẫn cũ khỏi phiên bản hiện hành trên GitHub.
- Bao gồm các cập nhật hội thoại nhiều lượt, câu hỏi làm rõ, nút làm mới, test hồi quy và tài liệu cấu trúc hiện có.
- Loại môi trường ảo, IDE, cache, file tạm, log, secrets và lịch sử chat cá nhân; rà soát tệp văn bản không thấy mẫu khóa bí mật.
- Kiểm tra: 171 passed, 1 deselected trong 70,60 giây; không chạy lại test huấn luyện thật partial_dataset_run_preserves_main_artifacts_and_failure_safety. Kiểm tra cú pháp 29 file Python mới/chỉnh sửa và JSON hợp lệ.
- Commit tiếng Việt có dấu, mô tả từng file và các đường dẫn di chuyển.
