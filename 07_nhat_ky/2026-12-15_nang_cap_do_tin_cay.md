# 15/12/2026 — Nâng cấp độ tin cậy chatbot

- Đọc quy ước, lộ trình, diff và nhật ký bàn giao. Xác minh 15 bundle chính thức, 450 lớp bảng, 67 cột không có mẫu dương trong Train và phiên bản Train ứng viên lệch bundle triển khai.
- Sửa cảnh báo theo điểm cuối, trả nguồn điểm trong API, đồng bộ phạm vi mô hình trên Web Local và Streamlit. Dừng chốt khi hết lượt mà thiếu bằng chứng, ghi nhớ câu hỏi đã phát để tránh lặp.
- Đo các ứng viên temperature và ngưỡng trên Validation; giữ bundle, prior, rerank và ngưỡng đang triển khai. Bộ QA Việt ngữ có 30 tình huống mới với lượt trả lời viết trước, chưa duyệt lâm sàng.
- Tập phát triển một lượt giữ nguyên hai nhánh văn bản và 22/200 ở nhánh bảng, gồm 20/20 ca chặn. Mô phỏng đa lượt trên nhánh bảng giảm số ca trả trực tiếp sai từ 95 xuống 7, đồng thời độ phủ trả trực tiếp giảm từ 169/180 xuống 29/180. Chưa có bằng chứng tăng Top-1 thực tế.
- Chạy toàn bộ pytest với 252 bài đạt, gồm ca huấn luyện thật. Kiểm tra bổ sung 7 test API và điểm, kiểm tra cú pháp JavaScript, chạy HTTP loopback và thao tác trực tiếp trên Web Local.
- [Báo cáo, lệnh tái lập và số liệu](../09_ket_qua/do_tin_cay_20261215/bao_cao.md)
