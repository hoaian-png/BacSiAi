# Nghiệm thu bổ sung dữ liệu Hugging Face cho Symptom2Disease

Hai lần chạy đối chiếu dùng chung 50 câu từ tài liệu QA, POST trên Uvicorn cục bộ với session riêng, cùng cấu hình Symptom2Disease + Linear SVC. Top-1 đúng khi khớp nhãn kỳ vọng, hoặc khi API từ chối ở ca ngoài phạm vi. Nhóm Khó gồm cả 5 ca ngoài phạm vi.

Mốc trước HF lấy bundle của lượt 982 mẫu (run_20261211_185320). Lần chạy thử thêm trên bundle mặc định tại workspace đạt 28/50 và được lưu riêng trong web_before.json. Mốc so sánh chính là lần tái lập đúng 31/50.

| Nhóm | Trước HF đúng / sai | Sau HF đúng / sai | Thay đổi tỷ lệ đúng |
|---|---:|---:|---:|
| Tổng | 31/50 (62.0%) / 19/50 (38.0%) | 32/50 (64.0%) / 18/50 (36.0%) | +2.0 đpt |
| Dễ | 14/15 (93.3%) / 1/15 (6.7%) | 14/15 (93.3%) / 1/15 (6.7%) | +0.0 đpt |
| Trung bình | 8/20 (40.0%) / 12/20 (60.0%) | 9/20 (45.0%) / 11/20 (55.0%) | +5.0 đpt |
| Khó | 9/15 (60.0%) / 6/15 (40.0%) | 9/15 (60.0%) / 6/15 (40.0%) | +0.0 đpt |
| Top-1 trong phạm vi | 28/45 (62.2%) / 17/45 (37.8%) | 29/45 (64.4%) / 16/45 (35.6%) | +2.2 đpt |
| Top-3 trong phạm vi | 40/45 (88.9%) / 5/45 (11.1%) | 38/45 (84.4%) / 7/45 (15.6%) | -4.4 đpt |
| Chặn ngoài phạm vi | 3/5 (60.0%) / 2/5 (40.0%) | 3/5 (60.0%) / 2/5 (40.0%) | +0.0 đpt |

Câu chuyển sang đúng [22, 24]. Câu chuyển sang sai [34].

Pytest toàn thư mục trả về 177 đạt, 7 thất bại, 0 lỗi và 0 bỏ qua. Toàn bộ ca pytest được chạy. Riêng ca giả lập lỗi xuất artifact dùng một tập con dữ liệu bảng 8 lớp để giữ nguyên phép kiểm tra trong thư mục tạm. Lượt không thay fixture được dừng ở bước huấn luyện lại nhánh bảng 450 lớp. Bài đo HTTP sau HF nạp bundle riêng của lượt mới.

## Macro-F1 trên split nội bộ cố định

| Mô hình | Validation trước → sau | Test trước → sau |
|---|---:|---:|
| naive_bayes | 93.57% → 94.26% | 96.07% → 94.92% |
| logistic_regression | 98.33% → 98.27% | 95.73% → 96.85% |
| linear_svc | 98.27% → 97.62% | 96.82% → 97.31% |
| random_forest | 94.08% → 94.67% | 93.25% → 94.33% |
| xgboost | 85.63% → 85.46% | 85.54% → 85.70% |

Các split validation, test và CSV ViMedical giữ nguyên theo SHA-256. Dữ liệu ngoài chỉ bổ sung vào train sau chuẩn hóa, khử trùng lặp và đối chiếu gần trùng theo ký tự. Kiểm tra này có giới hạn với diễn đạt lại hoặc bản dịch.

Hai bản gốc gồm 157.036 dòng Jainam và 10.110 dòng Prognosis. Jainam có nhiều nhãn ở nhóm tin cậy cao trên mọi dòng. Prognosis bổ sung 39 dòng dạng danh sách triệu chứng cho 23 nhãn. 120 dòng drug reaction bị loại do thiếu ngữ cảnh dùng thuốc.

Train tăng từ 982 lên 1.021 mẫu, giữ đủ 24 lớp. Các bundle run_20261212_162311 được lưu riêng nên bộ 15 mô hình chính thức của ứng dụng vẫn ở phiên bản hiện hành.

## Đối chiếu các ca pytest thất bại

Cả 7 ca thất bại tái hiện khi nạp lại train trước bổ sung từ bản backup. Chúng liên quan tới kỳ vọng cũ của nhánh bảng hoặc số lớp trong từ điển bệnh. Nhật ký JUnit của toàn suite nằm trong pytest_fixture.xml. Lượt đối chiếu 7 ca với dữ liệu cũ nằm trong pytest_baseline_failures.xml.
