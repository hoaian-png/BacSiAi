# Nghiệm thu ánh xạ triệu chứng nhánh C

Web Local tăng từ **27/200 (13,5%) lên 30/200 (15,0%)**. Cả 20 ca trong phạm vi từng bị từ chối đã được xử lý tiếp, còn nhóm đối chứng vẫn chặn đủ **20/20**. Không có câu nào chuyển từ đúng sang sai.

## Phân tích 173 ca sai trước sửa

| Kiểu lỗi quan sát qua HTTP | Số ca |
| --- | ---: |
| Không ánh xạ được cột triệu chứng | 20 |
| Chỉ bật một cột nên phải hỏi thêm | 77 |
| Có ít nhất hai cột nhưng điểm đầu bảng dưới ngưỡng, phải hỏi thêm | 8 |
| Đã trả nhãn đầu bảng nhưng xếp sai | 68 |

File `phan_tich_173_ca.csv` ghi mẫu đầu vào, đặc trưng và ứng viên trước sửa, vị trí nhãn kỳ vọng nếu có trong Top-3, và kết quả sau sửa. Các nhóm lỗi là hành vi quan sát được ở API. Ví dụ, một ca hỏi thêm có thể thiếu cột do cách diễn đạt hoặc do người dùng thực sự chỉ nêu một triệu chứng.

## Kết quả trên bộ 200 câu cố định

| Chỉ số | Trước | Sau |
| --- | ---: | ---: |
| Tổng đúng | 27/200 | 30/200 |
| Tổng còn sai | 173/200 | 170/200 |
| Top-1 được trả trực tiếp trong phạm vi | 7/180 | 10/180 |
| Nhãn đứng đầu, kể cả khi cần hỏi thêm | 12/180 | 18/180 |
| Top-3 trong phạm vi | 25/180 | 35/180 |
| Từ chối oan trong phạm vi | 20/180 | 0/180 |
| Cần hỏi thêm | 85/180 | 83/180 |
| Chặn câu không có triệu chứng hiện tại | 20/20 | 20/20 |

| Nhóm | Số câu | Top-1 trực tiếp | Top-3 | Từ chối oan |
| --- | ---: | ---: | ---: | ---: |
| Hô hấp | 23 | 2 → 2 | 7 → 9 | 0 → 0 |
| Tiêu hóa | 23 | 2 → 3 | 5 → 6 | 3 → 0 |
| Da liễu | 23 | 0 → 1 | 0 → 1 | 2 → 0 |
| Tiết niệu | 22 | 2 → 3 | 4 → 5 | 2 → 0 |
| Cơ xương khớp | 22 | 0 → 0 | 1 → 2 | 5 → 0 |
| Mắt / Tai Mũi Họng / Răng Hàm Mặt | 23 | 0 → 0 | 3 → 7 | 3 → 0 |
| Thần kinh / Tâm thần | 22 | 0 → 0 | 4 → 4 | 4 → 0 |
| Tim mạch / Nội tiết | 22 | 1 → 1 | 1 → 1 | 1 → 0 |

Ba ca chuyển Sai → Đúng là **#037** bệnh trĩ, **#069** zona và **#085** tăng sản lành tính tuyến tiền liệt. Trong 180 ca có nhãn, sau sửa còn 83 ca cần hỏi thêm và 87 ca xếp nhầm khi trả kết quả trực tiếp.

## Phạm vi sửa và hồi quy

- Nhánh C nhận thêm cụm đồng nghĩa và liên kết vị trí với tính chất triệu chứng. Các vị trí dễ lẫn như ngón chân cái và vùng ngón cái gần cổ tay được phân biệt trước khi tạo vector. Các cụm liên quan đến đại tiện, tiểu tiện và đau răng được nhận dạng trong ngữ cảnh đi kèm.
- Parser của nhánh C phân biệt thời điểm khởi phát với triệu chứng đã khỏi, nhận các mô tả mất chức năng như khó nhắm mắt, và tách buồn nôn khỏi nôn khi gặp “nôn nao”.
- Cả hai lượt dùng bundle Naive Bayes chính thức với cùng SHA-256. SHA-256 của Train, Validation, Test, ViMedical external test và bộ 200 câu được kiểm tra lại. Mô hình giữ nguyên. Kết quả đo hồi quy trên chính bộ 200 câu đã dùng để phân tích lỗi.
- Web Local chạy 100% offline, mỗi câu một session và `use_ensemble=false`. Kiểm thử đa lượt xác nhận lời đáp “Có” vẫn bổ sung đúng đặc trưng được hỏi trong cùng session. Nhánh A giữ **32/37**, nhánh B giữ **25/34**. Dự đoán, điểm xác suất và lý do phản hồi của A/B khớp từng câu với lượt trước.
- Toàn bộ pytest đạt **235/235**. Kết quả JUnit nằm trong `pytest_final.xml`.

Xem `doi_chieu.json` để đối chiếu nhóm, `http_200_after.json` để xem phản hồi từng câu và `http_50_after.json` để đối chiếu A/B.
