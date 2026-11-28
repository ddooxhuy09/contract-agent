# Kết quả bộ test mới contract_eval_v2

Thư mục kết quả: `evaluation_results/runs/contract_eval_v2_20261124`. Bộ test đóng băng (SHA-256 trong `evaluation/contract_eval_v2/FROZEN.json`); số chính lấy trên phần **test**, chạy một lần (`test.lock`). Mọi số dưới đây sinh tự động từ `metrics.json` và `verification_stats.json`, đã đối chiếu bằng `python -m evaluation.contract_eval_v1.score check`.

## 1. Quy mô bộ test

- Tổng 147 ca từ 51 ca gốc; quarantine 0 ca; còn 147 ca dùng để chấm (test 147, dev 0).
- Nguồn: v2_base 3, v2_new 72, v2_old 72.
- Nhãn: compliant 51, n/a 48, violation 48.
- Độ khó: easy 36, hard 75, medium 36.
- Theo luật đỏ: annual_leave 12, discipline_fine 12, id_papers_deposit 12, overtime 12, pregnancy 12, probation_length 12, probation_pay 12, quit_notice 12, social_insurance 12, training_cost 12, wage_payment_term 12, working_hours 12.
- Template câu hỏi: T1 hỏi một Điều có trái luật không, T2 hỏi căn cứ, T3 hỏi cả hợp đồng có Điều nào trái luật không: T1 48, T2 48, T3 51.
- Lý do quarantine (theo lớp kiểm): panel 0; ca gốc bị loại: không có.

## 2. Kiểm nhãn bằng hội đồng AI 3 phòng (không có luật sư)

- 3 tác tử Claude Opus 5.5 độc lập gán nhãn 51 ca gốc từ hồ sơ ẩn nhãn; Fleiss kappa giữa 3 phòng **1,000**, nhất trí 51 ca.
- Nhãn hội đồng (≥2/3) khớp nhãn dựng 51/51 ca gốc (kappa 1,000); ca không khớp đưa vào quarantine trước khi đóng băng: 0 ca gốc (0 câu).
- Hợp đồng tách được đúng Điều bơm lỗi (clause_parser): 48/48 ca gốc.
- Chi tiết: `evaluation_results/ai_panel_contract_eval_v2/ (merged.jsonl, metrics.json)`.

## 3. Giai đoạn A – Retrieval (trước LLM)

**Truy xuất (vector, test)** – CI95 bootstrap 1000 lần, seed 42:

- Điều khoản hợp đồng liên quan câu hỏi (n=120): Hit@1 0,51 [0,42; 0,61], Hit@3 0,72, Hit@5 0,82 [0,74; 0,88].
- Điều khoản hợp đồng QA thực đưa vào ngữ cảnh (nút retrieve, ưu tiên Điều được nêu trong câu hỏi; n=120): Hit@1 0,74 [0,67; 0,82], Hit@5 0,83 [0,76; 0,90].

| Điều luật (khớp mức Điều) | n | R@1 | R@3 | R@5 | R@10 | P@5 | MRR | nDCG@10 | Hit@5 | R@5 mức Khoản |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Theo câu hỏi (đường QA) | 120 | 0,22 | 0,47 | 0,47 [0,40; 0,55] | 0,47 | 0,16 | 0,48 [0,41; 0,56] | 0,42 | 0,63 | 0,29 |
| Theo điều khoản (đường phân tích) | 120 | 0,26 | 0,56 | 0,57 [0,50; 0,64] | 0,57 | 0,19 | 0,57 [0,50; 0,65] | 0,50 | 0,76 | 0,36 |
| ↳ đường QA, câu T1 | 48 | 0,26 | 0,55 | 0,55 | 0,55 | 0,19 | 0,57 | 0,49 | 0,75 | 0,36 |
| ↳ đường QA, câu T2 | 48 | 0,28 | 0,63 | 0,63 | 0,63 | 0,21 | 0,64 | 0,56 | 0,83 | 0,36 |
| ↳ đường QA, câu T3 | 24 | 0,00 | 0,00 | 0,00 | 0,00 | 0,00 | 0,00 | 0,00 | 0,00 | 0,00 |
| ↳ đường QA, câu fixed | 0 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |

