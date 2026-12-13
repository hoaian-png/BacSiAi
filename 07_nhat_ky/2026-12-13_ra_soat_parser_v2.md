# 2026-12-13 — Rà soát parser, từ điển và OOD

- Bổ sung ca hồi quy tiếng Việt cho giả phủ định, lịch sử đã khỏi, cụm dài có dấu và không dấu, khẩu ngữ và ba nhóm OOD. Sửa các ánh xạ có thể làm lẫn mắt cá chân với mặt và vảy vàng với da bong tróc.
- Hiệu chỉnh lại ngưỡng OOD dựa trên validation và tập calibration. Giữ giá trị 2 trong bundle chính thức. Tập OOD test chặn 8/14 sau bật bộ lọc, so với 1/14 khi tắt. Test nội bộ không thêm từ chối và giữ 161/174 câu đúng.
- Rà sáu cặp bệnh trên split nội bộ cố định. Không thấy nhầm trực tiếp giữa các cặp và giữ các bundle chính thức. Toàn bộ SHA-256 của train văn bản và các tập đánh giá đã đối chiếu với audit trước đó.
- Chạy lại đúng 50 câu qua API trước và sau. Cả hai lượt đạt 42/50 và giữ đúng cùng 42 mã câu, Top-3 44/45 và chặn 5/5. Mốc 29/50 chỉ có số liệu tổng hợp do người dùng cung cấp.
- Pytest toàn thư mục: 203/203 đạt. Các ca kiểm tra đặc trưng zero-train sử dụng phạm vi feature thực tế, và ca giả lập lỗi xuất artifact xác nhận đã ghi một bundle vào staging trước khi dừng.
