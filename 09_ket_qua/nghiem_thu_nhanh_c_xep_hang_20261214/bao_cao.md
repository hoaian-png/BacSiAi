# Nghiệm thu xếp hạng Top-1 nhánh C

Web Local tăng từ **30/200 (15,0%) lên 33/200 (16,5%)**. Cả ba câu cải thiện đều thuộc nhóm 87 ca trước đó đã trả kết quả nhưng xếp sai bệnh. Tất cả câu đúng trước đó vẫn đúng. Top-3 giảm **35/180 → 32/180**.

## Phân tích 170 ca sai trước sửa

- **87 ca** đã trả nhãn đầu bảng nhưng nhãn này sai. Trong nhóm đó, 59 ca có hai cột triệu chứng, 23 ca có ba cột và 5 ca có bốn cột.
- Nhãn kỳ vọng có trong Top-3 ở **15/87** ca. Có **72/87** ca mà nhãn kỳ vọng nằm ngoài Top-3. Hai ca có vector triệu chứng trùng với ca khác mang nhãn kỳ vọng khác.
- **83 ca** còn lại cần hỏi làm rõ. Tập này được giữ nguyên hành vi để tập trung vào các câu đã đủ điều kiện trả lời trực tiếp.

Bảng `phan_tich_170_ca.csv` chứa cột triệu chứng, nhãn kỳ vọng, ứng viên trước và sau, và kết quả từng ca.

## Kết quả HTTP trên bộ 200 câu cố định

| Chỉ số | Trước | Sau |
| --- | ---: | ---: |
| Tổng đúng | 30/200 | 33/200 |
| Tổng còn sai | 170/200 | 167/200 |
| Top-1 trả lời trực tiếp trong phạm vi | 10/180 | 13/180 |
| Nhãn đứng đầu, kể cả khi hỏi thêm | 18/180 | 21/180 |
| Top-3 trong phạm vi | 35/180 | 32/180 |
| Cần hỏi thêm | 83/180 | 83/180 |
| Từ chối oan | 0/180 | 0/180 |
| Chặn câu không có triệu chứng hiện tại | 20/20 | 20/20 |

Ba ca Sai → Đúng là **#014** và **#016** viêm xoang cấp, **#093** gút. A/B khớp từng dự đoán, điểm xác suất và lý do phản hồi so với lượt trước. Nhánh A giữ **32/37**, nhánh B giữ **25/34** trên bộ hồi quy ba nhánh.

Hai lượt HTTP ứng viên và cấu hình mặc định đều chạy Uvicorn trên loopback với `POST /api/chat`, `dataset_key="disease_symptom_extensive"`, `model_key="naive_bayes"`, `use_ensemble=false` và session riêng cho mỗi câu. Hai lượt đạt cùng điểm. Kịch bản HTTP đa lượt xác nhận lời đáp “Có” vẫn thêm đúng đặc trưng được hỏi.

Toàn bộ pytest đạt **239/239**. Kết quả JUnit nằm trong `pytest.xml`.

## Cách chọn cấu hình xếp hạng

Hồ sơ `03_mo_hinh/disease_symptom_extensive/symptom_rank_profiles.npz` lấy chỉ mục tổ hợp triệu chứng từ **95.205 dòng Train**. Phiếu của từng dòng được điều chỉnh theo xác suất rút ra một tập con 2–4 triệu chứng từ dòng đó. Hệ thống chỉ xếp lại các câu đã đủ điều kiện trả lời, có 2–4 cột trong nhóm cột được hỗ trợ bởi từ điển tiếng Việt, và có tổ hợp được tìm thấy trong Train. Điểm Naive Bayes gốc vẫn quyết định chặn và hỏi làm rõ.

Thử nghiệm tần suất tổ hợp không trọng số làm giảm Top-1 trên Validation. Phương án gộp điểm với mô hình khác cải thiện nhẹ trên Validation chung nhưng tụt Top-1 trên Test mô phỏng theo từ điển. Cấu hình cuối được chọn theo Top-1 trực tiếp trên Validation mô phỏng cột tiếng Việt, với hệ số nội suy **16**. Phép đo Test chạy sau khi cố định cấu hình.

| Mô phỏng đầu vào thưa | Naive Bayes gốc | Xếp lại |
| --- | ---: | ---: |
| Validation theo từ điển, Top-1 trực tiếp | 53,66% | 58,08% |
| Test theo từ điển, Top-1 trực tiếp | 54,04% | 57,71% |
| Test trên toàn bộ cột đã học, Top-1 trực tiếp | 64,82% | 64,32% |

Cấu hình mặc định ưu tiên Top-1 cho câu tiếng Việt thưa theo yêu cầu. Điểm Top-3 trên Web Local và Top-1 trên mô phỏng toàn bộ cột là hai đánh đổi đã đo được. Bundle Naive Bayes gốc giữ nguyên SHA-256. SHA-256 Train, Validation, Test, ViMedical external test và bộ 200 câu đã được đối chiếu. Bộ 200 dùng để phân tích lỗi và nghiệm thu, còn chỉ mục và lựa chọn cấu hình dùng Train và Validation.

Xem `benchmark_xep_hang_weighted_route.json` để kiểm tra số liệu Validation/Test, `doi_chieu.json` để xem số liệu tổng hợp và `http_200_after.json` để xem phản hồi từng câu.
