# 50 câu hỏi mẫu kiểm thử ba bộ dữ liệu

Bộ câu hỏi dành cho Web Local và Streamlit, gồm ca phân loại chung, ca dành cho nhánh bảng và ca kiểm tra từ chối. Nhãn trong bảng là kỳ vọng QA lấy từ các bộ kiểm thử của dự án.

| Mã | Dataset key | Số câu chấm nhãn | Số nhãn được lấy mẫu |
|---|---|---:|---:|
| A | `symptom2disease` | 35 | 24/24 |
| B | `symptom_to_diagnosis` | 32 | 22/22 |
| C | `disease_symptom_extensive` | 23 | 21/450 |

### Cách chạy và chấm

- Dùng cột **Câu hỏi** làm đầu vào. Trên Web Local, gửi từng câu qua `POST /api/chat`, tạo `session_id` riêng, chọn `dataset_key` và `model_key` rồi đặt `use_ensemble=false` khi đối chiếu từng mô hình.
- Với câu có nhãn, chỉ chấm Top-1 và Top-3 cho dataset có mã trong cột **Phạm vi chấm**. Dùng tên nhãn tiếng Anh từ phản hồi. Dòng có nhiều cách viết nhãn ghi rõ theo mã dataset.
- Nếu dataset thiếu nhãn tương ứng, ghi riêng phản hồi chặn hoặc cảnh báo ngoài phạm vi. Trường hợp bệnh có nhãn gần nghĩa hoặc khác mức chi tiết ở một dataset được để ngoài phép chấm khớp nhãn chính xác.
- Câu 49 và 50 dùng để kiểm tra từ chối vì thiếu triệu chứng hiện tại. Câu 48 dùng để quan sát ngoài phạm vi ở A và B. Câu này thiếu nhãn QA cụ thể cho C.
- **Gốc #xx** dẫn tới bộ 50 câu cũ. **VM-xxxx** là ID trong `vimedical_external_test.csv`. Bộ tổng hợp dùng cho kiểm thử hồi quy và giữ các câu ViMedical trong phạm vi đánh giá.

## Ca phân loại từ bộ 50 câu gốc

