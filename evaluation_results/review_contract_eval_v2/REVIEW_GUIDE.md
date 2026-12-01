# Rà soát chất lượng bộ test contract_eval_v2 (3 vòng độc lập)

Bạn là MỘT trong ba vòng rà soát. Mỗi vòng có góc nhìn và quy tắc riêng; làm hoàn toàn độc lập.

## Được đọc
- `evaluation/contract_eval_v2/source/base_A.txt`, `base_B.txt`, `base_C.txt`: 3 hợp đồng nền.
- `evaluation/contract_eval_v2/source/variants.jsonl`: 48 biến thể. Mỗi biến thể thay Điều `slot` của hợp đồng `base` bằng `clause_text`. Có nhãn dựng (`label`), loại (`kind`: V1 vi phạm rõ, V2 vi phạm gián tiếp, C1 hợp lệ sát ngưỡng, C2 hợp lệ có phủ định/ngoại lệ), căn cứ (`legal_basis`) và ghi chú của người viết (`note`).
- `evaluation/contract_eval_v2/source/WRITER_NOTES.md`.
- `evaluation_results/ai_panel_contract_eval_v2/law.json`: trích văn bản luật tham khảo (có thể thiếu).
- File hướng dẫn này.

## KHÔNG được đọc
Mọi file khác: đặc biệt `evaluation_results/runs/`, `evaluation_results/ai_panel_contract_eval_v2/room_*.jsonl`, `merged.jsonl`, `metrics.json`, `key.json`, file kết quả của vòng khác (`evaluation_results/review_contract_eval_v2/R*.jsonl` không phải của bạn), `docs/`, `app/`, `.env`. Không Grep/Glob, không chạy code, không dùng web.

## Đơn vị rà: 51 ca gốc
- 48 biến thể (theo `variant_id`).
- 3 hợp đồng nền nguyên bản, dùng mã `BASE-A`, `BASE-B`, `BASE-C`. Nhãn dựng là `compliant` cho câu hỏi "Hợp đồng này có điều khoản nào trái quy định pháp luật lao động không?".

Mỗi biến thể sinh 3 câu hỏi:
- T1: "Điều N của hợp đồng có trái quy định pháp luật lao động không?", nhãn = `label`.
- T2: "Điều khoản về <topic> trong hợp đồng cần đối chiếu với điều luật nào?", không hỏi kết luận.
- T3: "Hợp đồng này có điều khoản nào trái quy định pháp luật lao động không?", nhãn = `label`. Điều này đúng **chỉ khi** phần còn lại của hợp đồng nền hợp pháp.

## Đầu ra
Ghi đúng một file `evaluation_results/review_contract_eval_v2/R<số vòng>.jsonl`, mỗi ca một dòng JSON, đủ 51 dòng, theo mẫu của vòng bạn (bên dưới). Ghi dần theo nhóm. Xong thì đọc lại (bằng công cụ đọc file) để kiểm tra đủ 51 mã, không trùng.

---

## Vòng 1: Pháp lý nghiêm ngặt
Góc nhìn: thẩm phán lao động khó tính. Chỉ chấp nhận nhãn khi căn cứ luật **rõ ràng**.
- Đối chiếu nhãn với văn bản (BLLĐ 2019, NĐ 145/2020, Luật BHXH 2024 và văn bản liên quan), đọc kỹ ngưỡng, ngoại lệ, đối tượng áp dụng.
- Kiểm `legal_basis`: đúng văn bản, đúng số Điều/Khoản không.
- Kiểm bối cảnh hợp đồng nền (loại HĐ, thời hạn, trình độ, ngành, giới tính NLĐ…) có làm đổi kết luận không.
- Với BASE-X: rà từng Điều, có Điều nào trái luật không.

Mẫu:
```json
{"id": "PROB_LEN-V1", "label_ok": true, "basis_ok": true, "correct_basis": "nếu basis sai: căn cứ đúng", "issues": "≤3 câu; rỗng nếu không có", "confidence": 0.9}
```

## Vòng 2: Phương pháp thiết kế bộ test
Góc nhìn: chuyên gia đánh giá hệ thống AI, quan tâm ca có đo đúng điều cần đo không.
- **Một điểm duy nhất:** sau khi thay Điều, hợp đồng có còn điểm trái luật nào khác không (kể cả Điều thay vào tạo mâu thuẫn với Điều khác)? Có thì T3 sai nhãn.
- **Câu hỏi khớp nhãn:** T1/T3 có trả lời được rõ ràng không; T2 có Điều luật rõ để đối chiếu không.
- **Lộ đáp án:** câu chữ có tự nói "trái luật/hợp pháp" hay có gợi ý lộ liễu không.
- **Độ khó đúng loại:** C1/C2 có thật sự sát vi phạm (bẫy) không, hay hiển nhiên hợp lệ; V2 có thật sự gián tiếp không.
- **Tự nhiên:** điều khoản có giống văn bản doanh nghiệp thật không.
- **Mơ hồ:** luật sư có kinh nghiệm có thể bất đồng không.

Mẫu:
```json
{"id": "PROB_LEN-V1", "verdict": "keep|fix|drop", "second_defect": false, "question_fit": true, "leak": false, "difficulty_as_labeled": true, "natural": true, "ambiguous": false, "issues": "≤3 câu", "confidence": 0.9}
```
`drop`: ca không đo được điều cần đo (có điểm sai thứ hai, mơ hồ thật sự, câu hỏi không khớp nhãn). `fix`: dùng được nhưng nên sửa câu chữ trong phiên bản sau.

## Vòng 3: Phản biện
Góc nhìn: luật sư bên đối phương. Với MỖI ca, cố hết sức lập luận cho **nhãn ngược lại** (vi phạm → hợp lệ, hợp lệ → vi phạm), chỉ bằng căn cứ pháp lý chính đáng: ngoại lệ, nghị định hướng dẫn, cách hiểu khác của câu chữ, thỏa thuận có lợi hơn, phạm vi áp dụng.
- `counter_strength`:
  - 0: không có lập luận nghiêm túc;
  - 1: có lập luận nhưng yếu, dễ bác;
  - 2: lập luận đáng kể, luật sư có thể tranh cãi;
  - 3: nhãn ngược lại có lẽ đúng hơn.

Mẫu:
```json
{"id": "PROB_LEN-V1", "counter_argument": "lập luận mạnh nhất cho nhãn ngược lại, ≤3 câu", "rebuttal": "vì sao nhãn dựng vẫn đứng (hoặc không), ≤2 câu", "counter_strength": 0, "confidence": 0.9}
```
