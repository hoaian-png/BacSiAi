# QUY_UOC_LUU_TRU.md — Quy Ước Tổ Chức & Lưu Trữ File

Tài liệu này quy định chính xác nơi lưu trữ từng loại tệp trong dự án `c:\BaoCao\DoAnBSAi` nhằm giữ cấu trúc sạch sẽ, dễ bảo trì và tránh nhầm lẫn khi bảo vệ.

| Thư mục | Mục đích & Loại tệp được phép lưu | Quy tắc lưu ý |
| :--- | :--- | :--- |
| **`01_ma_nguon/`** | Toàn bộ mã nguồn Python chính thức (tiền xử lý, train/eval 15 tổ hợp, tích hợp Gemini LLM, app Streamlit). | Các package/module Python bên trong phải đặt tên **chữ thường không dấu, không bắt đầu bằng số** (ví dụ: `core/`, `ml/`, `llm/`, `app/`) để `import` không lỗi. |
| **`02_du_lieu/01_du_lieu_goc/`** | 3 bộ dữ liệu nguyên bản tải từ Kaggle / HuggingFace. | **Chỉ đọc (Read-only)**, tuyệt đối không sửa trực tiếp file gốc. |
| **`02_du_lieu/02_da_xu_ly/`** | Dữ liệu sau khi làm sạch, khử trùng lặp và chia tập `train / val / test` (70/15/15). | Đặt tên rõ theo từng dataset để tránh trộn lẫn giữa 3 bộ. |
| **`02_du_lieu/03_du_lieu_app/`** | File CSV mẫu để test trên Tab 3 và file lịch sử chat `JSON` do app Streamlit lưu. | Không lưu dữ liệu nhạy cảm cá nhân thật. |
| **`03_mo_hinh/`** | 15 mô hình đã train (`.joblib`/`.pkl`), `TF-IDF vectorizer`, `LabelEncoder`, `metadata.json`. | App Streamlit **chỉ đọc** từ thư mục này, không ghi đè hoặc train lại khi chạy app. |
| **`04_thu_nghiem/`** | Jupyter Notebook (`.ipynb`) phục vụ EDA, thử nghiệm ý tưởng ban đầu. | Không dùng notebook để chạy app demo chính thức. |
| **`05_ket_qua/`** | Bảng điểm tổng hợp 15 tổ hợp (`CSV/JSON`), biểu đồ so sánh (`.png`), Confusion Matrix, biên bản kết quả kiểm thử. | Nguồn sự thật duy nhất cho Tab 2 Streamlit và số liệu trong báo cáo Word. |
| **`06_kiem_thu/`** | Mã nguồn kiểm thử tự động (`pytest` — unit test, data leakage test, model loading test). | Tên file bắt đầu bằng `test_*.py`. |
| **`07_bao_cao/`** | Bản nháp & bản chính báo cáo Word (`.docx`), slide thuyết trình (`.pptx`), ảnh chụp màn hình demo. | Chỉ bắt đầu soạn báo cáo sau khi sản phẩm + kiểm thử đã hoàn tất. |
| **`08_tai_lieu/`** | Đề cương môn học, yêu cầu của giảng viên Đặng Mạnh Huy, bài báo/tài liệu tham khảo. | Lưu gọn, rõ nguồn gốc. |
| **`09_nhat_ky/`** | Nhật ký tiến độ từng buổi/giai đoạn (ghi lại vấn đề, cách sửa, kết quả). | Cập nhật ngắn gọn sau mỗi mốc công việc quan trọng. |
| **`10_log/`** | Log chạy thực tế khi train 15 mô hình, log lỗi Streamlit / Gemini API (`.log`). | Đã đưa vào `.gitignore`, không đẩy lên GitHub. |
| **Thư mục gốc** | `PROJECT.md`, `ROADMAP.md`, `QUY_UOC_LUU_TRU.md`, `AGENTS.md`, `README.md`, `.gitignore`, `.env.example`, `requirements.txt` (và `.env` cá nhân). | Không tạo thêm thư mục/file rác ngoài quy ước ở thư mục gốc. File `.env` chứa key thật **không** commit lên Git. |
