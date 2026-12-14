# Nghiệm thu nhánh C trên 200 câu tiếng Việt

Web Local trả đúng **27/200 câu (13,5%)**, còn sai **173/200 (86,5%)**. Trên cùng bộ câu hỏi, cấu hình trước sửa đạt 23/200 (11,5%). Cả 20 câu không có triệu chứng hiện tại được chặn sau sửa.

| Lượt đo | Đúng | Còn sai |
| --- | ---: | ---: |
| Mốc tham chiếu trên 20 câu trong yêu cầu | 3/20 · 15,0% | 17/20 · 85,0% |
| 200 câu trước sửa, Random Forest | 23/200 · 11,5% | 177/200 · 88,5% |
| 200 câu sau sửa, Naive Bayes | 27/200 · 13,5% | 173/200 · 86,5% |

Hai lượt đo 200 câu dùng cùng nội dung và nhãn kỳ vọng. Mốc 20 câu dùng một bộ câu hỏi khác. Bộ mới có 180 mô tả giả lập thuộc 48 nhãn và 20 câu thử từ chối. Mỗi lần gọi `POST /api/chat` dùng một session độc lập, `dataset_key="disease_symptom_extensive"`, `use_ensemble=false` và Uvicorn chạy trên loopback. Mọi dữ liệu trong bộ này chỉ phục vụ đánh giá HTTP và kiểm tra hồi quy xử lý đầu vào. Bộ chọn mô hình dùng Validation của dataset bảng.

## Tỷ lệ còn sai theo chuyên khoa

Cột Top‑1 sai tính cả ca cần hỏi thêm và ca bị từ chối. Cột đoán lệch chỉ đếm ca đã hiển thị kết quả đầu bảng nhưng lệch nhãn kỳ vọng. Top‑3 đúng tính cả danh sách ứng viên dùng nội bộ để hỏi làm rõ.

| Nhóm | Số câu | Top‑1 sai | Top‑3 đúng | Từ chối oan | Cần làm rõ | Đoán lệch |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Hô hấp | 23 | 21/23 · 91,3% | 7/23 · 30,4% | 0 | 5 | 16 |
| Tiêu hóa | 23 | 21/23 · 91,3% | 5/23 · 21,7% | 3 | 6 | 12 |
| Da liễu | 23 | 23/23 · 100% | 0/23 · 0% | 2 | 14 | 7 |
| Tiết niệu | 22 | 20/22 · 90,9% | 4/22 · 18,2% | 2 | 7 | 11 |
| Cơ xương khớp | 22 | 22/22 · 100% | 1/22 · 4,5% | 5 | 15 | 2 |
| Mắt / Tai Mũi Họng / Răng Hàm Mặt | 23 | 23/23 · 100% | 3/23 · 13,0% | 3 | 12 | 8 |
| Thần kinh / Tâm thần | 22 | 22/22 · 100% | 4/22 · 18,2% | 4 | 14 | 4 |
| Tim mạch / Nội tiết | 22 | 21/22 · 95,5% | 1/22 · 4,5% | 1 | 12 | 8 |
| **Tổng trong phạm vi** | **180** | **173/180 · 96,1%** | **25/180 · 13,9%** | **20** | **85** | **68** |

Top‑1 trả lời trực tiếp tăng từ 4/180 lên 7/180. Nếu chấm cả nhãn đầu bảng trong các ca tạm hỏi thêm, Top‑1 xếp hạng của mô hình mới là 12/180 (6,7%). Top‑3 tăng từ 7/180 (3,9%) lên 25/180 (13,9%). Từ chối oan giảm từ 95 xuống 20 ca. Nhóm chặn cải thiện từ 19/20 lên **20/20 (100%)**, tỷ lệ lọt từ 5% xuống **0%**.

## Benchmark đầu vào thưa

Danh sách cột gồm 377 đặc trưng, 310 cột có mẫu dương trong Train. Từng lượt giữ đúng 2, 3 hoặc 4 cột dương đã được học và dùng chung mask giữa năm mô hình. Những dòng không đủ số cột dương được loại khỏi lượt tương ứng. Tổng số lượt Validation là 59.268 và Test là 59.262. Một dòng có thể tham gia nhiều lượt theo số cột được giữ.

| Mô hình | Validation Top‑1 | Validation Top‑3 | Test Top‑1 | Test Top‑3 |
| --- | ---: | ---: | ---: | ---: |
| Random Forest | 59,0% | 79,1% | 58,8% | 78,8% |
| LinearSVC | 61,3% | 81,9% | 60,8% | 81,9% |
| Logistic Regression | 61,1% | 83,1% | 60,8% | 83,3% |
| **Naive Bayes** | **65,0%** | **87,3%** | **65,0%** | **87,3%** |
| XGBoost | 60,6% | 81,9% | 60,4% | 81,8% |

Web Local nay khuyến nghị Naive Bayes theo kết quả Validation. Ứng dụng tiếp tục nạp năm bundle sẵn có của nhánh C. Hồ sơ tần suất triệu chứng theo nhãn được tạo riêng từ Train để chọn câu hỏi làm rõ giữa tối đa 5 ứng viên. Khi chỉ có một cột hoặc xác suất đầu bảng dưới 5%, giao diện yêu cầu thêm thông tin và giữ ứng viên ở trường xếp hạng của API. Trường hợp không có triệu chứng hiện tại hoặc chỉ có cột chưa được học vẫn bị từ chối. Đã xác minh qua HTTP rằng trả lời “Có” trong cùng session bổ sung đúng triệu chứng được hỏi.

## Hồi quy và lỗi còn lại

- Phủ tên tiếng Việt cho **450/450** nhãn. Tất cả tên hiển thị trong phản hồi của lượt 200 câu đã được đối chiếu.
- Nhánh A giữ 32/37 Top‑1 và 34/35 Top‑3 trên các câu được gắn A trong bộ 50 câu ba dataset, tính hai ca chặn trong Top‑1. Nhánh B giữ 25/34 Top‑1 và 30/32 Top‑3 theo cùng cách chấm. Không có ca A/B chuyển Đúng → Sai.
- Toàn bộ pytest đạt **223/223**. Kết quả JUnit nằm trong `pytest_final.xml`.
- Da liễu, Cơ xương khớp, Mắt/Tai Mũi Họng/Răng Hàm Mặt và Thần kinh/Tâm thần chưa có Top‑1 trả lời trực tiếp đúng. Da liễu còn thiếu đặc trưng phân biệt hình thái và vị trí tổn thương. Mô tả cơ xương khớp thường chỉ bật vị trí đau, hoặc thiếu tín hiệu tương ứng với các cột chưa có mẫu dương. Nhóm Mắt/Tai/Mũi/Họng/Răng nhận diện được đau và dịch tiết ở nhiều ca nhưng vẫn xếp nhầm bệnh. Nhánh C còn chênh lệch lớn giữa dữ liệu bảng được che cột và mô tả tự nhiên tiếng Việt.

Dữ liệu chạy thật gồm `benchmark_sparse.json`, `http_200_before.json`, `http_200_after.json`, `http_50_before.json`, `http_50_after.json`, `http_hoi_lam_ro.json` và `tong_hop_http.json`. Bộ câu hỏi nằm trong `bo_200_cau.csv`.
