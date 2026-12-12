# 2026-12-12 — Bổ sung dữ liệu Hugging Face và kiểm thử Web Local

- Tải hai bản gốc có revision cố định từ Jainam-11 và Prognosis vào 02_du_lieu/01_goc/nhom_text/huggingface. Giữ bản backup train và split manifest trước thay đổi.
- Loại các dòng Jainam có nhiều nhãn tin cậy cao. Từ Prognosis giữ 39 dòng nhãn đơn, đã chuẩn hóa, khử trùng lặp và đối chiếu gần trùng. Train Symptom2Disease tăng từ 982 lên 1.021 dòng, giữ đủ 24 lớp. Validation, test và ViMedical giữ nguyên theo SHA-256.
- Train xong 5 mô hình Symptom2Disease trong run_20261212_162311. Linear SVC có Macro-F1 test nội bộ 97,31%, so với 96,82% của run_20261211_185320.
- Chạy đúng 50 câu qua POST /api/chat trên FastAPI cục bộ, session riêng cho từng câu. Mốc 31/50 được tái lập. Bundle mới đạt 32/50 và Top-3 trong phạm vi đạt 38/45. Các dòng kết quả nằm trong 09_ket_qua/nghiem_thu_bo_sung_hf_20261212.
- Pytest chạy đủ 184 ca với fixture bảng 8 lớp riêng cho ca kiểm tra lỗi xuất artifact, đạt 177 ca. Cả 7 ca thất bại tái hiện với train cũ. Lượt dùng fixture 450 lớp được dừng trong test huấn luyện giả lập.
