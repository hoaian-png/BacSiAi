# QUY_UOC_LUU_TRU.md — Quy Ước Tổ Chức & Lưu Trữ File

Tài liệu này quy định chính xác nơi lưu trữ từng loại tệp trong dự án `c:\BaoCao\DoAnBSAi` nhằm giữ cấu trúc sạch sẽ, dễ bảo trì và tránh nhầm lẫn khi bảo vệ.

| Thư mục | Mục đích & Loại tệp được phép lưu | Quy tắc lưu ý |
| :--- | :--- | :--- |
| **`01_ma_nguon/Code/`** | Dự án Python/PyCharm chính thức: tiền xử lý (`tien_xu_ly/`), train/eval (`huan_luyen/`, `danh_gia/`), app Streamlit (`ung_dung/`), kiểm thử (`kiem_thu/`), cùng `.venv/` và `.idea/` (nếu dùng PyCharm). | Các package/module Python bên trong phải đặt tên **chữ thường không dấu, không bắt đầu bằng số** để `import` không lỗi. |
| **`02_du_lieu/01_goc/`** | Dataset gốc nguyên bản tải từ Kaggle / HuggingFace. | **Chỉ đọc (Read-only)**, giữ nguyên để đối chiếu, tuyệt đối không sửa trực tiếp file gốc. |
| **`02_du_lieu/02_da_xu_ly/`** | Dữ liệu sau khi làm sạch, khử trùng lặp và chia tập `train / val / test` (70/15/15). | Đặt tên rõ theo từng dataset để tránh trộn lẫn giữa 3 bộ. |
| **`02_du_lieu/03_du_lieu_app/`** | File JSON/CSV mẫu để test và file lịch sử chat `JSON` do app Streamlit lưu. | Không lưu dữ liệu nhạy cảm cá nhân thật. |
| **`03_mo_hinh/`** | 15 mô hình đã train (`.joblib`/`.pkl`), `TF-IDF vectorizer`, `LabelEncoder`, `metadata.json`. | App Streamlit **chỉ đọc** từ thư mục này, không ghi đè hoặc train lại khi chạy app. |
| **`04_thu_nghiem/`** | Notebook (`.ipynb`), script thử nghiệm và ghi chú tham số. | Không dùng notebook để chạy app demo chính thức. |
| **`05_bao_cao/01_ban_nhap/`** | Các bản thảo báo cáo Word/slide. | Chỉ bắt đầu soạn báo cáo sau khi sản phẩm + kiểm thử đã hoàn tất. |
| **`05_bao_cao/02_hoan_chinh/`** | Báo cáo Word/PDF hoàn chỉnh và slide bảo vệ chính thức. | Số liệu phải khớp 100% với `09_ket_qua/`. |
| **`05_bao_cao/03_hinh_anh/`** | Biểu đồ và ảnh chụp giao diện phục vụ báo cáo. | Dùng ảnh rõ nét, đúng kết quả chạy thực tế. |
| **`06_tai_lieu/`** | Yêu cầu giảng viên Đặng Mạnh Huy, đề cương môn học, tài liệu tham khảo. | Lưu gọn, rõ nguồn gốc. |
| **`07_nhat_ky/`** | Nhật ký công việc, tiến độ, vấn đề và cách xử lý. | Cập nhật ngắn gọn sau mỗi mốc công việc quan trọng. |
| **`08_nhat_ky_chuong_trinh/`** | File log khi chạy, huấn luyện và báo lỗi (`.log`). | Đã đưa vào `.gitignore`, không đẩy lên GitHub. |
| **`09_ket_qua/`** | Bảng đánh giá, kết quả so sánh (`CSV/JSON`), Confusion Matrix và danh sách gợi ý xuất ra. | Nguồn sự thật duy nhất cho Tab 2 Streamlit và số liệu trong báo cáo Word. |
| **Thư mục gốc** | `PROJECT.md`, `ROADMAP.md`, `QUY_UOC_LUU_TRU.md`, `AGENTS.md`, `README.md`, `.gitignore`, `requirements.txt`. | Không tạo thêm thư mục/file rác ngoài quy ước ở thư mục gốc. |
