# 2026-12-12 — Bổ sung dữ liệu và hiệu chỉnh OOD

- Lưu ChatDoctor và Dux bản gốc trong 02_du_lieu/01_goc/nhom_text/huggingface, tái sử dụng bản gốc Prognosis. Ghép 156 mẫu đã lọc, giữ 24 nhãn. Train tăng từ 1.021 lên 1.177 mẫu. Tập OOD 29 calibration và 14 test lưu riêng. SHA-256 validation, test nội bộ và ViMedical giữ nguyên.
- Huấn luyện 5 mô hình trong run_20261212_165559. Bundle Linear SVC lưu ngưỡng điểm OOD là 2. Hiệu chỉnh dựa trên validation và OOD calibration, giữ nguyên 161/174 dự đoán đúng trên test nội bộ. OOD test chặn 8/14 so với 1/14 trước bật bộ lọc.
- Web Local chạy 50 câu với session riêng, dùng bundle mới và đạt 35/50. Chặn 5/5 ca ngoài phạm vi, gồm #46 đến #48. Các bundle mặc định của ứng dụng vẫn thuộc lượt chính thức trước đó.
- Chạy đủ 188 ca pytest, 181 đạt và 7 thất bại trùng baseline. Riêng ca kiểm tra xuất artifact dùng fixture bảng 8 lớp. So sánh HTTP cùng bundle cho thấy bật OOD tăng 33/50 lên 35/50 và giữ nguyên Top-1/Top-3 trong phạm vi.