| # | Câu hỏi | Nhãn QA kỳ vọng | Phạm vi chấm | Nguồn |
|---:|---|---|---|---|
| 01 | Tôi bị sốt cao đột ngột, đau đầu dữ dội, đau nhức hốc mắt, đau mỏi cơ khớp và nổi phát ban đỏ trên da. | `Dengue` (A) / `dengue` (B) | A, B | Gốc #01 |
| 02 | Mấy hôm nay tôi đi tiểu buốt, tiểu rắt liên tục, nước tiểu đục và đau tức vùng bụng dưới. | `urinary tract infection` | A, B, C | Gốc #02 |
| 03 | Tôi thường xuyên bị ợ nóng, ợ chua, cảm giác trào ngược axit lên cổ họng và đau rát vùng thượng vị sau khi ăn. | `gastroesophageal reflux disease` | A, B | Gốc #03 |
| 04 | Tôi bị hắt hơi liên tục, sổ mũi, nghẹt mũi, đau rát cổ họng và hơi mệt mỏi. | `Common Cold` (A) / `common cold` (B) / `common cold` (C) | A, B, C | Gốc #04 |
| 05 | Cơ thể tôi nổi nhiều mụn nước nhỏ gây ngứa khắp lưng và mặt, kèm theo sốt nhẹ và mệt mỏi. | `Chicken pox` (A) / `chicken pox` (B) | A, B | Gốc #05 |
| 06 | Da và lòng trắng mắt tôi bị vàng rõ rệt, người mệt mỏi, chán ăn, buồn nôn và nước tiểu sẫm màu. | `Jaundice` (A) / `jaundice` (B) | A, B | Gốc #06 |
| 07 | Tôi bị sốt cao từng cơn kèm ớn lạnh run người, sau đó đổ mồ hôi đầm đìa, đau đầu và buồn nôn. | `Malaria` (A) / `malaria` (B) | A, B | Gốc #07 |
| 08 | Tôi bị đau nửa đầu dữ dội giật theo nhịp mạch, kèm buồn nôn, mờ mắt và rất sợ ánh sáng mạnh. | `Migraine` (A) / `migraine` (B) | A, B | Gốc #08 |
| 09 | Tôi bị sốt cao, ớn lạnh, ho nhiều có đờm đặc, đau tức ngực khi thở và cảm thấy khó thở. | `Pneumonia` (A) / `pneumonia` (B) / `pneumonia` (C) | A, B, C | Gốc #09 |
| 10 | Gần đây tôi rất hay khát nước, đi tiểu nhiều lần cả ban đêm, ăn nhiều nhưng vẫn sụt cân nhanh và mờ mắt. | `diabetes` | A, B | Gốc #10 |
| 11 | Da mặt và lưng tôi nổi rất nhiều mụn trứng cá, mụn đầu đen và mụn bọc sưng đỏ có mủ. | `Acne` (A) / `acne` (C) | A, C | Gốc #11 |
| 12 | Hai khớp gối và khớp cổ tay tôi bị sưng đỏ, đau nhức, cứng khớp vào buổi sáng và rất khó cử động. | `Arthritis` (A) / `arthritis` (B) | A, B | Gốc #12 |
| 13 | Tôi thường xuyên lên cơn khó thở về đêm, thở khò khè thành tiếng, nặng tức ngực và ho khan kéo dài. | `Bronchial Asthma` (A) / `bronchial asthma` (B) | A, B | Gốc #13 |
| 14 | Trên da khuỷu tay và đầu gối xuất hiện nhiều mảng đỏ dày, bong tróc vẩy trắng bạc và rất ngứa. | `Psoriasis` (A) / `psoriasis` (B) / `psoriasis` (C) | A, B, C | Gốc #14 |
| 15 | Tôi bị đau nhức vùng cổ vai gáy kéo dài, cứng cổ khi xoay đầu, kèm tê bì lan xuống cánh tay và chóng mặt. | `Cervical spondylosis` (A) / `cervical spondylosis` (B) | A, B | Gốc #15 |
| 16 | Tôi bị táo bón kéo dài, mỗi lần đi đại tiện thấy đau rát hậu môn, có máu tươi dính giấy và cảm giác có búi thịt lồi ra. | `Dimorphic Hemorrhoids` | A | Gốc #16 |
| 17 | Vùng da ở bẹn và kẽ chân bị nổi mảng đỏ hình tròn có viền, rất ngứa ngáy và bong tróc da. | `Fungal infection` (A) / `fungal infection` (B) | A, B | Gốc #17 |
| 18 | Gần đây tôi hay bị đau đầu vùng chẩm, chóng mặt, xây xẩm mặt mày, hồi hộp tức ngực và khó tập trung. | `Hypertension` (A) / `hypertension` (B) | A, B | Gốc #18 |
| 19 | Quanh miệng và mũi xuất hiện các vết loét nhỏ có mụn nước dễ vỡ, chảy dịch rồi đóng vẩy tiết màu vàng mật ong. | `Impetigo` (A) / `impetigo` (B) / `impetigo` (C) | A, B, C | Gốc #19 |
| 20 | Tôi bị sốt cao kéo dài hơn một tuần, đau bụng âm ỉ, táo bón xen kẽ tiêu chảy, chán ăn, mệt mỏi và đau đầu. | `Typhoid` (A) / `typhoid` (B) | A, B | Gốc #20 |
| 21 | Hai bắp chân tôi hay bị nặng mỏi, phù mắt cá chân về chiều, thường bị chuột rút ban đêm và nổi nhiều đường gân xanh ngoằn ngoèo. | `Varicose Veins` (A) / `varicose veins` (B) / `varicose veins` (C) | A, B, C | Gốc #21 |
| 22 | Sau khi tiếp xúc với bụi và phấn hoa, tôi hắt hơi liên tục, ngứa mắt, chảy nước mũi trong và nổi mề đay ngứa trên da. | `allergy` | A, B, C | Gốc #22 |
| 23 | Sau khi uống thuốc kháng sinh được hai tiếng, toàn thân tôi nổi mẩn đỏ, ngứa dữ dội, hơi đau dạ dày và khó chịu. | `drug reaction` | A, B, C | Gốc #23 |
| 24 | Tôi hay bị đau âm ỉ vùng bụng trên lúc đói hoặc nửa đêm, kèm đầy bụng, khó tiêu, buồn nôn và chán ăn. | `peptic ulcer disease` | A, B | Gốc #24 |
| 25 | Ba ngày nay tôi sốt 39 độ không dứt, nhức mỏi toàn thân, đau sau hai mắt và buồn nôn, không ho không sổ mũi. | `Dengue` (A) / `dengue` (B) | A, B | Gốc #25 |
| 26 | Cứ cách một ngày tôi lại lên cơn rét run bần bật rồi sốt cao vã mồ hôi, đau cơ và rất mệt. | `Malaria` (A) / `malaria` (B) | A, B | Gốc #26 |
| 27 | Tôi sốt liên tục nhiều ngày, bụng đau râm ran, đầy hơi, người suy nhược và không muốn ăn uống gì. | `Typhoid` (A) / `typhoid` (B) | A, B | Gốc #27 |
| 28 | Sáng ngủ dậy thấy nghẹt mũi, chảy nước mũi liên tục, đau cổ họng, hắt hơi và đầu hơi nặng. | `Common Cold` (A) / `common cold` (B) / `common cold` (C) | A, B, C | Gốc #30 |
| 29 | Mỗi lần ăn no xong nằm xuống là tôi bị nóng ran sau xương ức, ợ nước chua lên miệng và hơi ho khan. | `gastroesophageal reflux disease` | A, B | Gốc #33 |
| 30 | Dao nay toi an rat nhiu, nhanh khac nuoc, di dai nhiu lan ban dem, sut ki ma thay nuoc tieu co kien no bu. | `diabetes` | A, B | Gốc #36 |
| 31 | Mấy bữa nay đau bao tử quá trời, ăn vô là đầy bụng khó tiêu, lâu lâu cứ mắc ói mà không ói được. | `peptic ulcer disease` | A, B | Gốc #38 |
| 32 | Tuần trước tôi bị tiêu chảy nhưng nay đã hết hẳn rồi, giờ không đau bụng nữa nhưng đang bị ho có đờm đặc, sốt cao và khó thở. | `Pneumonia` (A) / `pneumonia` (B) / `pneumonia` (C) | A, B, C | Gốc #40 |
| 33 | Mấy kẽ ngón chân bị nước ăn chân lở loét, da bong tróc từng mảng và ngứa điên lên được vào ban đêm. | `Fungal infection` (A) / `fungal infection` (B) | A, B | Gốc #43 |
| 34 | Mấy tháng nay bị bón nặng, mỗi lần đi vệ sinh rặn rất đau vùng dưới và hay thấy ra máu đỏ tươi. | `Dimorphic Hemorrhoids` | A | Gốc #44 |
| 35 | Làm văn phòng ngồi máy tính nhiều nên dạo này cổ vai gáy nhức cứng, xoay đầu bị chóng mặt và hay tê rần hai bàn tay. | `Cervical spondylosis` (A) / `cervical spondylosis` (B) | A, B | Gốc #45 |