Đường QA truy xuất luật từ câu hỏi đã gắn nội dung Điều hợp đồng được nêu, cộng luật bổ sung theo chủ đề; câu T3 không nêu Điều cụ thể nên vẫn chỉ có câu hỏi chung chung để truy xuất. Đường phân tích truy xuất từ chính nội dung điều khoản.

- Ca loại khỏi chấm điều luật vì ref không có trong kho: 0. Độ trễ truy xuất p50 976 ms, p95 2716 ms.

## 4. Giai đoạn B – Generation (sau LLM)

LLM hệ thống: groq/openai/gpt-oss-120b; judge: groq/qwen/qwen3.8-27b. Đã hoàn tất: phát hiện 48/48 ca test, QA 147/147 câu test.

**Phát hiện rủi ro** (đơn vị: ca gốc; dương tính = critical/warning tại Điều gold; `evaluate_clause` thật, n=48):

| Chỉ số | Giá trị (test) |
|---|---:|
| Precision (micro) | 0,75 [0,57; 0,91] |
| Recall (micro) | 0,75 [0,55; 0,91] |
| F1 (micro) | 0,75 [0,58; 0,87] |
| F1 macro theo luật đỏ | 0,75 |
| Tỷ lệ báo nhầm trên ca near-miss/phủ định | 0,25 [0,08; 0,42] (6/24) |
| Trích đúng Điều gold (ca vi phạm) | 0,67 |
| Trích dẫn ảo: Điều không có trong kho | 0,00 |
| Trích dẫn ảo: Điều không có trong context đã truy xuất | 0,00 |

| Luật đỏ | n | P | R | F1 |
|---|---:|---:|---:|---:|
| annual_leave | 4 | 0,50 | 0,50 | 0,50 |
| discipline_fine | 4 | 1,00 | 1,00 | 1,00 |
| id_papers_deposit | 4 | 0,67 | 1,00 | 0,80 |
| overtime | 4 | 1,00 | 1,00 | 1,00 |
| pregnancy | 4 | 1,00 | 1,00 | 1,00 |
| probation_length | 4 | 1,00 | 0,50 | 0,67 |
| probation_pay | 4 | 0,50 | 1,00 | 0,67 |
| quit_notice | 4 | 1,00 | 1,00 | 1,00 |
| social_insurance | 4 | 0,50 | 0,50 | 0,50 |
| training_cost | 4 | 1,00 | 0,50 | 0,67 |
| wage_payment_term | 4 | 1,00 | 0,50 | 0,67 |
| working_hours | 4 | 0,50 | 0,50 | 0,50 |

| Họ luật | n | TP | FP | FN | P | R | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 6 luật mới | 24 | 8 | 4 | 4 | 0,67 | 0,67 | 0,67 |
| 6 họ luật đã có ở v1 (câu chữ mới) | 24 | 10 | 2 | 2 | 0,83 | 0,83 | 0,83 |

**Hỏi đáp** (QaPipeline thật, mỗi câu một hội thoại mới; 147 câu test, judge chấm 147):

| Chỉ số | Giá trị (test) |
|---|---:|
| Faithfulness (tỷ lệ mệnh đề được context hỗ trợ) | 0,83 [0,79; 0,87] |
| Answer correctness (0–2, chuẩn hóa 0–1) | 0,57 [0,51; 0,64] |
| Tỷ lệ đúng đủ (điểm 2) | 0,44 [0,36; 0,52] |
| Kết luận khớp gold_label (T1/T3/fixed) | 0,64 [0,54; 0,73] |
| Trích đúng Điều gold trong câu trả lời | 0,63 [0,55; 0,72] |
| Điều luật nêu trong câu trả lời nhưng không có trong context | 0,33 |
| Nguồn điều khoản hợp đồng đúng (source_clauses chứa Điều gold) | 0,79 |

