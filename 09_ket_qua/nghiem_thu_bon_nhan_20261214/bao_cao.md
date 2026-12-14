# Nghiệm thu bổ sung bốn nhãn — 14/12/2026

Bản chính thức tại commit `3fa14ba` đo lại đạt **45/50 (90,0%)**, cao hơn mốc 44/50 được nêu trong yêu cầu. Bộ mới `run_20261214_073019` cũng đạt **45/50**, giữ đúng cả 45 câu của lần chạy trước. Vì điểm Web Local chưa tăng, bản LinearSVC mới được lưu trong `03_mo_hinh/runs/run_20261214_073019/` để đối chiếu. Phép đo riêng với bundle chính thức và từ điển đã cập nhật cũng giữ đúng 45 câu.

## Web Local

Cả ba lượt đo đều dùng `POST /api/chat` qua Uvicorn trên loopback, `dataset_key="symptom2disease"`, `model_key="linear_svc"` và `use_ensemble=false`. Mỗi câu dùng một phiên mới và toàn bộ lượt chạy dùng đúng file `bo_50_cau_hoi_kiem_thu_he_thong.md`. Ba file JSON trong thư mục này lưu từng phản hồi và SHA-256 của bundle.

| Chỉ số | Mốc nêu trong yêu cầu | Chính thức trước sửa | Bundle mới |
| --- | ---: | ---: | ---: |
| Tổng đúng | 44/50 (88,0%) | 45/50 (90,0%) | 45/50 (90,0%) |
| Tổng sai | 6/50 (12,0%) | 5/50 (10,0%) | 5/50 (10,0%) |
| Dễ | — | 14/15 | 14/15 |
| Trung bình | — | 17/20 | 17/20 |
| Khó | — | 14/15 | 14/15 |
| Trong phạm vi Top-1 | 39/45 (86,7%) | 40/45 (88,9%) | 40/45 (88,9%) |
| Trong phạm vi Top-3 | 44/45 (97,8%) | 44/45 (97,8%) | 44/45 (97,8%) |
| Chặn ngoài phạm vi / không triệu chứng | 5/5 (100%) | 5/5 (100%) | 5/5 (100%) |

| Câu | Nhãn kỳ vọng | Top-1 trước và sau | Top-3 sau |
| --- | --- | --- | --- |
| #04 | Common Cold | allergy | Có |
| #17 | Fungal infection | Psoriasis | Có |
| #23 | drug reaction | peptic ulcer disease | Thiếu |
| #27 | Typhoid | peptic ulcer disease | Có |
| #30 | Common Cold | Common Cold | Có |
| #43 | Fungal infection | Psoriasis | Có |

So với lượt chạy lại trước khi sửa, số ca Sai → Đúng và Đúng → Sai đều bằng **0**. #30 đã đúng ở lượt chạy trước khi sửa.

## Dữ liệu và huấn luyện

| Nhãn | Train cũ | Bổ sung | Train mới |
| --- | ---: | ---: | ---: |
| Common Cold | 45 | 2 | 47 |
| Fungal infection | 55 | 8 | 63 |
| drug reaction | 39 | 3 | 42 |
| Typhoid | 57 | 3 | 60 |

Giữ đủ 24 nhãn, 20 nhãn còn lại giữ nguyên số mẫu và trần vẫn là 66. Bản gốc WikiDoc được tải theo revision `2b4a6c47feeea572a3f8a8d68ff4dce93feb8bee` vào `02_du_lieu/01_goc/`. Số mẫu qua duyệt theo nguồn gồm 10 từ [ChatDoctor](https://huggingface.co/datasets/lavita/ChatDoctor-HealthCareMagic-100k), 3 từ [WikiDoc Patient Information](https://huggingface.co/datasets/medalpaca/medical_meadow_wikidoc_patient_information), 2 từ [dux-tecblic](https://huggingface.co/datasets/dux-tecblic/symptom-disease-dataset) và 1 từ [prognosis](https://huggingface.co/datasets/prognosis/symptoms_disease_v1).

Mẫu bổ sung và vị trí trong dữ liệu nguồn được lưu trong `02_du_lieu/02_da_xu_ly/nhom_text/symptom2disease/bo_sung_bon_nhan_20261214.csv`. Bản sao `train.csv` và manifest trước sửa nằm trong `backup_truoc_bon_nhan_20261214/` cạnh tập train. Giữ nguyên byte của các tập validation, test nội bộ, ViMedical external test, bộ OOD và tài liệu 50 câu. Bộ 50 câu chỉ đi qua bộ đối chiếu trùng lặp và bước kiểm thử HTTP. Bộ lọc chuẩn hóa văn bản, kiểm tra trùng chính xác, cosine TF-IDF ký tự 3–5 và độ phủ trigram. `du_lieu.json` lưu SHA-256 cùng `leakage_overlap_rows = 0` theo các phép kiểm đó. Kiểm tra chuỗi ký tự có giới hạn với câu diễn đạt tương đương ở hai ngôn ngữ.

Trainer chạy `--dataset symptom2disease` và xuất đủ 5 bundle, các nhánh còn lại dùng bundle đã có. TF-IDF và LabelEncoder được fit từ train. LinearSVC chọn siêu tham số trên validation của nhánh, và dùng lại `ood_scope_threshold=2` từ bundle chính thức. Các cụm mới trong từ điển giữ vị trí da, thời điểm phơi nhiễm thuốc và tính kéo dài của cơn sốt.

## Đánh giá nội bộ và OOD độc lập

Macro-F1 LinearSVC tăng từ **0,9716 lên 0,9775** trên validation và từ **0,9730 lên 0,9832** trên test nội bộ. Recall `Fungal infection` tăng từ **6/7 lên 7/7**. Các lớp `Common Cold`, `drug reaction`, `Typhoid`, `allergy`, `Psoriasis` và `peptic ulcer disease` giữ nguyên recall 100% trong test này. Các số liệu là kết quả phân loại trong `09_ket_qua/ket_qua_15_to_hop.csv` và thư mục run.

Với cùng từ điển đã cập nhật và cùng ngưỡng, cả hai bundle đều chặn **8/14** ca trong tập OOD độc lập và từ chối **8/174** ca trong tập test nội bộ đi qua tầng trả lời. Kết quả chi tiết của phép đối chiếu được lưu trong `ood_doc_lap.json`.

Toàn bộ `01_ma_nguon/Code/kiem_thu/` đạt **212/212**. Xem `pytest.xml` và `kiem_tra_doi_chieu.json` để đối chiếu kiểm thử, SHA-256 và danh sách regression.
