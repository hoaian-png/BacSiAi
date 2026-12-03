# Hệ Thống Chatbot Trả Lời Câu Hỏi Bệnh Bằng Học Máy & LLM

Đồ án 2 — Giảng viên hướng dẫn: **Đặng Mạnh Huy**.

## 1. Tổng quan
Hệ thống kết hợp **5 mô hình Học máy (ML)** huấn luyện độc lập trên **3 bộ dữ liệu bệnh lý** (15 tổ hợp) với **Gemini LLM** để xây dựng ứng dụng **Chatbot Tư Vấn Bệnh** trên nền tảng **Streamlit**:
- **3 Bộ dữ liệu:** `Symptom2Disease` (Text), `gretelai/symptom_to_diagnosis` (Text), `Disease Prediction` (Tabular 132 triệu chứng).
- **5 Mô hình ML:** `Naive Bayes`, `Logistic Regression`, `LinearSVC (Calibrated)`, `Random Forest`, `XGBoost` (+ `DummyClassifier` mốc tham chiếu).
- **Ứng dụng Demo (Streamlit):** 3 Tab (*Chatbot Tư Vấn Bệnh*, *So sánh Thực nghiệm 15 tổ hợp*, *Kiểm thử nhanh & Xuất CSV/JSON*).

## 2. Cấu trúc Thư mục
Xem chi tiết quy ước tại [QUY_UOC_LUU_TRU.md](./QUY_UOC_LUU_TRU.md).
- `01_ma_nguon/` — Mã nguồn tiền xử lý, huấn luyện, tích hợp LLM và app Streamlit
- `02_du_lieu/` — Dữ liệu gốc (`01_du_lieu_goc`), dữ liệu sạch (`02_da_xu_ly`), dữ liệu app & lịch sử chat (`03_du_lieu_app`)
- `03_mo_hinh/` — 15 mô hình đã huấn luyện và metadata
- `04_thu_nghiem/` — Jupyter Notebook (EDA, thử nghiệm)
- `05_ket_qua/` — Bảng so sánh 15 tổ hợp, biểu đồ, Confusion Matrix
- `06_kiem_thu/` — Kiểm thử tự động (`pytest`)
- `07_bao_cao/` — Báo cáo Word, slide, ảnh chụp demo
- `08_tai_lieu/` — Đề cương, yêu cầu môn học, tài liệu tham khảo
- `09_nhat_ky/` — Nhật ký tiến độ thực hiện
- `10_log/` — Log chạy chương trình và log huấn luyện

## 3. Cài đặt nhanh
```powershell
# 1. Tạo và kích hoạt môi trường ảo (Windows)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Cài đặt thư viện
pip install -r requirements.txt

# 3. Cấu hình API Key
Copy-Item .env.example .env
# Mở file .env và điền GEMINI_API_KEY của bạn
```

## 4. Vận hành (Sẽ cập nhật lệnh chi tiết khi hoàn thiện mã nguồn ở Giai đoạn 1–3)
- Xem lộ trình triển khai chi tiết tại [ROADMAP.md](./ROADMAP.md).
- Xem đặc tả kỹ thuật tại [PROJECT.md](./PROJECT.md).
