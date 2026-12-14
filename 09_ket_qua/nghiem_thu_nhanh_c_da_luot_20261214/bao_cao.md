# Nghiệm thu nhánh C có hỏi làm rõ đa lượt

Trên đúng bộ 200 câu, cấu hình khóa chốt sớm đạt **22/200 (11,0%)** ở lượt đầu và **65/200 (32,5%)** sau tối đa hai lượt trả lời mô phỏng. Mốc bản `6fa943c` là **30/200 (15,0%)**. Cả hai kịch bản chặn đúng **20/20**, với **0/180** ca từ chối oan.

| Chỉ số | Mốc 6fa943c | Một lượt mới | Đa lượt mô phỏng |
|---|---:|---:|---:|
| Tổng đúng / 200 | 30 · 15,0% | 22 · 11,0% | 65 · 32,5% |
| Tổng còn sai / 200 | 170 · 85,0% | 178 · 89,0% | 135 · 67,5% |
| Top-1 trả trực tiếp trong phạm vi | 10/180 · 5,6% | 2/180 · 1,1% | 45/180 · 25,0% |
| Top-1 xếp hạng, kể cả đang hỏi thêm | 18/180 | 18/180 | 85/180 |
| Top-3 ứng viên trong phạm vi | 35/180 · 19,4% | 35/180 · 19,4% | 116/180 · 64,4% |
| Có nhãn kỳ vọng trong Top-3 hoặc chặn đúng | 55/200 · 27,5% | 55/200 · 27,5% | 136/200 · 68,0% |
| Cần hỏi làm rõ ở lượt được chấm | 83/180 | 174/180 | 108/180 |
| Từ chối oan | 0/180 | 0/180 | 0/180 |
| Chặn không triệu chứng | 20/20 | 20/20 | 20/20 |

Ca còn chờ làm rõ được tính vào “còn sai” trong phép chấm trả trực tiếp. Trên 180 ca có nhãn, lượt đầu chỉ trả Top-1 ở 6 ca, còn cuối kịch bản mô phỏng trả Top-1 ở 72 ca. Kịch bản đa lượt có 145 ca nhận hai lượt bổ sung, 27 ca nhận một lượt và 8 ca dừng sau lượt đầu.

Mốc 4/20 trong yêu cầu thuộc bộ test độc lập. Các tỷ lệ trong bảng đối chiếu trên đúng bộ 200 câu có sẵn trong dự án.

## Tỷ lệ đúng và còn sai theo chuyên khoa

| Chuyên khoa | Số ca | Mốc đúng | Một lượt đúng | Một lượt còn sai | Đa lượt đúng | Đa lượt còn sai | Top-3 một lượt → đa lượt |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Hô hấp | 23 | 2/23 | 0,0% | 100% | 21,7% | 78,3% | 9 → 13 |
| Tiêu hóa | 23 | 3/23 | 4,3% | 95,7% | 47,8% | 52,2% | 5 → 19 |
| Da liễu | 23 | 1/23 | 0,0% | 100% | 26,1% | 73,9% | 1 → 10 |
| Tiết niệu | 22 | 3/22 | 4,5% | 95,5% | 40,9% | 59,1% | 6 → 17 |
| Cơ xương khớp | 22 | 0/22 | 0,0% | 100% | 4,5% | 95,5% | 2 → 13 |
| Mắt / Tai Mũi Họng / Răng Hàm Mặt | 23 | 0/23 | 0,0% | 100% | 17,4% | 82,6% | 7 → 21 |
| Thần kinh / Tâm thần | 22 | 0/22 | 0,0% | 100% | 22,7% | 77,3% | 4 → 13 |
| Tim mạch / Nội tiết | 22 | 1/22 | 0,0% | 100% | 18,2% | 81,8% | 1 → 10 |

Cơ xương khớp còn tỷ lệ sai cao nhất sau hỏi thêm. Cả bốn ca sâu răng đều bật cột `toothache` và nhận câu hỏi làm rõ.

## Thay đổi suy luận và thiết kế phép đo

