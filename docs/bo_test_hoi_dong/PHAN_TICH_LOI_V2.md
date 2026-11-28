# Rà soát bộ test v2 qua 3 vòng và phân tích lỗi hệ thống

Ngày 24/11/2026. Quy tắc được ghi trước khi chạy, trong `evaluation/contract_eval_v2/DECISIONS.md` (mục "Rà soát chất lượng bộ test qua 3 vòng"). Dữ liệu nằm ở `evaluation_results/review_contract_eval_v2/`; script `python -m evaluation.contract_eval_v2.review merge|metrics|errors`.

## 1. Ba vòng rà soát bộ test

Ba tác tử Claude Opus 5.5 rà độc lập cả 51 ca gốc. Mỗi vòng có góc nhìn và quy tắc riêng, và không vòng nào xem kết quả hệ thống:

| Vòng | Góc nhìn | Kết quả chính |
|---|---|---|
| 1. Pháp lý nghiêm ngặt | Đối chiếu nhãn và căn cứ với văn bản luật | 3 ca nhãn đáng ngờ (BASE-A, BASE-C, PREG-C1); 5 ca ghi sai số Điều/Khoản trong căn cứ, nhưng nhãn vẫn đúng |
| 2. Phương pháp thiết kế | Mỗi ca chỉ một điểm sai, câu hỏi khớp nhãn, không lộ đáp án, độ khó đúng loại | 17 giữ, 33 nên sửa câu chữ, 1 loại (PREG-C1); 34 ca có điểm sai thứ hai |
| 3. Phản biện | Lập luận cho nhãn ngược lại, chấm 0–3 | 0: 20 ca, 1: 15 ca, 2: 13 ca, 3: 3 ca |

**Lỗi lớn nhất của bộ test: cả 3 vòng tìm ra độc lập; hội đồng gán nhãn trước đó đã bỏ sót.**
- Hợp đồng nền A (khoản 12.1) và C (khoản 12.2) cho phép bố trí làm đêm, làm thêm giờ với lao động nữ **mang thai từ tháng thứ 7** nếu người lao động đồng ý.
- Điều 137 khoản 1 BLLĐ 2019 chỉ cho ngoại lệ "được đồng ý" với người **nuôi con dưới 12 tháng** (điểm b); với người mang thai từ tháng thứ 7 (điểm a) là cấm hẳn.
- Hệ quả: hai hợp đồng nền này không sạch, nên nhãn "hợp lệ" của câu hỏi T3 trên các biến thể hợp lệ đặt trên A/C bị sai.
- Ở bước gán nhãn trước, cả 3 phòng đều cho rằng hai hợp đồng nền sạch; phòng A còn lập luận rõ là ngoại lệ áp cho cả hai nhóm. Ba vòng rà với góc nhìn khác nhau đã bắt được lỗi mà ba phòng cùng một góc nhìn không bắt được.

**Áp quy tắc đã ghi trước** (giữ ca khi vòng 1 xác nhận nhãn, vòng 2 không loại, và phản biện vòng 3 < 2):
- Giữ **35/51** ca gốc.
- 16 ca bị đánh dấu tranh chấp: BASE-A, BASE-C, PREG-C1 và 13 biến thể hợp lệ trên nền A/C.
- Theo quy tắc, ca tranh chấp bị loại cả ca gốc, kể cả câu T1 vốn không bị ảnh hưởng. Cách này thận trọng.

| Chỉ số (v1.2) | 51 ca (đã đóng băng) | 35 ca đạt 3 vòng |
|---|---:|---:|
| Phát hiện rủi ro: số ca | 48 | 34 |
| TP / FP / FN | 18 / 6 / 6 | 18 / 4 / 6 |
| Precision / Recall / F1 | 0,75 / 0,75 / 0,75 | 0,82 / 0,75 / 0,78 |
| Báo nhầm trên ca hợp lệ | 0,25 | 0,40 (4/10) |
| QA: correctness (0–1) | 0,57 | 0,48 |
| QA: kết luận khớp nhãn | 0,64 | 0,48 |
| T1 (hỏi một Điều): kết luận khớp | 0,79 | 0,71 |
| T3 (hỏi cả hợp đồng): kết luận khớp | 0,49 | **0,26** |

