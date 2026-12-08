# AGENTS.md — Quy Tắc Phối Hợp Dành Cho AI Agent

Tài liệu này hướng dẫn AI Agent làm việc trong dự án `c:\BaoCao\DoAnBSAi` trên Antigravity IDE.

## 1. Bối cảnh & Mục tiêu
- **Đề tài:** Chatbot trả lời câu hỏi bệnh bằng Học máy (ML) (Đồ án 2 — Giảng viên Đặng Mạnh Huy).
- **Kiến trúc bắt buộc:** 3 bộ dữ liệu × 5 mô hình ML (train độc lập = 15 tổ hợp, Phương án A) + Ứng dụng demo Streamlit (3 Tab, chạy 100% offline, không dùng LLM API ngoài).

## 2. Nguyên tắc kỹ thuật bất di bất dịch
1. **Không train lại khi mở App:** Ứng dụng Streamlit trong `01_ma_nguon/Code/` chỉ được phép **nạp các file model/vectorizer đã train sẵn** từ `03_mo_hinh/`. Tuyệt đối không chạy huấn luyện trong luồng khởi động app.
2. **Chống rò rỉ dữ liệu (Data Leakage):**
   - `TF-IDF` / `Scaler` / `Encoder` chỉ được `fit` trên tập `Train`, sau đó `transform` trên `Validation` và `Test`.
   - Bộ dữ liệu bảng (`Disease Symptom Extensive`) bắt buộc phải khử trùng lặp (`drop_duplicates`) **trước khi** chia tập `70/15/15`.
3. **Vận hành 100% Offline (Không dùng Gemini/LLM API):**
   - Không tích hợp hoặc gọi API LLM bên ngoài; mọi xử lý trích xuất/ánh xạ triệu chứng và sinh câu trả lời Chatbot phải chạy hoàn toàn cục bộ trên máy.
4. **Quy chuẩn đặt tên trong `01_ma_nguon/Code/`:**
   - Thư mục cấp 1 giữ đúng tên đánh số (`01_ma_nguon` đến `09_ket_qua`) và giữ tên `Code`, `.idea`, `.venv` trong `01_ma_nguon/Code/`.
   - Các package/module Python bên trong `01_ma_nguon/Code/` phải đặt tên chữ thường không dấu, không bắt đầu bằng số để `import` hoạt động chuẩn.
5. **Trung thực số liệu:**
   - Mọi số liệu báo cáo trên Tab 2 Streamlit và trong `05_bao_cao/` phải đọc trực tiếp từ kết quả chạy thật trong `09_ket_qua/`. Không tự suy diễn hoặc bịa số liệu.

## 3. Quy trình & Kỷ luật làm việc
- Tuân thủ đúng vị trí lưu file trong `QUY_UOC_LUU_TRU.md`.
- Thực hiện tuần tự theo `ROADMAP.md`: **Hoàn thiện code, train đủ 15 tổ hợp, chạy app & kiểm thử (`01_ma_nguon/Code/kiem_thu/`) xong mới hỗ trợ viết báo cáo Word (`05_bao_cao/`)**.
- Cập nhật ngắn gọn tiến độ vào `07_nhat_ky/` sau mỗi giai đoạn hoàn thành.
