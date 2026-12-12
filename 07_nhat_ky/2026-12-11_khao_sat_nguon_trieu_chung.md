# 2026-12-11 — Khảo sát nguồn bổ sung mô tả triệu chứng
- Đối chiếu theo cặp Disease/Question với PB3002/ViMedical_Disease bản gốc. Cả 680/680 câu test ngoài khớp. CSV test có 580 câu in_scope (29 nhóm) và 100 câu out_of_scope (5 nhóm). Loại nguồn ViMedical/Kalapa và các bản dẫn xuất khỏi ứng viên train.
- Quét split train gốc của tarudesu/ViHealthQA (7.009 dòng), tmnam20/ViMedAQA disease (14.121) và drug (8.802). Cả ba có 0 câu hỏi trùng toàn văn sau chuẩn hóa với test ngoài. Đây là kết quả đối chiếu chính xác, chưa xác minh gần trùng hay nguồn bài viết của từng dòng.
- Chưa nhập dữ liệu vào train. Kết quả quét từ khóa chỉ dùng tìm ứng viên để duyệt nhãn và nguồn.