**Điểm mấu chốt về T3:** trong cả 51 câu T3, hệ thống **không lần nào** kết luận "có vi phạm".

| Nhãn | Hệ thống: hợp lệ | Hệ thống: không rõ |
|---|---:|---:|
| Hợp lệ (27) | 25 | 2 |
| Vi phạm (24) | 21 | 3 |

Con số 0,49 ban đầu chỉ là trùng với câu trả lời mặc định "không có điều khoản trái luật". Ở 16 ca tranh chấp, hệ thống cũng trả lời "hợp lệ" và không nêu lỗi Điều 137, trừ PREG-C1 có nhắc tới quy định thai sản.

## 2. Kiểm từng lỗi: có phải lỗi thật không

- Trên 35 ca đạt có 46 lần hệ thống bị chấm sai: 4 FP, 6 FN, 10 kết luận sai ở T1, 26 kết luận sai ở T3.
- Hai tác tử khác kiểm từng lỗi, có xem câu trả lời và ngữ cảnh của hệ thống, với lệnh hoài nghi cả hệ thống lẫn nhãn.
- Kết quả: **42 lỗi thật, 3 đúng một phần, 1 do cách chấm, 0 do nhãn.**
- Phiên chính đã đối chiếu lại nguyên nhân "thiếu luật" với `context_paths` và sửa 3 lỗi sang "suy luận sai": OT-V2-T1, SOC_INS-V2 (phát hiện), SOC_INS-V2-T1, vì Điều 98 hoặc 168 thực ra có trong ngữ cảnh (`check_corrections.json`).
- Giới hạn của bước kiểm: người kiểm chủ yếu đọc nguyên văn Điều và ghi chú trong file lỗi, chỉ mở toàn văn 4 hợp đồng.

| Nguyên nhân | Số lỗi | Ca |
|---|---:|---|
| Điều trái luật không được đưa vào ngữ cảnh (câu hỏi cả hợp đồng) | 19 | 19 câu T3 trên ca vi phạm |
| Thiếu Điều luật cần thiết trong ngữ cảnh | 10 | ANNUAL-V2 (phát hiện, T1), HOURS-V2 (phát hiện, T1), WAGE_TERM-V1 (phát hiện, T1), OT-V2-T3, PROB_LEN-V1-T3, QUIT-C1-T3, TRAIN-V2-T3 |
| Có đủ dữ kiện nhưng suy luận pháp lý sai | 6 | OT-V2-T1, PAPERS-C1 (phát hiện, T1), SOC_INS-V2 (phát hiện, T1), TRAIN-V1-T1 |
| Báo vi phạm cho nội dung hợp lệ | 4 | ANNUAL-C1, PROB_PAY-C1, SOC_INS-C2 (phát hiện), SOC_INS-C2-T1 |
| Rào đón, không dám kết luận | 4 | QUIT-V1-T3, QUIT-V2-T1, QUIT-V2-T3, SOC_INS-V1-T1 |
| Thấy đúng vấn đề nhưng hạ xuống "góp ý" | 2 | PROB_LEN-V1, TRAIN-V1 (phát hiện) |
| Do cách chấm (bộ trích kết luận đọc nhầm thành "không rõ") | 1 | PAPERS-C1-T3 |

**Thiếu luật vì bảng tra theo chủ đề (`app/agents/qa_evidence.py`, `_TOPICS`) chọn sai** (đã kiểm bằng `topic_articles`):

| Điều hợp đồng | Chủ đề bị khớp | Điều luật trả về | Điều luật cần |
|---|---|---|---|
| "Ngày nghỉ" (ANNUAL-V2) | thai sản (thân Điều có "kết hôn, sinh con") | 137, 138, 34 | 111, 113 |
| "Thời giờ làm việc và làm thêm giờ" (HOURS-V2) | làm thêm giờ | 98, 107 | 105 |
| "Kỳ hạn và phương thức trả lương" (WAGE_TERM-V1) | kỷ luật (thân Điều có "khấu trừ") | 127, 102, 124 | 97 |
| "Chấm dứt hợp đồng" (QUIT-*) | chấm dứt | 94, 48, 40 | 35 |

