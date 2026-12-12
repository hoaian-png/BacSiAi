# Đối chiếu hai nhánh văn bản trước và sau bổ sung train

Mốc cũ dùng run `run_20261211_123742`. Các lượt mới gồm `run_20261211_185320` và `run_20261211_185435`.
Cả hai lượt mới dùng cùng mã huấn luyện, phiên bản thư viện và seed với lượt cũ. Mô hình và tham số được chọn lại trên validation bằng quy trình hiện hành.
Đã đối chiếu SHA-256 cho toàn bộ các tệp validation, test và ViMedical. Chênh lệch phản ánh lần cập nhật tập train, gồm thêm mẫu và bỏ các dòng allergy nhiễu.

## Macro-F1

| Nhánh | Mô hình | Validation | Test nội bộ | ViMedical |
|---|---|---:|---:|---:|
| symptom2disease | Naive Bayes | 93.80% → 93.57% (-0.23 đpt) | 95.10% → 96.07% (+0.97 đpt) | 28.28% → 26.39% (-1.89 đpt) |
| symptom2disease | Logistic Regression | 96.51% → 98.33% (+1.82 đpt) | 96.74% → 95.73% (-1.01 đpt) | 31.07% → 32.83% (+1.77 đpt) |
| symptom2disease | Linear SVC | 97.76% → 98.27% (+0.51 đpt) | 97.75% → 96.82% (-0.93 đpt) | 30.08% → 32.20% (+2.13 đpt) |
| symptom2disease | Random Forest | 92.84% → 94.08% (+1.23 đpt) | 93.98% → 93.25% (-0.73 đpt) | 18.19% → 23.32% (+5.13 đpt) |
| symptom2disease | XGBoost | 77.09% → 85.63% (+8.54 đpt) | 83.06% → 85.54% (+2.48 đpt) | 21.88% → 27.72% (+5.85 đpt) |
| symptom_to_diagnosis | Naive Bayes | 88.13% → 85.59% (-2.53 đpt) | 85.81% → 87.84% (+2.02 đpt) | 23.50% → 26.54% (+3.04 đpt) |
| symptom_to_diagnosis | Logistic Regression | 92.50% → 86.10% (-6.40 đpt) | 92.24% → 91.51% (-0.73 đpt) | 26.08% → 30.07% (+3.99 đpt) |
| symptom_to_diagnosis | Linear SVC | 91.24% → 88.75% (-2.49 đpt) | 90.41% → 91.62% (+1.22 đpt) | 26.85% → 26.46% (-0.40 đpt) |
| symptom_to_diagnosis | Random Forest | 85.53% → 85.71% (+0.18 đpt) | 86.85% → 87.53% (+0.68 đpt) | 13.39% → 25.88% (+12.49 đpt) |
| symptom_to_diagnosis | XGBoost | 74.92% → 75.70% (+0.78 đpt) | 82.19% → 80.95% (-1.24 đpt) | 17.57% → 18.22% (+0.65 đpt) |

ViMedical chạy toàn bộ 680 câu qua cùng luồng chatbot offline cho cả hai phiên bản. Macro-F1 và recall dùng những câu có nhãn trong phạm vi từng nhánh. Câu bị từ chối trong phạm vi tính là dự đoán sai.
Môi trường chạy dùng ánh xạ triệu chứng offline và không có mô hình dịch NMT hoặc semantic matching cục bộ.

| Nhánh | Câu dùng tính F1 | Câu in_scope không có nhãn tương ứng | Câu ngoài phạm vi gắn nhãn sẵn |
|---|---:|---:|---:|
| symptom2disease | 320 | 260 | 100 |
| symptom_to_diagnosis | 280 | 300 | 100 |

## Recall từng bệnh

Bảng dưới hiển thị ba mức tăng và ba mức giảm lớn nhất trên test nội bộ cho mỗi nhánh. Số câu tham chiếu nhỏ có thể làm một dự đoán đổi đúng hoặc sai tạo ra chênh lệch lớn.

