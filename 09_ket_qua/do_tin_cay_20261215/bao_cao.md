# Kiểm tra độ tin cậy chatbot offline — 15/12/2026

Điểm cảnh báo của nhánh bảng hiện được tính sau xếp hạng lại. Hội thoại dừng với trạng thái `insufficient_evidence` khi đã hết lượt hỏi mà vẫn thiếu bằng chứng. Web Local đã hiển thị đúng 450 nhãn và 136.007 mẫu cho nhánh C. Phép đo dưới đây chưa đủ cơ sở để tăng độ phủ trả lời hay triển khai ngưỡng và bộ hiệu chỉnh mới.

## Phiên bản và dữ liệu

| Bundle triển khai | Nhãn | Train | Validation | Test | Số mẫu Train nhỏ nhất–lớn nhất theo nhãn |
|---|---:|---:|---:|---:|---:|
| Symptom2Disease | 24 | 1.183 | 164 | 174 | 29–66 |
| Symptom-to-Diagnosis | 22 | 1.046 | 158 | 148 | 33–55 |
| Disease Symptom Extensive | 450 | 95.205 | 20.401 | 20.401 | 2–836 |

- Cả 15 bundle chính thức cùng run `run_20261213_130729`. Tập Train chính thức của Symptom2Disease khôi phục khi đọc bản sao trước thử nghiệm bốn nhãn, có split ID khớp bundle. Bản làm việc có 1.199 mẫu Train và hậu tố `_four_20261214`. Bundle ở `03_mo_hinh/runs/` là ứng viên. Metadata công bố số mẫu cùng run và split với bundle. Bảng chuẩn có 377 cột, trong đó 310 cột có mẫu dương trong Train.
- Kiểm tra cặp Train/Validation, Train/Test và Validation/Test cho cả ba bộ cho kết quả giao nhau chính xác bằng 0 sau chuẩn hóa văn bản hoặc hash vector. Không phát hiện khóa có nhãn mâu thuẫn trong split. Kiểm tra TF-IDF ký tự 3–5 với ngưỡng 0,85 không phát hiện cặp gần trùng giữa các split văn bản. Train làm việc của hai nhánh có 0 câu trùng chính xác với ViMedical external. Hai tài nguyên dịch và nhúng văn bản cục bộ vắng mặt trên máy chạy. Rà soát tương đương ngữ nghĩa qua dịch/diễn đạt lại và xác nhận nguồn cùng ca chưa hoàn tất. Kết quả khử trùng lặp dựa trên ký tự không đủ để loại trừ hai dạng này.
- Với dữ liệu bảng, sàng lọc Jaccard từ 0,90 trên 600 vector truy vấn mỗi cặp split tìm được 32 cặp Train/Validation, 48 cặp Train/Test và 5 cặp Validation/Test. Có một cặp Train/Test khác nhãn. Đây là ứng viên cần duyệt, vì hai ca thực sự khác nhau cũng có thể có vector gần giống.
- Nguồn điểm API dùng `score_details` với điểm cao nhất gốc, điểm cao nhất cuối và các bước áp dụng. Nhánh C có bundle chat phụ gắn với khóa model, split và schema. Tổ hợp đủ điều kiện dùng prior Train, ưu tiên chuyên khoa/phủ định rồi có thể xếp hạng lại. Ensemble dùng trọng số đã lưu, trả danh sách model thực sự góp điểm và có thể suy biến thành một model. Ngưỡng cảnh báo/chặn và ngưỡng hỏi hiện tại vẫn là heuristic. Chỉ Symptom2Disease/SVC có cổng OOD theo metadata của bundle. [Dữ liệu kiểm toán](du_lieu.json) · [Phạm vi bundle](pham_vi_bundle.json)

## Hiệu chỉnh offline trên Test nội bộ

Đo đủ 15 bundle và ba cấu hình ensemble. Với mỗi tổ hợp, một nửa Validation theo seed 1215 fit temperature, nửa kia kiểm tra Log Loss/ECE và chọn phương án phủ ít nhất 60%. Sau đó đánh giá Test. Validation gốc từng dùng chọn cấu hình classifier và trọng số ensemble, vì vậy các phép thử này cần Validation độc lập hơn trước khi triển khai. Bảng dưới là hai mốc cần xác minh.

| Tổ hợp | Test n | Top-1 gốc, CI 95% Wilson | Điểm trung bình gốc | Log Loss gốc → thử | Brier đa lớp gốc → thử | ECE gốc → thử |
|---|---:|---:|---:|---:|---:|---:|
| Symptom2Disease / LR | 174 | 96,55% (92,68–98,41%) | 70,77% | 0,3847 → 0,0935 | 0,1438 → 0,0514 | 0,2612 → 0,0209 |
| Symptom-to-Diagnosis / SVC | 148 | 90,54% (84,75–94,28%) | 70,17% | 0,5182 → 0,3498 | 0,1973 → 0,1435 | 0,2176 → 0,0374 |

