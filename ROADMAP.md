# ROADMAP.md — Lộ Trình Triển Khai Dự Án

**Thời gian tổng thể:** 03/12/2026 – 05/01/2027 (~4,5 tuần)  
**Người phụ trách:** Cá nhân (chủ đồ án)  
**Kỷ luật bắt buộc:** Hoàn thiện sản phẩm + kiểm thử xong mới viết báo cáo Word.

---

## Giai đoạn 1: Thiết lập Môi trường & Dữ liệu (03/12 – 08/12/2026)
- **Đầu vào:** Đặc tả trong `PROJECT.md`, 3 nguồn dataset công khai (Kaggle, HuggingFace).
- **Việc cần làm:**
  - Khởi tạo môi trường ảo Python, cài đặt thư viện trong `requirements.txt` và kết nối GitHub.
  - Tải 3 bộ dữ liệu gốc vào `02_du_lieu/01_goc/`.
  - Viết notebook EDA trong `04_thu_nghiem/` để kiểm tra phân bố lớp, giá trị thiếu, số dòng trùng lặp (đặc biệt trên bộ Tabular).
  - Viết script tiền xử lý & chia tập `70/15/15 (Stratified)` lưu vào `02_du_lieu/02_da_xu_ly/` (đảm bảo khử trùng lặp trước khi chia trên bộ Tabular).
- **Sản phẩm đầu ra:**
  - Dữ liệu sạch `train/val/test` cho cả 3 bộ trong `02_du_lieu/02_da_xu_ly/`.
  - Mã nguồn tiền xử lý trong `01_ma_nguon/Code/`.
- **Tiêu chí nghiệm thu:**
  - Cả 3 dataset đều chia đủ 3 tập `train/val/test`, không rò rỉ dữ liệu giữa các tập, không lỗi encoding.

---

## Giai đoạn 2: Huấn luyện & Đánh giá 15 Tổ hợp Mô hình (09/12 – 17/12/2026)
- **Đầu vào:** Các tập `train/val/test` trong `02_du_lieu/02_da_xu_ly/`.
- **Việc cần làm:**
  - Xây dựng pipeline huấn luyện trong `01_ma_nguon/Code/` cho 5 mô hình (`ComplementNB/MultinomialNB`, `Logistic Regression`, `LinearSVC + Calibrated`, `Random Forest`, `XGBoost`) + `DummyClassifier` mốc đáy trên từng dataset (tổng 15 tổ hợp chính).
  - Tinh chỉnh siêu tham số nhẹ trên tập `Validation` (chọn theo `Macro F1-score`).
  - Đánh giá trên tập `Test`: tính `Macro F1`, `Accuracy`, `Weighted F1`, `Inference Time`, vẽ `Confusion Matrix` và biểu đồ so sánh.
  - Lưu 15 model + `TF-IDF vectorizer` + `LabelEncoder` + `metadata` vào `03_mo_hinh/`.
  - Xuất bảng điểm tổng hợp và biểu đồ vào `09_ket_qua/`, ghi log vào `08_nhat_ky_chuong_trinh/`.
- **Sản phẩm đầu ra:**
  - Đủ 15 bộ model đã đóng gói trong `03_mo_hinh/`.
  - Bảng so sánh CSV/JSON và hình ảnh biểu đồ trong `09_ket_qua/`.
- **Tiêu chí nghiệm thu:**
  - Tất cả 15 tổ hợp train thành công, không lỗi nạp lại file model, các chỉ số cao hơn rõ rệt so với `DummyClassifier`, bảng tổng hợp khớp 100% với file model.

---

