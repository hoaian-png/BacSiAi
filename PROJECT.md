# PROJECT.md — Đặc Tả Kỹ Thuật Dự Án

## 1. Thông tin chung
- **Tên đề tài:** Hệ thống Chatbot trả lời câu hỏi bệnh bằng Học máy (ML) và LLM
- **Môn học:** Đồ án 2 (Triển khai cá nhân)
- **Giảng viên hướng dẫn:** Đặng Mạnh Huy
- **Thời gian triển khai:** 03/12/2026 – 05/01/2027
- **Mục tiêu:** Đạt chuẩn đầy đủ yêu cầu học thuật & thực nghiệm (mục tiêu 7–8 điểm), sản phẩm chạy ổn định khi bảo vệ.
- **Môi trường phát triển:** Windows, RAM 20GB, GPU NVIDIA GeForce RTX 3050 6GB, Antigravity IDE + GitHub.

---

## 2. Ràng buộc bắt buộc từ Giảng viên
1. Sử dụng **ít nhất 3 bộ dữ liệu (datasets)**.
2. Huấn luyện và đánh giá **ít nhất 5 mô hình (models/algorithms)**.
3. Có **ứng dụng demo chạy được thực tế** (nạp mô hình đã huấn luyện sẵn, không train lại khi mở app).
4. **Chiến lược thực nghiệm (Phương án A):** Huấn luyện và đánh giá độc lập 5 mô hình trên từng bộ dữ liệu (`3 datasets × 5 models = 15 tổ hợp`) để so sánh tính tổng quát và độ ổn định.

---

## 3. Định nghĩa Bài toán & Kiến trúc Hệ thống
- **Bài toán ML lõi:** Phân loại đa lớp (*Multi-class Classification*) — từ văn bản mô tả triệu chứng hoặc vector triệu chứng suy ra Bệnh / Top-k bệnh kèm độ tin cậy.
- **Người dùng cuối:** Bệnh nhân / người dân phổ thông và sinh viên y khoa.
- **Luồng xử lý Chatbot (Hybrid ML + LLM):**
  1. Người dùng nhập câu hỏi tự nhiên (tiếng Việt hoặc tiếng Anh).
  2. **Gemini LLM** chuẩn hóa/dịch và trích xuất triệu chứng/ngữ cảnh sang tiếng Anh khớp với định dạng đầu vào của bộ dữ liệu đang chọn.
  3. **Mô hình ML đã train sẵn** (1 trong 5 mô hình trên 1 trong 3 bộ dữ liệu) dự đoán **Top-3 bệnh có xác suất cao nhất** kèm độ tin cậy.
  4. **Gemini LLM** tổng hợp kết quả từ ML thành câu trả lời mạch lạc bằng **tiếng Việt** (giải thích triệu chứng, gợi ý hướng xử lý ban đầu và luôn kèm khuyến cáo tham khảo ý kiến bác sĩ).
  5. **Cơ chế Fallback:** Nếu mất kết nối Internet hoặc hết quota Gemini API, hệ thống tự động chuyển sang mẫu câu trả lời chuẩn từ kết quả dự đoán ML để đảm bảo demo không bị gián đoạn.

---

## 4. Ba Bộ Dữ Liệu (Datasets)
1. **`Symptom2Disease` (Kaggle — Dạng Text):** ~1.200 mẫu câu mô tả triệu chứng bằng ngôn ngữ tự nhiên (tiếng Anh), **24 nhóm bệnh**.
2. **`gretelai/symptom_to_diagnosis` (HuggingFace — Dạng Text):** ~1.065 mẫu mô tả triệu chứng lâm sàng (tiếng Anh), **22 nhóm bệnh**.
3. **`Disease Prediction (Symptom-Based)` (Kaggle — Dạng Tabular):** ~4.920 mẫu, **132 cột triệu chứng nhị phân (0/1)** → **41 nhóm bệnh**.

### Quy chuẩn Tiền xử lý & Chia tập
- **2 bộ Text:** Chuẩn hóa văn bản, vector hóa bằng `TF-IDF` (chỉ `fit` trên tập Train, sau đó `transform` Validation/Test).
- **Bộ Tabular:** Bắt buộc **khử trùng lặp (`drop_duplicates`) trước khi chia tập** để chống rò rỉ dữ liệu (*data leakage*).
- **Tỷ lệ chia tập:** `70% Train / 15% Validation / 15% Test` bằng `Stratified Split` với `random_state` cố định.
- **Chỉ số đánh giá (Metrics):**
  - *Chính:* **Macro F1-score**
  - *Phụ:* **Accuracy**, **Weighted F1-score**, **Inference Time (ms/mẫu)**

---

## 5. Năm Mô Hình Học Máy & LLM
1. **Naive Bayes (`ComplementNB` / `MultinomialNB`)** — Nhóm Xác suất (Baseline).
2. **Logistic Regression** — Nhóm Tuyến tính.
3. **Support Vector Machine (`LinearSVC` + `CalibratedClassifierCV`)** — Nhóm Biên phân tách (xuất xác suất).
4. **Random Forest** — Nhóm Bagging / Cây quyết định.
5. **XGBoost** — Nhóm Gradient Boosting.
- *Mốc tham chiếu bổ sung:* `DummyClassifier` (chứng minh 5 mô hình đều học vượt trội so với đoán ngẫu nhiên).
- *Tinh chỉnh tham số:* Tuning nhẹ các siêu tham số chính trên tập **Validation**; chỉ đánh giá cuối cùng trên tập **Test** một lần.
- *Tầng giao tiếp:* **Gemini API** (cấu hình qua `GEMINI_API_KEY` trong `.env`).

---

## 6. Kiến trúc Ứng dụng Demo (Streamlit)
Ứng dụng chạy cục bộ qua `streamlit run`, gồm **3 Tab chính**:
1. **Tab 1 — Chatbot Tư Vấn Bệnh:** Khung chat + nút Câu hỏi mẫu 1-click; Sidebar chọn Dataset (1/3) & Mô hình ML (1/5); hiển thị Top-3 bệnh + % độ tin cậy + triệu chứng trích xuất + lời giải thích tiếng Việt từ Gemini; tự động lưu lịch sử chat ra `JSON`.
2. **Tab 2 — So sánh Thực nghiệm (15 tổ hợp):** Bảng tổng hợp `Macro F1`, `Accuracy`, `Weighted F1`, `Inference Time`; biểu đồ so sánh 5 mô hình theo từng dataset; hiển thị `Confusion Matrix` cho từng tổ hợp.
3. **Tab 3 — Kiểm thử nhanh & Xuất kết quả:** Nhập nhanh triệu chứng hoặc tải lên file `.csv` mẫu để dự đoán hàng loạt; cho phép xuất kết quả ra **`CSV`** và **`JSON`**.

---

## 7. Phạm vi Trong & Ngoài (Scope)
- **Trong phạm vi (In-scope):** Pipeline tải/làm sạch/chia 3 dataset; train & lưu 15 mô hình + metadata; đánh giá & xuất biểu đồ/bảng so sánh; app Streamlit 3 tab tích hợp Gemini API + fallback; kiểm thử tự động cơ bản; báo cáo Word & slide sau khi hoàn thiện sản phẩm.
- **Ngoài phạm vi (Out-of-scope):** Không thay thế chẩn đoán y khoa chuyên môn; không huấn luyện/fine-tune LLM nặng từ đầu; không train lại mô hình trong giao diện Streamlit; không triển khai hạ tầng cloud phức tạp hoặc cơ sở dữ liệu SQL nặng (dùng JSON/CSV).
