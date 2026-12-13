# 2026-12-13 — Bộ xử lý tiếng Việt, bổ sung train và nghiệm thu

- Sửa phạm vi phủ định theo vế, giữ cụm biểu thị triệu chứng tiếp diễn và phân biệt ngữ cảnh tiếng Việt của từ “no”. Ánh xạ cụm có dấu/không dấu dùng khớp cụm dài và bảo toàn dấu đã có để tránh nhập nhằng như “bí tiểu” và “bị tiêu chảy”.
- Thêm 6 mẫu cho Symptom2Disease và 140 mẫu cho Symptom-to-Diagnosis từ QuyenAnhDE, ChatDoctor, notlath và Prognosis. Giữ bản sao train cũ, không đổi nhãn, đối chiếu TF-IDF ký tự 3–5 với các tập giữ riêng trước khi ghép.
- Chạy lượt đầy đủ run_20261213_130729. Hiệu chỉnh ngưỡng OOD trên validation và OOD calibration, nạp vào bundle Linear SVC của lượt chạy trước bước nghiệm thu.
- Đã publish chính thức 15 bundle cùng manifest. API đạt 42/50 (84%), Top-3 trong phạm vi 44/45, chặn OOD 5/5. Bốn tệp pytest yêu cầu đạt 36/36. Lượt toàn thư mục đạt 183/190, bảy lỗi trùng baseline.