Temperature giữ thứ tự xếp hạng. Trên đầu vào nội bộ, chính sách ứng viên của A/LR trả trực tiếp 158/174, đúng 156/158. B/SVC trả 112/148, đúng 110/112. Đây là các vector/văn bản của Test nội bộ. Không có ước lượng tỷ lệ từ chối đúng OOD cho các chính sách này. Nhánh C/NB trên mặt nạ 2–4 cột có kết quả sau đây, mỗi hàng là 600 ca Test gốc khác nhau trong hàng. Cùng 600 ca được dùng xuyên các hàng, vì vậy không cộng thành 1.800 quan sát độc lập.

| Cột được giữ | Classifier Top-1 | Sau prior và chuyên khoa | Điểm cuối sau rerank | Top-3 gốc → cuối | ECE gốc → cuối |
|---|---:|---:|---:|---:|---:|
| 2 | 43,2% | 43,5% | 43,5% | 74,0% → 74,0% | 0,033 → 0,038 |
| 3 | 70,0% | 68,8% | 68,8% | 92,2% → 91,8% | 0,021 → 0,024 |
| 4 | 83,5% | 83,5% | 82,5% | 96,0% → 95,8% | 0,021 → 0,025 |

Giữ nguyên model gốc và thứ tự xếp hạng triển khai do tín hiệu giữa các mức thưa không nhất quán và chưa có bộ Việt ngữ đủ mạnh để chọn. Trên 600 ca giữ bốn cột, cấu hình hiện tại trả 422 ca. Trên bộ QA Việt ngữ mới, nhánh C mặc định trả trực tiếp 0/6 ca có nhãn ở lượt cuối. Hai kết quả đo hai loại đầu vào khác nhau. Ví dụ thay đổi Top-1 trên từng nhãn khi dùng pipeline bốn cột gồm tăng một ca viêm bàng quang và một ca cảm lạnh, giảm ba ca hen, ba ca viêm túi thừa và hai ca viêm phổi. JSON lưu danh sách đầy đủ, số mẫu từng bin, khoảng tin cậy và các ứng viên ngưỡng. [Số liệu hiệu chỉnh](calibration.json) · [Biểu đồ reliability](reliability.png)

## QA Việt ngữ và hồi quy

Các bộ 50, 200 và V2/V3 đã được dùng trong phát triển, nên chỉ được dùng làm bằng chứng hồi quy.

Bộ mới 30 tình huống hư cấu, 37 lượt nhập được viết sẵn trước đánh giá. Nhãn là QA kỹ thuật chưa có chuyên gia y tế duyệt. Phần giao nhau kiểm tra đối với hai bộ văn bản, ViMedical external và hai bộ phát triển không phát hiện trùng chính xác hoặc cosine từ 0,85. Mỗi ca ghi ánh xạ Việt–Anh, cột hỗ trợ và cột có 0 mẫu dương, lý do từ chối, câu hỏi, nhãn chấp nhận được và trạng thái ở mỗi lượt. Các lượt theo kịch bản cố định, người dùng giả lập không nhận nhãn để sinh câu trả lời. Ca C03 có tên nhãn kỳ vọng không khớp chính xác lớp trong encoder, lưu nguyên để thẩm định và loại khỏi phép tính score calibration.

| Mặc định | QA đạt lượt đầu → cuối | Top-1 / Top-3 cuối trên ca có nhãn | Trả đúng/trả trực tiếp | Không ánh xạ trên ca có nhãn |
|---|---:|---:|---:|---:|
| A / SVC | 5/10 → 6/10 | 2/5 · 3/5 | 1/1 | 1 |
| B / LR | 2/10 → 2/10 | 0/7 · 4/7 | 0/0 | 2 |
| C / NB | 3/10 → 4/10 | 1/6 · 2/6 | 0/0 | 2 |

So với chạy lại mã `c494816` cùng bundle, QA đạt ở lượt cuối 11/30 → 12/30. Ca thay đổi là C04, dừng đúng do thiếu bằng chứng. Hai ca ngoài phạm vi không nhận dự đoán trực tiếp. A06 kích hoạt cổng chuyên khoa, B06 dừng vì chưa ánh xạ được; không tính B06 là phát hiện OOD có bằng chứng. Lỗi còn thấy gồm gõ sai “tiễu buốt”, diễn đạt gián tiếp về giãn tĩnh mạch/chốc lở, mất cột đau mắt hoặc đau ngón chân, và viêm phổi đứng sau các nhãn hô hấp khác. Tập có nhãn đơn và chấm điểm được ở lượt cuối chỉ gồm 4/5/2 ca A/B/C, nên các chỉ số calibration chatbot trên QA chỉ dùng chẩn đoán kỹ thuật. [Chi tiết 15 tổ hợp và ensemble qua API](qa_api.json)

