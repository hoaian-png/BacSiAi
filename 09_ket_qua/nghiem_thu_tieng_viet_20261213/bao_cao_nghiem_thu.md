# Nghiệm thu Web Local tiếng Việt

Cùng 50 câu trong bo_50_cau_hoi_kiem_thu_he_thong.md, POST /api/chat, mỗi câu một session riêng. Lượt mới nạp trực tiếp Linear SVC trong thư mục mô hình chính thức. Hai mốc trước lấy từ kết quả HTTP đã lưu.

| Nhóm | Mặc định cũ đúng / sai | Run thử đúng / sai | Chính thức mới đúng / sai |
|---|---:|---:|---:|
| Tổng | 28/50 đúng (56.0%) · 22 sai | 35/50 đúng (70.0%) · 15 sai | 42/50 đúng (84.0%) · 8 sai |
| Dễ | 12/15 đúng (80.0%) · 3 sai | 14/15 đúng (93.3%) · 1 sai | 14/15 đúng (93.3%) · 1 sai |
| Trung bình | 8/20 đúng (40.0%) · 12 sai | 10/20 đúng (50.0%) · 10 sai | 14/20 đúng (70.0%) · 6 sai |
| Khó | 8/15 đúng (53.3%) · 7 sai | 11/15 đúng (73.3%) · 4 sai | 14/15 đúng (93.3%) · 1 sai |
| Top-1 trong phạm vi | 25/45 đúng (55.6%) · 20 sai | 30/45 đúng (66.7%) · 15 sai | 37/45 đúng (82.2%) · 8 sai |
| Top-3 trong phạm vi | 37/45 đúng (82.2%) · 8 sai | 39/45 đúng (86.7%) · 6 sai | 44/45 đúng (97.8%) · 1 sai |
| Chặn OOD | 3/5 đúng (60.0%) · 2 sai | 5/5 đúng (100.0%) · 0 sai | 5/5 đúng (100.0%) · 0 sai |

## Câu còn sai

| ID | Kỳ vọng | Top-1 hoặc lý do từ chối |
|---|---|---|
| 04 | Common Cold | allergy |
| 17 | Fungal infection | Psoriasis |
| 23 | drug reaction | peptic ulcer disease |
| 24 | peptic ulcer disease | Migraine |
| 25 | Dengue | Malaria |
| 27 | Typhoid | peptic ulcer disease |
| 30 | Common Cold | allergy |
| 43 | Fungal infection | Psoriasis |

## Dữ liệu bổ sung

| Nhãn | Symptom2Disease | Symptom-to-Diagnosis |
|---|---:|---:|
| acne | 0 | 0 |
| allergy | 0 | 7 |
| arthritis | 0 | 5 |
| bronchial asthma | 1 | 7 |
| cervical spondylosis | 0 | 3 |
| chicken pox | 0 | 6 |
| common cold | 0 | 5 |
| dengue | 2 | 5 |
| diabetes | 0 | 10 |
| dimorphic hemorrhoids | 0 | 0 |
| drug reaction | 0 | 0 |
| fungal infection | 0 | 4 |
| gastroesophageal reflux disease | 0 | 9 |
| hypertension | 0 | 5 |
| impetigo | 0 | 3 |
| jaundice | 0 | 8 |
| malaria | 0 | 3 |
| migraine | 1 | 12 |
| peptic ulcer disease | 0 | 12 |
| pneumonia | 0 | 5 |
| psoriasis | 1 | 3 |
| typhoid | 0 | 5 |
| urinary tract infection | 0 | 21 |
| varicose veins | 1 | 2 |

Bảng nguồn theo từng nhãn nằm trong loc_du_lieu.json. Khử trùng lặp chính xác và so sánh cosine TF-IDF ký tự 3–5, fit trên train trước bổ sung. Các mẫu mới có độ tương đồng dưới 0,80 với văn bản tham chiếu. Phép kiểm tra không xác minh được mọi trường hợp diễn đạt lại hoặc bản dịch.

## Hiệu chỉnh OOD

Ngưỡng 2 được chọn trên validation và OOD calibration. OOD test chặn 1/14 trước lọc và 8/14 sau lọc. Test nội bộ giữ 161/174 dự đoán đúng, có 0 từ chối mới.

## Pytest

- pytest_chinh_thuc.xml: 36/36 đạt, 0 thất bại, 0 lỗi, 0 bỏ qua.
- pytest_fixture.xml: 183/190 đạt, 7 thất bại, 0 lỗi, 0 bỏ qua.

pytest_chinh_thuc.xml chạy bốn tệp được yêu cầu trên bundle mới. pytest_fixture.xml kiểm tra toàn thư mục trước khi xuất bundle, với tập bảng 8 lớp cho ca giả lập lỗi xuất artifact.
