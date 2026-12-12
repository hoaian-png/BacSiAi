# 2026-12-11 — Huấn luyện lại 10 mô hình văn bản

- Đã huấn luyện 5 mô hình cho mỗi nhánh từ train đã bổ sung. Hai lượt chạy là run_20261211_185320 và run_20261211_185435, đối chiếu run_20261211_123742 trước bổ sung.
- Dấu vân tay các tệp validation, test và ViMedical giữ nguyên. Đã tái tạo Macro-F1 và ma trận nhầm lẫn nội bộ từ các bundle, khớp với dữ liệu kết quả đã lưu. Ba kiểm thử chống rò rỉ split đã đạt.
- Test nội bộ có 5 tổ hợp tăng và 5 giảm Macro-F1. ViMedical có 8 tăng và 2 giảm khi đánh giá các nhãn được hỗ trợ qua cùng luồng offline. Bảng theo từng bệnh, cặp nhầm có hướng và dự đoán theo ID nằm trong 09_ket_qua/doi_chieu_bo_sung_van_ban_20261211/.
- Hai lượt mới lưu ở thư mục runs và chưa thay thế mô hình ứng dụng đang nạp.
