# Kiểm lỗi hệ thống trên bộ contract_eval_v2 (chỉ ca đã qua 3 vòng rà)

Mỗi dòng trong file lỗi được giao là một trường hợp hệ thống bị chấm sai. Nhiệm vụ: xác định đó có phải **lỗi thật của hệ thống** không, và nguyên nhân.

## Được đọc
- File lỗi được giao (`errors_part1_detect_T1.jsonl` hoặc `errors_part2_T3.jsonl`). Mỗi dòng có:
  - với lỗi phát hiện: `variant` (ca và nhãn dựng), `severity` / `finding_type` / `system_title` / `system_issue` / `system_citations` của hệ thống, `context_paths` (luật đã truy xuất), `error_layer`;
  - với lỗi QA: `question`, `answer` (câu trả lời đầy đủ của hệ thống), `parsed_conclusion` (kết luận do bộ chấm trích bằng quy tắc), `judge` (chấm của LLM giám khảo), `context_contract_clauses` (Điều hợp đồng đã đưa vào ngữ cảnh), `injected_clause_in_context`.
- Hợp đồng đầy đủ của ca: `evaluation/contract_eval_v2/contracts/<base>.txt` (`base` là mã ca).
- `evaluation_results/ai_panel_contract_eval_v2/law.json` (trích luật).
- `evaluation_results/review_contract_eval_v2/review_result.json` (kết quả 3 vòng rà: ca đều đã đạt, có ghi chú căn cứ).

Không đọc file khác, không chạy code, không dùng web, không đọc `.env`.

## Phân loại mỗi lỗi
- `verdict`:
  - `real_error`: hệ thống thật sự sai (kết luận sai về pháp lý, hoặc bỏ sót / báo nhầm);
  - `label_issue`: nhãn của ca đáng ngờ (giải thích);
  - `scoring_artifact`: câu trả lời thực chất đúng nhưng bộ chấm hiểu sai (vd. `parsed_conclusion` trích sai, câu trả lời có kết luận đúng nhưng rào đón);
  - `partial`: đúng một phần (vd. nêu đúng vi phạm nhưng kết luận chung chung).
- `root_cause` (chọn một, cho `real_error`/`partial`):
  - `context_missing_clause`: Điều cần đánh giá không có trong ngữ cảnh hợp đồng;
  - `retrieval_missing_law`: thiếu Điều luật cần thiết trong ngữ cảnh luật;
  - `legal_reasoning`: có đủ dữ kiện nhưng LLM suy luận pháp lý sai;
  - `severity_demoted`: LLM thấy vấn đề nhưng xếp nhẹ (`info` / góp ý) nên không tính;
  - `overcautious_hedge`: không dám kết luận vì "thiếu căn cứ";
  - `over_flagging`: báo vi phạm cho nội dung hợp lệ (vd. đòi hợp đồng phải ghi thêm);
  - `other`.
- `evidence`: trích ngắn phần câu trả lời/kết quả hệ thống chứng minh (≤ 2 câu).
- `fix_idea`: hướng sửa cụ thể ở phía hệ thống (≤ 2 câu).

## Đầu ra
Mỗi lỗi một dòng JSON vào file được giao:
```json
{"err_id": "ANNUAL-V1-T3", "verdict": "real_error", "root_cause": "context_missing_clause", "evidence": "...", "fix_idea": "...", "confidence": 0.9}
```
Đủ số dòng bằng file lỗi, mỗi `err_id` một lần. Xong thì đọc lại để kiểm tra.
