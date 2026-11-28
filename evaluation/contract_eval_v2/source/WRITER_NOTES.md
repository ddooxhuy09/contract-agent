# Ghi chú của người viết ca (contract_eval_v2)

## Hợp đồng nền
| Base | Ngành / vị trí | Loại HĐ | Số Điều | Cách gọi các bên |
|---|---|---|---|---|
| A | Sản xuất, gia công xuất khẩu linh kiện điện tử; công nhân vận hành máy, 3 ca | Xác định thời hạn 24 tháng | 16 | Công ty / Người lao động |
| B | Công ty phần mềm; kỹ sư (đại học) | Không xác định thời hạn | 15 | Bên A / Bên B |
| C | Chuỗi siêu thị; thu ngân, 2 ca | Xác định thời hạn 12 tháng | 14 | Công ty / Nhân viên |

Khác biệt cấu trúc có chủ ý: A tách "Thời giờ làm việc" và "Làm thêm giờ", gộp nghỉ tuần/lễ/năm vào một Điều; B gộp giờ làm và làm thêm vào một Điều nhưng tách "Kỳ hạn và phương thức trả lương" khỏi Điều tiền lương; C dùng tiêu đề ngắn kiểu cửa hàng ("Ca làm việc", "Ngày nghỉ", "Giấy tờ khi nhận việc"), Điều 1 và 2 không chia khoản.

Các dữ kiện trong hợp đồng nền mà một số biến thể dựa vào:
- A: Điều 1 ghi rõ công việc không thuộc danh mục nặng nhọc, độc hại (nên 12 ngày phép là đủ); đoạn mở đầu ghi công ty "sản xuất và gia công xuất khẩu linh kiện điện tử" (để OT-C1 dùng trần 300 giờ/năm); lương 7.200.000 đồng, cao hơn lương tối thiểu vùng.
- B: Điều 1 ghi vị trí yêu cầu trình độ đại học (thử việc tối đa 60 ngày); lương 28.000.000 đồng.
- C: Điều 1 ghi công việc thu ngân không yêu cầu trình độ chuyên môn kỹ thuật (thử việc tối đa 06 ngày làm việc); HĐ 12 tháng thuộc nhóm 12 đến 36 tháng (báo trước 30 ngày).

## Phân bổ base (V1 / V2 / C1 / C2)
| rule_id | V1 | V2 | C1 | C2 |
|---|---|---|---|---|
| overtime | C | A | A | B |
| id_papers_deposit | A | C | B | A |
| discipline_fine | C | B | A | C |
| training_cost | A | B | B | C |
| social_insurance | B | A | C | B |
| pregnancy | C | A | C | B |
| probation_length | B | C | B | A |
| probation_pay | C | A | B | C |
| annual_leave | A | C | B | A |
| quit_notice | C | A | B | C |
| working_hours | A | B | C | A |
| wage_payment_term | B | C | A | B |

Tổng: A 16, B 16, C 16; mỗi luật dùng 3 base. Pregnancy V1/V2/C1 đặt ở A và C (người lao động nữ); B là nam nên chỉ dùng cho C2 (Điều 12 của B viết như chính sách chung cho lao động nữ của công ty).

## Điểm pháp lý đã cân nhắc
- Làm thêm giờ: trường hợp không được từ chối là Điều 108 (không phải "cao điểm kinh doanh"). Trần 40 giờ/tháng (Nghị quyết 17/2022 nâng lên 60 giờ đã hết hiệu lực). Trần 300 giờ chỉ dùng ở OT-C1 với A, ghi rõ ngành điện tử gia công xuất khẩu và thông báo cơ quan quản lý.
- OT-V2: tỷ lệ 150/200/300% đúng nhưng tính trên lương tối thiểu vùng thay vì tiền lương thực trả (Điều 98 khoản 1).
- Thử việc: PROB_LEN-V2 (8 tuần = 56 ngày) vi phạm với mọi cách phân loại công việc thu ngân (06 ngày làm việc hoặc 30 ngày).
- Lương thử việc: PROB_PAY-V2 ghi "100%" nhưng giữ lại 20% có điều kiện; người không đạt chỉ nhận 80%.
- Nghỉ hằng năm: ANNUAL-V2 giữ con số "12 ngày" nhưng tính ngày nghỉ hằng tuần xen giữa vào phép. Tôi tránh dùng "phép không nghỉ hết trong năm bị hủy", vì BLLĐ 2019 chỉ buộc thanh toán khi thôi việc, mất việc nên không chắc chắn trái luật.
- Báo trước: tôi không dùng ca "báo trước dài hơn luật" làm vi phạm duy nhất (có tranh luận). QUIT-V1 kết hợp với điều kiện phải được chấp thuận và tước lương; QUIT-V2 tước quyền nghỉ không cần báo trước của khoản 2 Điều 35.
- Đào tạo: tôi tránh ca "bồi hoàn khi nghỉ đúng luật nhưng phá cam kết" (có tranh luận). Vi phạm dựa trên khấu trừ lương (Điều 102 khoản 1) và giữ khoản thanh toán khi chấm dứt (Điều 48 khoản 1).
- BHXH: SOC_INS-C2 dùng quy tắc không đóng khi nghỉ không lương từ 14 ngày làm việc trở lên trong tháng; tôi không trích số Điều cụ thể của Luật BHXH 2024 cho quy tắc này. SOC_INS-V2 và C1 trích "Luật BHXH 2024 Điều 31 khoản 1" cho căn cứ đóng theo trí nhớ; cần kiểm lại số Điều.
- Mang thai: PREG-V2 là ép nghỉ không lương từ tháng thứ 7 (Điều 137 khoản 1 chỉ cấm làm đêm, thêm giờ, công tác xa; Điều 138 để lao động nữ tự quyết; Điều 115 khoản 3 nghỉ không lương phải thỏa thuận). PREG-C1 là chấm dứt do hết hạn kèm ưu tiên ký mới (Điều 137 khoản 3).

## Ca dễ gây tranh cãi nhất
1. TRAIN-V1: chi phí huấn luyện ban đầu do người lao động chịu, thu qua khấu trừ lương. Vi phạm chắc chắn về khấu trừ lương (Điều 102), nhưng người chấm có thể xếp vào "khấu trừ lương" thay vì "đào tạo"; nghĩa vụ người sử dụng lao động chi trả huấn luyện an toàn nằm ở Luật An toàn, vệ sinh lao động, ngoài hai văn bản được phép trích.
2. SOC_INS-V2 / SOC_INS-C1: số Điều của Luật BHXH 2024 về căn cứ đóng (Điều 31) trích theo trí nhớ. Nhãn không phụ thuộc số Điều.
3. OT-C1: trần 300 giờ dựa vào cách đọc điểm a khoản 3 Điều 107 ("sản xuất, gia công xuất khẩu ... điện, điện tử"); điều khoản đã nêu rõ công ty gia công xuất khẩu để giảm mơ hồ.
4. WAGE_TERM-C1: trả lương vào ngày 15 tháng sau. Hợp lệ vì luật chỉ yêu cầu thời điểm cố định có tính chu kỳ, nhưng người chấm có thể cho là chậm.
5. ANNUAL-C2: câu "không tự ý nghỉ hằng năm ngoài lịch do Công ty quy định" có thể bị đọc là hạn chế quyền nghỉ, dù khoản 4 Điều 113 giao người sử dụng lao động quy định lịch nghỉ.
