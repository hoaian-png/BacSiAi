# Nghiệm thu parser, từ điển và OOD tiếng Việt

50 câu gốc được gửi lần lượt qua POST /api/chat trên Web Local, cùng Symptom2Disease + Linear SVC, tắt ensemble và dùng session riêng từng câu. Mốc 29/50 là số liệu người dùng cung cấp. Chưa tìm thấy bản ghi đủ 50 dự đoán của mốc này trong kho. Bản chính thức trước sửa được chạy lại cùng môi trường và là mốc đối chiếu theo mã câu.

| Nhóm | Mốc cung cấp | Tái chạy trước sửa | Tái chạy sau sửa |
|---|---:|---:|---:|
| Tổng | 29/50 đúng (58.0%), 21 sai | 42/50 đúng (84.0%), 8 sai | 42/50 đúng (84.0%), 8 sai |
| Dễ | 13/15 đúng (86.7%), 2 sai | 14/15 đúng (93.3%), 1 sai | 14/15 đúng (93.3%), 1 sai |
| Trung bình | 10/20 đúng (50.0%), 10 sai | 14/20 đúng (70.0%), 6 sai | 14/20 đúng (70.0%), 6 sai |
| Khó | 6/15 đúng (40.0%), 9 sai | 14/15 đúng (93.3%), 1 sai | 14/15 đúng (93.3%), 1 sai |
| Top-1 trong phạm vi | 27/45 đúng (60.0%), 18 sai | 37/45 đúng (82.2%), 8 sai | 37/45 đúng (82.2%), 8 sai |
| Top-3 trong phạm vi | 39/45 đúng (86.7%), 6 sai | 44/45 đúng (97.8%), 1 sai | 44/45 đúng (97.8%), 1 sai |
| Chặn ngoài phạm vi | 2/5 đúng (40.0%), 3 sai | 5/5 đúng (100.0%), 0 sai | 5/5 đúng (100.0%), 0 sai |

## Đối chiếu theo câu

- Sai → Đúng so với bản chính thức tái chạy: không có.
- Đúng → Sai so với bản chính thức tái chạy: không có.
- Các câu bị tụt ở lượt trung gian rồi phục hồi: [1, 21, 32].

| ID | Nhãn kỳ vọng | Dự đoán |
|---|---|---|
| 04 | Common Cold | allergy |
| 17 | Fungal infection | Psoriasis |
| 23 | drug reaction | peptic ulcer disease |
| 24 | peptic ulcer disease | Migraine |
| 25 | Dengue | Malaria |
| 27 | Typhoid | peptic ulcer disease |
| 30 | Common Cold | allergy |
| 43 | Fungal infection | Psoriasis |

## Kiểm định độc lập

- Ngưỡng bộ lọc chuyên khoa là 2, được chọn trên 164 mẫu validation và 29 mẫu OOD calibration. Tầng xác suất và margin của mô hình vẫn chạy sau bộ lọc chuyên khoa.
- Trên OOD test, số câu bị chặn tăng từ 1/14 lên 8/14. Trên test nội bộ giữ 161/174 dự đoán đúng qua pipeline chatbot và có 0 từ chối mới.
- Cả sáu cặp mục tiêu có 0 lượt nhầm trực tiếp trên validation và test tiếng Anh. Bộ dữ liệu nội bộ có khoảng 5–8 ca mỗi nhãn được rà. Không có bằng chứng đủ để huấn luyện lại chỉ nhằm điều chỉnh các cặp này từ bộ 50 câu. SHA-256 của hai train văn bản, các split đánh giá và bundle Linear SVC đều giữ nguyên.
- Pytest toàn thư mục: 203/203 đạt, 0 thất bại, 0 lỗi, 0 bỏ qua. Ca giả lập lỗi xuất artifact phát lỗi sau khi ghi bundle đầu tiên vào staging, rồi kiểm tra kết quả chính thức còn nguyên.