Đo lại bộ 50 câu phát triển phủ ba nhánh qua HTTP và ASGI. Do một số câu chạy trên nhiều bộ, có 37/34/25 lượt tương ứng A/B/C. So với mã gốc, không có lượt nào đổi kết quả đạt theo tiêu chí trả trực tiếp; A đúng 15/18 ca đã trả, B 18/20 và C 1/2. Xếp hạng Top-1 trên ca có nhãn lần lượt 30/35, 23/32 và 4/23.

Trên tập OOD tiếng Anh hiện có, A/SVC chặn 18/29 ca calibration và 8/14 ca test. Sáu ca Test còn lại chuyển sang hỏi thêm; không ca nào được trả trực tiếp. Trong tám ca Test bị từ chối, bảy kích hoạt cổng chuyên khoa và một chưa có ánh xạ. Trên 174 ca trong phạm vi của A, chatbot trả trực tiếp 126 (đúng 125), hỏi 40, thiếu ánh xạ 8. Các nhóm và số lượng giữ nguyên khi chạy lại mã gốc.

| Nhánh C, tập phát triển 200 câu | Mã gốc `c494816` | Sau cập nhật |
|---|---:|---:|
| Một lượt, đúng chung gồm ca chặn | 22/200 | 22/200 |
| Một lượt, chặn ca không có triệu chứng | 20/20 | 20/20 |
| Đa lượt giả lập từ nhãn và hồ sơ Train, đúng chung | 94/200 | 42/200 |
| Đa lượt, đúng trong các ca thực sự trả trực tiếp | 74/169 (43,8%) | 22/29 (75,9%) |
| Đa lượt, độ phủ trả trực tiếp trên 180 ca có nhãn | 169/180 (93,9%) | 29/180 (16,1%) |
| Đa lượt, dừng vì thiếu bằng chứng trên ca có nhãn | 0/180 | 140/180 |

Độ phủ đa lượt giảm rõ. Số lần trả sai trực tiếp giảm từ 95 xuống 7 trong mô phỏng. Chênh lệch phản ánh việc dừng khi hết lượt hỏi mà vẫn thiếu bằng chứng cùng với cơ chế bỏ câu hỏi lặp. Mốc 65/200 trong nhật ký cũ thuộc phiên bản trước `c494816` và cũng là mô phỏng theo hồ sơ Train. [So sánh mã gốc và mã hiện tại](hoi_quy_benchmark.json) · [HTTP 50](http_50_sau.json) · [HTTP 200](http_200_sau.json) · [HTTP 200 đa lượt mô phỏng](http_200multi_sau.json)

## Lệnh tái lập

Trong thư mục gốc chạy `01_ma_nguon/Code/.venv/Scripts/python.exe -m pytest 01_ma_nguon/Code/kiem_thu/ -q --tb=short`. Kết quả đầy đủ **252 passed**, gồm ca huấn luyện thật từng bị bỏ qua trong lượt kiểm trước. Các JSON V2/V3 đang có sửa đổi được sao lưu và khôi phục nguyên trạng sau pytest.

Trong `01_ma_nguon/Code`, chạy lần lượt:

```powershell
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
.\.venv\Scripts\python.exe -m danh_gia.kiem_toan_do_tin_cay
.\.venv\Scripts\python.exe -m danh_gia.nghiem_thu_do_tin_cay
.\.venv\Scripts\python.exe -m danh_gia.nghiem_thu_do_tin_cay --regression-only
```

Từ thư mục gốc, chạy `01_ma_nguon/Code/.venv/Scripts/python.exe 04_thu_nghiem/kiem_thu_http_nhanh_c.py <50|200|200multi> sau naive_bayes --output-dir 09_ket_qua/do_tin_cay_20261215`. Kiểm tra trên trình duyệt với Web Local loopback xác nhận bộ chọn 450 bệnh, 136.007 mẫu, tối đa ba câu hỏi trong lượt và thông báo thiếu cơ sở sau lượt thứ ba. Streamlit AppTest xác nhận phạm vi 450 nhãn và 136.007 mẫu. Kiểm tra cú pháp JS bằng `node --check 01_ma_nguon/Code/web_local/static/app.js`.