| Nhánh | Mô hình | Nhãn | Số câu | Recall trước → sau |
|---|---|---|---:|---:|
| symptom2disease | XGBoost | Fungal infection | 7 | 57.14% → 85.71% (+28.57 đpt) |
| symptom2disease | XGBoost | Pneumonia | 7 | 57.14% → 85.71% (+28.57 đpt) |
| symptom2disease | XGBoost | Psoriasis | 8 | 62.50% → 87.50% (+25.00 đpt) |
| symptom2disease | XGBoost | Arthritis | 7 | 85.71% → 57.14% (-28.57 đpt) |
| symptom2disease | Logistic Regression | peptic ulcer disease | 8 | 100.00% → 75.00% (-25.00 đpt) |
| symptom2disease | Naive Bayes | Common Cold | 7 | 100.00% → 85.71% (-14.29 đpt) |
| symptom_to_diagnosis | Naive Bayes | fungal infection | 7 | 57.14% → 85.71% (+28.57 đpt) |
| symptom_to_diagnosis | Random Forest | fungal infection | 7 | 57.14% → 85.71% (+28.57 đpt) |
| symptom_to_diagnosis | Naive Bayes | diabetes | 6 | 83.33% → 100.00% (+16.67 đpt) |
| symptom_to_diagnosis | Logistic Regression | peptic ulcer disease | 7 | 100.00% → 71.43% (-28.57 đpt) |
| symptom_to_diagnosis | XGBoost | dengue | 8 | 87.50% → 62.50% (-25.00 đpt) |
| symptom_to_diagnosis | Random Forest | diabetes | 6 | 100.00% → 83.33% (-16.67 đpt) |

## Cặp dự đoán nhầm

Số lượt là tổng dự đoán nhầm của năm mô hình. Một câu có thể được tính cho nhiều mô hình. Chiều mũi tên đi từ nhãn thật sang nhãn dự đoán.

| Nhánh | Tập | Nhãn thật → dự đoán | Trước | Sau |
|---|---|---|---:|---:|
| symptom2disease | test | hypertension → drug reaction | 6 | 6 |
| symptom2disease | test | chicken pox → dengue | 5 | 4 |
| symptom2disease | test | dengue → chicken pox | 4 | 5 |
| symptom2disease | test | diabetes → urinary tract infection | 4 | 5 |
| symptom2disease | test | fungal infection → chicken pox | 4 | 2 |
| symptom2disease | vimedical | pneumonia → bronchial asthma | 68 | 67 |
| symptom2disease | vimedical | arthritis → dengue | 49 | 23 |
| symptom2disease | vimedical | gastroesophageal reflux disease → migraine | 37 | 43 |
| symptom2disease | vimedical | migraine → hypertension | 19 | 33 |
| symptom2disease | vimedical | bronchial asthma → pneumonia | 22 | 32 |
| symptom_to_diagnosis | test | chicken pox → dengue | 11 | 10 |
| symptom_to_diagnosis | test | dengue → chicken pox | 7 | 8 |
| symptom_to_diagnosis | test | pneumonia → bronchial asthma | 6 | 5 |
| symptom_to_diagnosis | test | fungal infection → psoriasis | 6 | 4 |
| symptom_to_diagnosis | test | drug reaction → hypertension | 5 | 5 |
| symptom_to_diagnosis | vimedical | bronchial asthma → pneumonia | 52 | 47 |
| symptom_to_diagnosis | vimedical | pneumonia → bronchial asthma | 40 | 45 |
| symptom_to_diagnosis | vimedical | migraine → drug reaction | 31 | 0 |
| symptom_to_diagnosis | vimedical | bronchial asthma → drug reaction | 29 | 2 |
| symptom_to_diagnosis | vimedical | gastroesophageal reflux disease → migraine | 27 | 27 |

## Dữ liệu đối chiếu

- `macro_f1.csv` có 10 mô hình × 3 tập.
- `recall_tung_benh.csv` có recall, số câu tham chiếu và thay đổi theo từng nhãn, mô hình và tập.
- `cap_nham_co_huong.csv` có các cặp theo mô hình. Cột `priority` đánh dấu cụm bệnh cần theo dõi.
- `vimedical_du_doan_theo_id.csv` có kết quả của cả 680 câu cho mỗi tổ hợp và lý do từ chối.
- `vimedical_pham_vi_va_tu_choi.csv` tổng hợp từ chối cho từng phạm vi.
- `doi_chieu_manifest.json` lưu mã lượt chạy và dấu vân tay dữ liệu, mô hình.

Các mô hình mới nằm trong `03_mo_hinh/runs/`. Bản mô hình mà ứng dụng đang nạp vẫn thuộc mốc cũ.