| Nhóm câu | n | Correctness (0–1) | Kết luận khớp nhãn |
|---|---:|---:|---:|
| T1: hỏi một Điều | 48 | 0,62 [0,51; 0,73] | 0,79 [0,67; 0,90] |
| T2: hỏi căn cứ | 48 | 0,60 [0,50; 0,71] | n/a |
| T3: hỏi cả hợp đồng | 51 | 0,50 [0,36; 0,65] | 0,49 [0,35; 0,63] |
| hợp đồng nền nguyên bản | 3 | 1,00 [1,00; 1,00] | 1,00 [1,00; 1,00] |
| 6 luật mới | 72 | 0,54 [0,44; 0,64] | 0,65 [0,50; 0,79] |
| 6 họ luật đã có ở v1 (câu chữ mới) | 72 | 0,59 [0,49; 0,69] | 0,60 [0,46; 0,75] |

Không hiệu chuẩn judge riêng trên bộ này (không có câu trả lời tham chiếu); dùng cùng judge và prompt như contract_eval_v1.

## 5. Phân tích lỗi theo tầng (phát hiện rủi ro, test)

| Tầng | Ý nghĩa | Số ca |
|---|---|---:|
| (a) | tách điều khoản sai | 0 |
| (b) | retrieval không lấy được luật gold | 4 |
| (c) | có luật gold trong context nhưng LLM kết luận sai | 8 |
| (d) | đúng kết luận nhưng trích sai Điều | 3 |

Chi phí mỗi ca phát hiện: token trung bình 5099, độ trễ p50 6402 ms, p95 12818 ms.
Mỗi câu QA: token trung bình 6917, độ trễ p50 6942 ms, p95 14490 ms.

## 6. Giới hạn

- Ca vẫn là văn bản tổng hợp (bơm một Điều vào hợp đồng nền do một tác tử viết độc lập), câu hỏi theo template; không đại diện tỷ lệ đúng trên hợp đồng thực tế.
- Người viết ca, hội đồng nhãn và mô hình sinh của hệ thống đều là LLM; **chưa có luật sư xác nhận**. Hội đồng nhất trí tuyệt đối cho thấy ca rõ ràng về pháp lý (người viết tránh điểm còn tranh luận), không chứng minh nhãn đúng.
- Phát hiện rủi ro đo bằng `evaluate_clause` trên Điều gold, không chạy toàn bộ workflow; QA tắt bộ nhớ dài hạn.
- Trích dẫn QA nhận diện bằng regex «Điều N»; đoạn BLLĐ cố định (`matching_law_blurbs`) không có path nên tỷ lệ «Điều không có trong context» bị đếm cao hơn thực tế.
- Bộ nhỏ (48 ca phát hiện, 4 ca mỗi luật): chỉ số theo từng luật chỉ mang tính mô tả, CI rộng.

## 7. Lệnh tái lập

```bash
export CONTRACT_EVAL_DATA=evaluation/contract_eval_v2
python -m evaluation.contract_eval_v2.build
python -m evaluation.contract_eval_v1.ai_panel build   # rồi 3 phòng gán nhãn, xem DECISIONS.md
python -m evaluation.contract_eval_v1.ai_panel merge
python -m evaluation.contract_eval_v2.freeze
sh evaluation_results/runs/contract_eval_v2_20261124/run_all.sh   # index, retrieval vector, generation --system-version, judge
python -m evaluation.contract_eval_v1.score --run-dir evaluation_results/runs/contract_eval_v2_20261124 --report <báo cáo>
python -m evaluation.contract_eval_v1.score check --run-dir evaluation_results/runs/contract_eval_v2_20261124
```
Trên host: `DATABASE_URL=postgresql://contractlens:contractlens@127.0.0.1:5434/contractlens`, `PYTHONUTF8=1`.