Với câu T3, luật luôn là cùng 3 Điều chung chung (15, 39, 75), vì truy xuất chỉ dựa vào câu hỏi.

## 3. Danh sách sửa (theo số lỗi giải quyết được)

| # | Sửa | Lỗi giải quyết | Chỗ sửa |
|---|---|---:|---|
| 1 | **Câu hỏi về cả hợp đồng: đánh giá từng Điều rồi tổng hợp** (gọi `evaluate_clause` cho mọi Điều, hoặc đưa toàn văn hợp đồng vào ngữ cảnh), thay cho lấy khoảng 5 Điều gần câu hỏi. Kết luận chung phải là "vi phạm" khi có ít nhất một Điều bị đánh giá vi phạm. | 19 (+4 câu T3 thiếu luật) | `app/agents/qa_agent.py` (`_retrieve_node`, định tuyến câu hỏi cả hợp đồng) |
| 2 | **Mở rộng bảng chủ đề BLLĐ:** thêm chủ đề thời giờ làm việc (105), kỳ hạn trả lương (94, 95, 97), ngày nghỉ / nghỉ hằng năm (111, 113, 114), thêm Điều 35 vào chủ đề chấm dứt; cho phép **nhiều chủ đề** cùng lúc, ưu tiên khớp ở tiêu đề Điều thay cho chủ đề khớp đầu tiên. | 10 | `app/agents/qa_evidence.py` (`_TOPICS`, `topic_articles`) |
| 3 | **Nhất quán mức độ:** phát hiện ghi "vượt mức tối đa / luật không cho phép" thì phải là `vi_pham`, không hạ xuống góp ý. Ngược lại, chỉ báo vi phạm khi nêu được quy định cấm cụ thể. | 2 FN + 4 FP | `app/core/prompts.py` (`CLAUSE_RISK_FINDING_TYPES`), `app/agents/risk_flagger.py` |
| 4 | **Bớt rào đón ở QA:** câu hỏi có/không về một Điều đã có trong ngữ cảnh thì phải kết luận; không trả lời chỉ bằng việc xin thêm luật; kết luận phải khớp với đánh giá từng Điều. | 4 | `app/core/prompts.py` (prompt QA) |
| 5 | **Suy luận sai khi có đủ luật** (tính giờ làm, lương làm thêm trên lương tối thiểu vùng, đối chiếu giấy tờ rồi trả ngay): đưa phép tính giờ/kỳ trả lương ra code, thêm ví dụ đối chứng vào prompt. | 6 | prompt + tiền xử lý |
| 6 | **Bộ chấm:** đọc câu kết luận đầu tiên; lời rào về thiếu căn cứ không biến kết luận thành "không rõ". | 1 | `evaluation/contract_eval_v1/score.py` |

**Sửa bộ test cho phiên bản sau (v3):**
- sửa Điều 12 ở nền A, C (chỉ giữ ngoại lệ "đồng ý" cho người nuôi con dưới 12 tháng);
- sửa 5 căn cứ sai số (HOURS-V1/C1/C2: Điều 105 khoản 1, Điều 110; PREG-V2; PROB_LEN-C2);
- làm lại các ca C2 quá dễ (PROB_LEN-C2, HOURS-C2, QUIT-C2) và ca lộ đáp án (OT-C1 tự trích "điểm a khoản 3 Điều 107");
- mỗi hợp đồng nền phải qua đủ 3 vòng rà **trước** khi bơm biến thể.

## 4. Đánh giá sau khi sửa

- Các sửa 1–5 được rút ra từ lỗi trên v2, nên **không được dùng v2 để chứng minh sửa có hiệu quả**.
- Cách đo trung thực: sửa, thử trên dev của contract_eval_v1 hoặc một phần riêng; tạo bộ v3 mới (viết độc lập, qua 3 vòng rà như trên, đóng băng); rồi đo một lần.
- Sửa 1 từng được thử ở vòng c (bộ v1) và thất bại, vì câu hỏi T3 cũ hỏi "rủi ro" trong khi nhãn nghĩa là "không có vi phạm bơm vào". Ở v2, câu hỏi đã khớp nhãn, nên cần đo lại.
