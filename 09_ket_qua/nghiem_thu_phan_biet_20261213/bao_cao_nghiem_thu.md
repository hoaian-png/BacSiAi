# Nghiệm thu phân biệt triệu chứng tiếng Việt

Hai lượt chạy dùng chung 50 câu qua POST /api/chat, Symptom2Disease + Linear SVC, tắt ensemble và dùng một session riêng cho từng câu.

| Nhóm | Trước | Sau |
|---|---:|---:|
| Tổng đúng | 42/50 | 45/50 |
| Dễ | 14/15 | 14/15 |
| Trung bình | 14/20 | 17/20 |
| Khó | 14/15 | 14/15 |
| Top-1 trong phạm vi | 37/45 | 40/45 |
| Top-3 trong phạm vi | 44/45 | 44/45 |
| Chặn ngoài phạm vi | 5/5 | 5/5 |

Sai → đúng: #24, #25, #30. Đúng → sai: không có.

| Câu còn sai | Nhãn kỳ vọng | Top-1 |
|---|---|---|
| #04 | Common Cold | allergy |
| #17 | Fungal infection | Psoriasis |
| #23 | drug reaction | peptic ulcer disease |
| #27 | Typhoid | peptic ulcer disease |
| #43 | Fungal infection | Psoriasis |

Giữ nguyên bundle Linear SVC, ngưỡng OOD 2 và dấu vân tay các split. Bộ 50 câu dùng để nghiệm thu sau khi chốt từ điển.
Test nội bộ giữ riêng có 161/174 dự đoán đúng và 8 từ chối. Bộ OOD giữ riêng chặn 8/14.
Pytest toàn thư mục: 208/208 đạt, gồm 5 ca hồi quy mới.
