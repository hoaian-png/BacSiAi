# 2026-12-11 — Lọc ứng viên bổ sung cho hai nhánh văn bản

- Đếm từ train.csv thực tế, giữ danh mục 24 nhãn Symptom2Disease và 22 nhãn Symptom to Diagnosis. Mốc dùng để tính số cần bổ sung là 130 / 110 / 100 theo ba mức ưu tiên.
- Quét 29.032 dòng train gốc từ ViHealthQA và ViMedAQA. Một câu về triệu chứng tiết niệu qua bộ lọc tự động và cần duyệt xác nhận nhãn. Lọc thêm notlath/eng_dataset train, ca tiếng Anh mô phỏng của một đồ án riêng, theo nhãn công bố, dấu hiệu trong câu và trùng/gần trùng. Danh sách chờ duyệt có 269 và 267 dòng, cùng tập trung vào 4 nhãn. Hai danh sách dùng chung nguồn và nhiều dòng.
- ViMedical/Kalapa bị loại toàn bộ. HoangHa/medical-data chưa dùng vì thiếu nguồn cấp ca để xác minh độc lập. Nhãn bệnh trùng nhau giữa nguồn chỉ là dấu hiệu cần truy nguồn, chưa chứng minh trùng ca.
- Đánh dấu 4 câu allergy trong mỗi nhánh có hen/khò khè. Dò ngữ cảnh dùng thuốc cho thấy 36/36 và 33/33 câu drug reaction thiếu các cụm thời gian mà bộ lọc nhận diện. Giữ các dòng này trong train hiện tại để tránh làm rỗng lớp trước khi có nguồn thay thế.
- Lưu CSV ứng viên và độ phủ theo nhãn, chưa nhập train và chưa huấn luyện vì số lớp đạt tối thiểu 80 mẫu trên dữ liệu dự kiến chỉ là 3 ở mỗi nhánh.
