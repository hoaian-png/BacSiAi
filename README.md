# Hệ Thống Chatbot Trả Lời Câu Hỏi Bệnh Bằng Học Máy (ML)

Đồ án 2 — Giảng viên hướng dẫn: **Đặng Mạnh Huy**.

## 1. Tổng quan
Hệ thống sử dụng **5 mô hình Học máy (ML)** huấn luyện độc lập trên **3 bộ dữ liệu bệnh lý** (15 tổ hợp) để xây dựng ứng dụng **Chatbot Tư Vấn Bệnh** chạy **100% offline** trên nền tảng **Streamlit**:
- **3 Bộ dữ liệu:** `Symptom2Disease` (Text), `gretelai/symptom_to_diagnosis` (Text), `Disease Symptom Extensive` (Tabular 377 triệu chứng, Top 50 bệnh, `52.750` mẫu sạch — tổng `54.880` mẫu sạch).
- **5 Mô hình ML:** `Naive Bayes`, `Logistic Regression`, `LinearSVC (Calibrated)`, `Random Forest`, `XGBoost` (+ `DummyClassifier` mốc tham chiếu).
- **Ứng dụng Demo (Streamlit):** 3 Tab (*Chatbot Tư Vấn Bệnh*, *So sánh Thực nghiệm 15 tổ hợp*, *Kiểm thử nhanh & Xuất CSV/JSON*).

## 2. Cấu trúc Thư mục
Xem chi tiết quy ước tại [QUY_UOC_LUU_TRU.md](./QUY_UOC_LUU_TRU.md).
- `01_ma_nguon/` — Mã nguồn tiền xử lý, huấn luyện, bộ ánh xạ/trả lời Chatbot và app Streamlit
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
```

## 4. Vận hành
Các mô hình `.joblib` được lưu bằng **Git LFS**. Khi tải dự án cần cài Git LFS và chạy `git lfs pull` để tải đủ 15 mô hình.

```powershell
streamlit run 01_ma_nguon/ung_dung/app_streamlit.py --server.port 8501
pytest 06_kiem_thu/ -q
```

Lịch sử chat, môi trường ảo, cache, secrets, log và file tạm được loại khỏi Git.

- Xem lộ trình triển khai chi tiết tại [ROADMAP.md](./ROADMAP.md).
- Xem đặc tả kỹ thuật tại [PROJECT.md](./PROJECT.md).
