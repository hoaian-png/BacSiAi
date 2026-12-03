# AGENTS.md — Quy Tắc Phối Hợp Dành Cho AI Agent

Tài liệu này hướng dẫn AI Agent làm việc trong dự án `c:\BaoCao\DoAnBSAi` trên Antigravity IDE.

## 1. Bối cảnh & Mục tiêu
- **Đề tài:** Chatbot trả lời câu hỏi bệnh bằng Học máy (ML) và LLM (Đồ án 2 — Giảng viên Đặng Mạnh Huy).
- **Kiến trúc bắt buộc:** 3 bộ dữ liệu × 5 mô hình ML (train độc lập = 15 tổ hợp, Phương án A) + Gemini LLM + Ứng dụng demo Streamlit (3 Tab).

## 2. Nguyên tắc kỹ thuật bất di bất dịch
1. **Không train lại khi mở App:** Ứng dụng Streamlit trong `01_ma_nguon/` chỉ được phép **nạp các file model/vectorizer đã train sẵn** từ `03_mo_hinh/`. Tuyệt đối không chạy huấn luyện trong luồng khởi động app.
2. **Chống rò rỉ dữ liệu (Data Leakage):**
   - `TF-IDF` / `Scaler` / `Encoder` chỉ được `fit` trên tập `Train`, sau đó `transform` trên `Validation` và `Test`.
   - Bộ dữ liệu bảng (`Disease Prediction`) bắt buộc phải khử trùng lặp (`drop_duplicates`) **trước khi** chia tập `70/15/15`.
3. **An toàn API & Fallback:**
   - Không hardcode `GEMINI_API_KEY` trong code; luôn đọc từ biến môi trường (`.env`).
   - Mọi lệnh gọi Gemini API phải có `try/except` và cơ chế **fallback** trả lời theo mẫu chuẩn từ kết quả ML nếu mất mạng hoặc lỗi API.
4. **Quy chuẩn đặt tên trong `01_ma_nguon/`:**
   - Thư mục cấp 1 giữ đúng tên đánh số (`01_ma_nguon` đến `10_log`).
   - Các package/module Python bên trong `01_ma_nguon/` phải đặt tên chữ thường không dấu, không bắt đầu bằng số để `import` hoạt động chuẩn.
5. **Trung thực số liệu:**
   - Mọi số liệu báo cáo trên Tab 2 Streamlit và trong `07_bao_cao/` phải đọc trực tiếp từ kết quả chạy thật trong `05_ket_qua/`. Không tự suy diễn hoặc bịa số liệu.

## 3. Quy trình & Kỷ luật làm việc
- Tuân thủ đúng vị trí lưu file trong `QUY_UOC_LUU_TRU.md`.
- Thực hiện tuần tự theo `ROADMAP.md`: **Hoàn thiện code, train đủ 15 tổ hợp, chạy app & kiểm thử (`06_kiem_thu/`) xong mới hỗ trợ viết báo cáo Word (`07_bao_cao/`)**.
- Cập nhật ngắn gọn tiến độ vào `09_nhat_ky/` sau mỗi giai đoạn hoàn thành.