## Giai đoạn 3: Xây dựng Bộ Ánh Xạ & App Demo Streamlit Offline (18/12 – 25/12/2026)
- **Đầu vào:** 15 model trong `03_mo_hinh/`, kết quả thực nghiệm trong `09_ket_qua/`.
- **Việc cần làm:**
  - Xây dựng module xử lý câu hỏi & trả lời theo mẫu (rule-based + từ điển ánh xạ triệu chứng Việt–Anh + thông tin khuyến cáo y tế) trong `01_ma_nguon/Code/` để Chatbot hoạt động **100% offline**.
  - Xây dựng giao diện **Streamlit** với 3 Tab:
    1. *Chatbot Tư Vấn Bệnh* (chọn dataset/model, câu hỏi mẫu, lưu lịch sử chat `JSON` vào `02_du_lieu/03_du_lieu_app/`).
    2. *So sánh Thực nghiệm 15 tổ hợp* (nạp bảng/biểu đồ từ `09_ket_qua/`).
    3. *Kiểm thử nhanh & Xuất kết quả* (nhập/upload CSV mẫu, xuất `CSV` và `JSON`).
- **Sản phẩm đầu ra:**
  - Ứng dụng Streamlit hoàn chỉnh trong `01_ma_nguon/Code/`, dữ liệu mẫu trong `02_du_lieu/03_du_lieu_app/`.
- **Tiêu chí nghiệm thu:**
  - App khởi động nhanh, chạy **100% offline**, **chỉ nạp model sẵn** (không train lại), demo mượt cả 3 tab, lưu lịch sử `JSON` và xuất file `CSV/JSON` thành công.

---

## Giai đoạn 4: Kiểm thử Toàn diện & Đóng băng Sản phẩm (26/12 – 29/12/2026)
- **Đầu vào:** Toàn bộ mã nguồn trong `01_ma_nguon/Code/`, model trong `03_mo_hinh/`, app Streamlit.
- **Việc cần làm:**
  - Viết và chạy bộ kiểm thử tự động (`pytest`) trong `01_ma_nguon/Code/kiem_thu/` cho: tiền xử lý, chống rò rỉ dữ liệu, nạp 15 model, luồng dự đoán ML và bộ trả lời Chatbot.
  - Kiểm thử thủ công toàn bộ kịch bản demo bảo vệ (câu hỏi mẫu, chuyển đổi qua lại 3 dataset × 5 model, tải CSV, xuất CSV/JSON).
  - Chụp ảnh màn hình giao diện và lưu kết quả kiểm thử vào `09_ket_qua/` / `05_bao_cao/03_hinh_anh/`.
- **Sản phẩm đầu ra:**
  - Bộ test trong `01_ma_nguon/Code/kiem_thu/` pass 100%, ghi chép nhật ký kiểm thử trong `07_nhat_ky/`.
- **Tiêu chí nghiệm thu:**
  - Không còn lỗi nghiêm trọng; sẵn sàng demo offline trực tiếp bất cứ lúc nào.

---

## Giai đoạn 5: Viết Báo cáo Word, Slide & Chuẩn bị Bảo vệ (30/12/2026 – 05/01/2027)
- **Đầu vào:** Sản phẩm hoàn chỉnh, số liệu thực nghiệm trong `09_ket_qua/`, ảnh chụp giao diện trong `05_bao_cao/03_hinh_anh/`, nhật ký trong `07_nhat_ky/`.
- **Việc cần làm:**
  - Viết báo cáo Word hoàn chỉnh trong `05_bao_cao/` (`01_ban_nhap/` và `02_hoan_chinh/`, bám sát số liệu thực tế từ `09_ket_qua/`, không bịa số liệu).
  - Thiết kế slide thuyết trình bảo vệ trong `05_bao_cao/`.
  - Tổng rà soát repo GitHub, `README.md`, dọn dẹp file thừa trước ngày nộp `05/01/2027`.
- **Sản phẩm đầu ra:**
  - Báo cáo Word + Slide bảo vệ trong `05_bao_cao/`, repository GitHub sạch sẽ.
- **Tiêu chí nghiệm thu:**
  - Số liệu trong báo cáo khớp 100% với `09_ket_qua/`, chạy thử demo trên máy mượt mà trước giờ bảo vệ.
