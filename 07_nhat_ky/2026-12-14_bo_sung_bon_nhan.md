# 14/12/2026 — Bổ sung dữ liệu cho bốn nhãn

- Duyệt bốn nguồn Hugging Face và thêm 16 mẫu vào train của `symptom2disease`. Kiểm tra lại SHA-256 của 15 tệp đánh giá và đối chiếu đã đăng ký.
- Huấn luyện năm mô hình của nhánh trong `run_20261214_073019`. Macro-F1 LinearSVC trên test nội bộ tăng từ 0,9730 lên 0,9832.
- Web Local giữ 45/50 và chặn OOD 5/5 qua cả bundle chính thức và bundle mới. Chưa có câu Sai → Đúng. Bundle thử nghiệm nằm trong `03_mo_hinh/runs/`.
- Pytest đạt 212/212. Xem [báo cáo nghiệm thu](../09_ket_qua/nghiem_thu_bon_nhan_20261214/bao_cao.md).
