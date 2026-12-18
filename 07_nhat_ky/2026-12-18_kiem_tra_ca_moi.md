# 18/12/2026 — Kiểm tra Ca mới và lựa chọn Có/Không

- Web Local tự bỏ lựa chọn Có hoặc Không trước đó trong cùng câu hỏi khi người dùng chọn đáp án còn lại. Các lựa chọn ở câu hỏi khác vẫn dùng được.
- Ca mới đặt lại ngữ cảnh, xóa nội dung nháp và khóa các nút gợi ý của ca trước. Lịch sử vẫn hiển thị để xem lại.
- Kiểm tra trên trình duyệt localhost với lịch sử thử riêng. Chọn Có rồi Không ở câu 1 và Có ở câu 2 để xác nhận ô nhập có đúng hai đáp án. Bấm Ca mới và xác nhận ô nhập trống, hồ sơ quay về Chưa bắt đầu, lịch sử vẫn hiện và các nút cũ đã khóa. Kiểm tra cú pháp JavaScript và chạy hai bộ pytest FastAPI và hội thoại bảng, 9 bài đạt.