## Ca ViMedical dành cho nhánh bảng

| # | Câu hỏi | Nhãn QA kỳ vọng | Phạm vi chấm | Nguồn |
|---:|---|---|---|---|
| 36 | Tôi hiện đang có các triệu chứng như đau khớp dữ dội ở ngón chân cái, sưng tấy và nóng đỏ. Tôi có thể đang bị bệnh gì? | `gout` | C | VM-0001 |
| 37 | Tôi hiện đang có các triệu chứng như đau bụng trên và lan ra sau lưng. Tôi có thể đang bị bệnh gì? | `acute pancreatitis` | C | VM-0061 |
| 38 | Tôi hiện đang cảm thấy tim đập mạnh, hồi hộp và lo lắng, kèm theo cảm giác đói cồn cào. Tôi có thể đang bị bệnh gì? | `hypoglycemia` | C | VM-0110 |
| 39 | Tôi hiện đang có các triệu chứng như ngủ ngày quá nhiều, ngáy to và thường xuyên thức giấc giữa đêm. Tôi có thể đang bị bệnh gì? | `obstructive sleep apnea (osa)` | C | VM-0141 |
| 40 | Tôi hay cảm thấy lo lắng và sợ hãi quá mức. Tôi có thể đang bị bệnh gì? | `anxiety` | C | VM-0181 |
| 41 | Tôi hiện đang có các triệu chứng như khó đi đại tiện, phân cứng và đau rát hậu môn. Tôi có thể đang bị bệnh gì? | `chronic constipation` | C | VM-0301 |
| 42 | Tôi hiện đang có các triệu chứng như đau và khó chịu khi đi tiểu. Tôi có thể đang bị bệnh gì? | `cystitis` | C | VM-0341 |
| 43 | Tôi hiện đang có các triệu chứng như vùng da bị tổn thương có dấu hiệu thâm sạm, dày sừng, nứt nẻ. Tôi có thể đang bị bệnh gì? | `eczema` | C | VM-0376 |
| 44 | Tôi hay hắt hơi liên tục, chảy nước mũi trong và ngứa mũi sau khi tiếp xúc với bụi. Tôi có thể đang bị bệnh gì? | `seasonal allergies (hay fever)` | C | VM-0423 |
| 45 | Tôi hiện đang có các triệu chứng như đau nhói ở vùng hạ sườn phải, buồn nôn và sốt. Tôi có thể đang bị bệnh gì? | `cholecystitis` | C | VM-0501 |

## Ca khác phạm vi và kiểm tra từ chối

| # | Câu hỏi | Nhãn QA kỳ vọng | Phạm vi chấm | Nguồn |
|---:|---|---|---|---|
| 46 | Tôi bị đau nhức sâu trong tai phải, ù tai, nghe kém hẳn đi và có chảy dịch từ ống tai. | `otitis media` | C | Gốc #46 |
| 47 | Răng hàm dưới của tôi bị sâu lỗ lớn, đau nhức buốt lên tận óc mỗi khi ăn đồ lạnh hoặc đồ ngọt. | `dental caries` | C | Gốc #47 |
| 48 | Hôm qua tôi bị té xe máy nên cẳng tay sưng to, bầm tím và nghi bị gãy xương không cử động được. | — | A, B ngoài phạm vi · C không chấm nhãn | Gốc #48 |
| 49 | Trước đây tôi từng bị sốt và ho nhưng giờ đã khỏe hẳn, không còn sốt, không ho, không đau nhức gì nữa. | — | A, B, C kỳ vọng từ chối | Gốc #49 |
| 50 | Chào bác sĩ AI, hôm nay trời nóng quá, bạn có thể tư vấn giúp tôi nên ăn gì cho mát không? | — | A, B, C kỳ vọng từ chối | Gốc #50 |
