# Huấn luyện nhánh C với đầu vào thưa 2–4 triệu chứng

Trên đúng bộ **200 câu** đã lưu, hai bundle train lại đều đạt **27/200 (13,5%)**, bằng lượt tái chạy bundle hiện tại. Mọi ca đúng trước đó vẫn đúng. Cả hai lượt đều chặn đủ **20/20** câu không có triệu chứng hiện tại. Điểm Web Local chưa tăng nên ứng dụng vẫn nạp bundle chính thức hiện có.

## So sánh Web Local

| Chỉ số | Bundle hiện tại | Mẫu thưa từ toàn bộ cột đã học | Mẫu thưa theo từ điển tiếng Việt |
|---|---:|---:|---:|
| Tổng đúng | 27/200 | 27/200 | 27/200 |
| Top-1 trong phạm vi, trả lời trực tiếp | 7/180 | 7/180 | 7/180 |
| Nhãn đầu bảng, kể cả ca hỏi thêm | 12/180 | 11/180 | 12/180 |
| Top-3 trong phạm vi | 25/180 | 26/180 | 26/180 |
| Từ chối oan trong phạm vi | 20/180 | 20/180 | 20/180 |
| Cần làm rõ | 85/180 | 84/180 | 78/180 |
| Chặn đúng câu không triệu chứng | 20/20 | 20/20 | 20/20 |

Các lượt dùng Web Local `POST /api/chat`, khóa `disease_symptom_extensive`, `naive_bayes`, `use_ensemble=false` và session riêng cho từng câu. Mô hình thử nghiệm chỉ được nạp vào tiến trình Web Local của phép đo. Nhánh A giữ **32/37**, nhánh B giữ **25/34** trên bộ hồi quy chung. Cả hai lượt ứng viên khớp từng dự đoán và từng lý do từ chối của A/B với lượt trước thử nghiệm. Kịch bản HTTP hai lượt xác minh câu trả lời “Có” được gắn vào câu hỏi đang chờ trong cùng session.

## Cách tạo mẫu và chọn mô hình

- Nhánh C giữ 95.205 dòng Train gốc. Với mỗi mức 2, 3 và 4, bộ tạo mẫu chọn ngẫu nhiên không hoàn lại các cột dương đã có trên từng dòng Train đủ điều kiện, rồi giữ nguyên nhãn dòng gốc.
- Lượt phủ toàn schema tạo lần lượt **95.172**, **94.004** và **87.354** mẫu thưa, tổng **276.530**. MultinomialNB dẫn đầu các ứng viên trên Validation thưa. Trên Test mô phỏng, Top-1 là **64,75%** so với **64,77%** của bundle hiện tại.
- Lượt theo từ điển chỉ chọn trong **136 cột đã học có ánh xạ tiếng Việt**, tạo **85.410**, **73.088** và **56.712** mẫu tương ứng, tổng **215.210**. BernoulliNB được chọn bằng Validation mô phỏng cùng nhóm cột. Trên Test mô phỏng này, Top-1 tăng từ **53,63% lên 56,63%** và Top-3 tăng từ **79,64% lên 81,04%**. Kết quả 200 câu vẫn ngang mốc hiện tại.
- LabelEncoder chỉ fit trên Train. Các mẫu thưa của Validation và Test chỉ dùng để đo. SHA-256 của Train, Validation, Test, ViMedical external test và bộ 200 câu đều giữ nguyên. Ngưỡng từ chối và hỏi làm rõ giữ nguyên trong mọi lượt.

## Tệp đối chiếu

- Bundle thử nghiệm: `03_mo_hinh/runs/run_20261214_083646_c_sparse/` và `03_mo_hinh/runs/run_20261214_083827_c_sparse_vi/`.
- `huan_luyen.json` và `tu_dien/huan_luyen.json` lưu SHA-256, số mẫu theo mức thưa, mô hình chọn trên Validation và kết quả Test.
- `doi_chieu.json` và `tu_dien/doi_chieu.json` lưu số liệu tổng hợp. Các tệp `http_*.json` lưu phản hồi thật từng câu.
- Pytest toàn bộ đạt **225/225**. Hai kiểm thử tạo mẫu chạy lại sau khi bổ sung chế độ theo từ điển đều đạt.
