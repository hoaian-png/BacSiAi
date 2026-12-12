# 2026-12-11 — Lọc QA có chẩn đoán cho các nhãn còn thiếu

- Dùng độ phủ trước đó để xác định 20 nhãn chưa có ứng viên trong Symptom2Disease và 18 trong Symptom to Diagnosis.
- Quét train của lavita/ChatDoctor-HealthCareMagic-100k (112.165 dòng), ruslanmv/ai-medical-chatbot (256.916) và tmnam20/ViMedAQA/all (39.881). Giữ mô tả triệu chứng từ câu hỏi, nhãn suy từ câu trả lời có cụm chẩn đoán rõ. ViMedAQA không có câu vượt bộ lọc này.
- Đối chiếu dữ liệu gốc và các split của hai nhánh, 680 câu ViMedical (678 chuỗi phân biệt sau chuẩn hóa) và danh sách ứng viên trước. Dùng khớp chính xác, cosine n-gram ký tự ngưỡng 0,80 và tỷ lệ chứa trigram từ ngưỡng 0,75. Hai thước đo này kiểm tra gần trùng theo bề mặt văn bản, chưa xác minh các bản dịch hoặc diễn đạt lại xa.
- Xuất 407 ứng viên cho nhánh 24 nhãn và 384 ứng viên cho nhánh 22 nhãn. Hai danh sách dùng chung phần lớn ca. Trĩ hỗn hợp vẫn 0. Chỉ 5 lớp mỗi nhánh dự kiến đạt tối thiểu 80 mẫu nếu ghép cả hai lượt ứng viên. Giữ riêng CSV chờ duyệt nhãn và dữ liệu định danh. Chưa nhập train hay huấn luyện.
