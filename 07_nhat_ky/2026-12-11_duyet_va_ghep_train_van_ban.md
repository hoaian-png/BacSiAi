# 2026-12-11 — Duyệt QA và ghép train văn bản

- Quét 369.081 câu trả lời từ hai nguồn. Tìm thấy 1.211 lượt nhắc trĩ, 485 lượt nhắc phản ứng thuốc và 154 lượt nhắc chốc lở. Chỉ giữ ba ca phản ứng có triệu chứng sau dùng thuốc và một ca chốc lở ở trẻ sau khi rà các ứng viên hiếm. Không có chẩn đoán trĩ hỗn hợp đủ rõ để ghép.
- Duyệt ứng viên theo tên bệnh trong câu hỏi, ngữ cảnh phủ định/liệt kê trong câu trả lời và trùng/gần trùng. Áp trần 50 mẫu mỗi nhãn và bỏ 4 dòng allergy có hen/khò khè ở mỗi nhánh. Ghép 213 dòng vào Symptom2Disease (773 lên 982), 197 dòng vào Symptom-to-Diagnosis (713 lên 906).
- Lưu CSV dòng đã ghép và kiểm toán theo lớp trong bo_sung_ung_vien, cập nhật hash train trong split_manifest.json. So sánh hash xác nhận val/test/clean_full và ViMedical giữ nguyên. Kiểm thử chống trùng giữa split đạt 3/3. Chưa huấn luyện lại mô hình.
