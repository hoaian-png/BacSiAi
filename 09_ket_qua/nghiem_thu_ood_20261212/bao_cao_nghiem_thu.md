# Nghiệm thu huấn luyện và hiệu chỉnh OOD

Mốc 29/50 do người dùng cung cấp. Cột tái chạy mô hình mặc định đo cùng môi trường với lượt mới và đạt 28/50. Hai lượt HTTP dùng đúng 50 câu, chọn Symptom2Disease + Linear SVC và tạo session riêng cho từng câu.

| Nhóm | Mốc cung cấp đúng / sai | Mô hình mặc định tái chạy đúng / sai | Mô hình mới đúng / sai |
|---|---:|---:|---:|
| Tổng | 29 / 21 (58.0% đúng) | 28 / 22 (56.0% đúng) | 35 / 15 (70.0% đúng) |
| Dễ | 13 / 2 (86.7% đúng) | 12 / 3 (80.0% đúng) | 14 / 1 (93.3% đúng) |
| Trung bình | 10 / 10 (50.0% đúng) | 8 / 12 (40.0% đúng) | 10 / 10 (50.0% đúng) |
| Khó | 6 / 9 (40.0% đúng) | 8 / 7 (53.3% đúng) | 11 / 4 (73.3% đúng) |
| Top-3 trong phạm vi | 39 / 6 (86.7% đúng) | 37 / 8 (82.2% đúng) | 39 / 6 (86.7% đúng) |
| Chặn ngoài phạm vi | 2 / 3 (40.0% đúng) | 3 / 2 (60.0% đúng) | 5 / 0 (100.0% đúng) |

Các câu #46–#48 bị từ chối bằng bộ lọc chuyên khoa. Nhóm Khó có cả 5 ca ngoài phạm vi.

## Hiệu chỉnh OOD độc lập

Ngưỡng điểm dấu hiệu 2 được chọn trên validation trong phạm vi và tập OOD calibration. 19/29 ca OOD bị chặn, so với 5/29 khi chưa bật bộ lọc. Không phát sinh từ chối mới trên 164 ca validation nội bộ.
Trên 14 ca OOD test giữ riêng, số ca bị chặn tăng từ 1 lên 8. Test nội bộ giữ 161/174 dự đoán đúng và không phát sinh từ chối mới.

| Chuyên khoa | Số ca test | Chặn trước | Chặn sau |
|---|---:|---:|---:|
| chan_thuong | 4 | 0 | 2 |
| rang_ham_mat | 8 | 1 | 6 |
| tai_mui_hong | 2 | 0 | 0 |

## Dữ liệu và huấn luyện

Train có 1177 mẫu thuộc 24 nhãn, từ 29 đến 66 mẫu mỗi nhãn.
ChatDoctor đóng góp 154 mẫu, Prognosis 2 mẫu. Các mẫu Dux bị loại theo tiêu chí làm sạch, đối chiếu gần trùng và giới hạn lớp. Các tập train, calibration và test OOD giữ riêng. Validation, test nội bộ và ViMedical giữ nguyên theo SHA-256. Kiểm tra gần trùng theo văn bản có giới hạn với bản dịch hoặc diễn đạt lại.
Năm bundle đã lưu trong 03_mo_hinh/runs/run_20261212_165559. Macro-F1 test Linear SVC là 97,30%. Phiên nghiệm thu nạp bundle mới, còn ứng dụng mặc định vẫn trỏ bộ 15 mô hình chính thức.

## Cùng bundle qua HTTP trước và sau bật OOD

Bundle mới khi tắt bộ lọc đạt 33/50 và chặn 3/5. Khi bật bộ lọc đạt 35/50 và chặn 5/5. Trong 45 ca trong phạm vi, Top-1 giữ 30/45, Top-3 giữ 39/45. Bundle trước bổ sung của lượt run_20261212_162311 được tái chạy cùng môi trường và đạt 32/50. Kết quả lần lượt nằm ở web_after_ungated.json và web_before_augmentation.json.

## Pytest

Đã chạy đủ 188 ca, với 181 ca đạt và 7 ca thất bại. Bảy ca trùng với danh sách lỗi baseline đã tái hiện trước đó, liên quan tới nhánh bảng hoặc kỳ vọng số lớp trong từ điển. Riêng ca kiểm tra xuất artifact khi huấn luyện giả lập dùng fixture bảng 8 lớp để chạy kiểm tra trong thư mục tạm. Tệp kết quả là pytest_fixture.xml.