- Nhánh C chỉ hiển thị kết luận đầu bảng khi có ít nhất bốn cột triệu chứng, điểm dẫn đầu đạt 5% và hơn vị trí hai ít nhất 2,5 điểm phần trăm. Khi thiếu điều kiện, app giữ danh sách ứng viên để đối chiếu và đặt tối đa ba câu hỏi. Câu hỏi Có/Không theo ngữ cảnh hiện tại có thể được ưu tiên, các câu còn lại lấy dấu hiệu phân biệt từ năm ứng viên đầu.
- Bộ ưu tiên chuyên khoa dùng tám nhóm đặc trưng và hồ sơ tần suất từ Train. Khi ít nhất hai dấu hiệu chỉ rõ cùng một nhóm, hệ thống hạ điểm ứng viên có hồ sơ nghiêng rõ sang nhóm khác. Các câu Có/Không theo số cập nhật cùng session; dấu hiệu phủ định làm giảm điểm lớp thường có dấu hiệu đó.
- Cả hai kịch bản gọi `POST /api/chat` trên Uvicorn loopback, `dataset_key="disease_symptom_extensive"`, `model_key="naive_bayes"`, `use_ensemble=false`. Mỗi ca có một session riêng. Kịch bản đa lượt dùng nhãn kỳ vọng **chỉ trong bộ giả lập** để tra hồ sơ Train. Có được chọn nếu đặc trưng hỏi có tần suất ít nhất 15% trong hồ sơ, các câu Có/Không còn lại trả lời Không. Ca đối chứng dừng ngay sau lượt đầu.
- Điểm đa lượt đo khả năng xử lý câu trả lời mô phỏng tạo từ hồ sơ cùng nguồn Train. Hồ sơ không ghi đủ triệu chứng của từng bệnh nhân, nên con số này không đại diện cho tỷ lệ chẩn đoán ngoài thực tế.
- Nhánh A giữ **32/37**, nhánh B **25/34**. Xác suất, nhãn xếp hạng và lý do phản hồi khớp từng câu với lượt hồi quy trước. SHA-256 của bộ 200, Train, Validation, Test và ViMedical external test khớp các mốc đã lưu. Bộ 200 chỉ được đọc ở bước nghiệm thu.

## Benchmark mô hình trên đầu vào 2–4 triệu chứng

Mọi ứng viên chạy trên cùng tập con được che từ từng split. Giới hạn tối đa 100 dòng gốc mỗi nhãn để thực nghiệm CPU. Tách ở cấp dòng gốc thành 23.553 dòng fit và 6.661 dòng hiệu chỉnh, cùng thuộc Train, rồi mới thêm mẫu thưa. Sau tăng cường, hai nhóm có 90.327 và 25.574 dòng. Logistic Regression dùng SGD với hàm mất mát log-loss. LinearSVC đóng băng trước khi hiệu chỉnh sigmoid trên nhóm Train riêng. TF-IDF từ điển word 1–2 và char 3–5 n-gram của ứng viên văn bản hóa chỉ fit từ các chuỗi triệu chứng Train.

| Mô hình | Prior tốt nhất trên Validation | Val Top-1 | Val Top-3 | Test Top-1 | Test Top-3 |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Naive Bayes hiện có** | **0,0** | **65,17%** | **87,35%** | **64,79%** | **87,10%** |
| Logistic Regression nhị phân | 0,5 | 62,57% | 84,91% | 61,89% | 84,25% |
| LinearSVC nhị phân, hiệu chỉnh | 0,5 | 62,45% | 84,91% | 61,82% | 84,27% |
| TF-IDF word + char, Logistic Regression | 0,5 | 62,93% | 85,39% | 62,53% | 84,80% |

Validation có 59.268 lượt quan sát thưa, Test có 59.262 lượt. Chọn mô hình và số mũ prior trên Validation trước khi đo Test cho từng ứng viên. Giữ Naive Bayes làm khuyến nghị Web Local và lưu bundle chat vào `03_mo_hinh/disease_symptom_extensive/chat/chat_sparse.joblib`. Các bundle mô hình phục vụ bảng thực nghiệm giữ nguyên. Prior toàn cục tốt nhất của Naive Bayes là 0. Khi còn dưới bốn cột, hệ số 0,25 chỉ điều chỉnh các ứng viên sát điểm dẫn đầu để sắp câu hỏi làm rõ. Prior lấy tần suất lớp trong Train và được dùng như trọng số dữ liệu.

Kết quả từng mức thưa và ứng viên nằm trong `benchmark.json`. Kết quả HTTP ở `http_200_after.json`, `http_200multi_after.json`, `http_50_after.json` và bảng đối chiếu ở `doi_chieu.json`.

Toàn bộ pytest đạt **243/243**. Kết quả JUnit nằm trong `pytest_nghiem_thu.xml`.
