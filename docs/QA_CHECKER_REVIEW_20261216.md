# Checker QA kiểm những gì và có bỏ được không?

## Kết luận cho luồng hiện tại

Giữ bước kiểm chứng ngữ nghĩa. Chưa có phần code nào thay được việc đối chiếu từng nhận định với nguồn, nên xóa lời gọi này sẽ bỏ các kiểm tra đang có. Trong ca thật vừa điều tra, checker bác đúng một kết luận về đồng ý/trả lương làm thêm đang dựa vào nguồn chỉ nói về giờ làm việc bình thường. Sửa nguồn truy hồi đã giúp nháp sau qua ngay lần đầu; bỏ checker sẽ công bố nháp cũ thiếu căn cứ.

Checker vẫn có thể chấm sai: đó là lời gọi LLM cùng họ model, không phải một chuyên gia độc lập hoặc bộ chứng minh pháp luật. JSON hợp lệ/finish_reason=stop chỉ chứng minh transport hoàn tất. Khi bác, phải đối chiếu issue với nháp và đúng nguồn trước khi sửa generator, retrieval hoặc checker; không mặc định model đúng hay checker đúng. Đợt này không thay điều kiện chấp nhận, schema hoặc phản hồi retry.

## Ba lớp kiểm tra hiện có

| Lớp | Thực hiện bằng gì | Nội dung và giới hạn |
|---|---|---|
| Trước checker | Python trong `_generate_node`, `_linked_legal_citations` và các helper | JSON parse được, answer không rỗng, số Điều/mã Lx phù hợp nguồn, cấu trúc proposals, số tiền/thời hạn tự thêm, một số lỗi phạm vi/diễn đạt đã xác định. Không đủ để suy ra nhận định có được luật hỗ trợ về ý nghĩa hay không. |
| Checker ngữ nghĩa | LLM trong `_grounding_feedback` với `QA_GROUNDING_CHECK_PROMPT` | Câu trả lời đúng phạm vi/sự kiện hiện tại; từng nhận định, khuyến nghị và P phù hợp chủ thể, hành vi, điều kiện, ngoại lệ, quyền/chế độ, số liệu và nguồn viện dẫn. Contract chỉ chứng minh thỏa thuận/dữ kiện, không tự chứng minh luật. |
| Sau checker | Python trong `_grounding_feedback` | Bắt buộc in_scope=true, supported=true, issues=[]; kiểm cấu trúc claims, mã A/P/L và provision_id có thật/đúng nguồn, quote có thật theo thứ tự khi không có provisions, comparison không rỗng, đủ P và conditions_preserved=true, số liệu khuyến nghị đã được kiểm, coverage đủ khi bật. Checker lỗi mạng/JSON/verdict không hợp lệ không được công bố là đã kiểm chứng. |

## Chi tiết những kiểm tra tốn lời gọi LLM

1. **Phạm vi**: không chuyển từ sự kiện gốc sang sự kiện khác, không để planner, báo cáo hoặc câu AI cũ thay câu hỏi người dùng; câu làm rõ cũng phải đúng phạm vi.
2. **Nguồn hỗ trợ nhận định**: mã nguồn có thật chưa chứng minh nội dung đúng. So từng dòng A và bản soạn P với quy tắc trực tiếp, đúng chủ thể, điều kiện, ngoại lệ và quan hệ pháp lý. Nguồn hợp đồng không được dùng thay luật.
3. **Dữ kiện hợp đồng**: prompt yêu cầu so mô tả với nguyên văn. Backend bắt buộc `contract_facts_supported=true` khi có proposals và schema; không bắt cờ này ở mọi nhánh chỉ giải thích.
4. **Bản soạn**: từng P phải có claim được kiểm và giữ đủ điều kiện/ngoại lệ. Dẫn chiếu luật chung không đồng nghĩa phải chép mọi thủ tục vào hợp đồng.
5. **Độ phủ**: khi `require_coverage=true` (nhánh direct answer), mỗi phần nguồn liên quan phải xuất hiện một lần trong `provision_checks`, có relevant/covered hợp lệ và phần liên quan không được bỏ sót. Nhánh rà/soạn hợp đồng truyền false: không yêu cầu chép mọi khoản luật vào answer, nhưng vẫn kiểm những kết luận được nêu. Đây không phải cam kết đã xét hết mọi rủi ro của hợp đồng.
6. **Số liệu và khuyến nghị**: không lấy việc một con số xuất hiện trong luật để chứng minh mọi loại thời hạn có cùng số; không tự thêm tiền, tỷ lệ, mốc báo trước hay điều kiện hưởng quyền.

## Phần không nên hiểu quá khả năng code

- Code kiểm mã/định dạng/bằng chứng được model khai báo; không tự chứng minh comparison đúng về ngữ nghĩa.
- Backend chưa bắt mỗi dòng A có một claim vì có những dòng chỉ là dữ kiện hợp đồng hoặc nêu giới hạn. Việc nhận diện mọi kết luận pháp lý và không bỏ sót chúng vẫn dựa vào checker LLM. P được bắt buộc kiểm riêng.
- Cùng model có thể lặp sai lầm; giữ checker không có nghĩa mọi câu trả lời đều đúng, và bỏ nó cũng không làm câu trả lời đáng tin hơn.
- Trong lượt gần nhất chỉ có một checker sau một draft; không thấy một lần gọi ngữ nghĩa dư thừa cùng nhiệm vụ trên cùng nháp để có thể bỏ mà giữ kiểm chứng. Các kiểm Python chạy rất nhanh và không có lời gọi model riêng để bỏ.

## Hướng tối ưu đang kiểm chứng

Lượt sinh 137,798 giây có 9.445 reasoning token trong tổng 10.905 output token. Sinh nháp trước đó không bind mức suy luận; checker đã bind low từ trước. Đối chứng cấu hình low riêng cho generation trên cùng prompt, đầy đủ nguồn và giữ checker. Generation nhận token nội bộ để đo first_reasoning_ms/first_content_ms, vẫn ghép trọn JSON trước code validators/checker; không phát nháp cho user và không đổi transport checker. Non-streaming cũng có lượt nhanh, vì vậy không coi streaming là nguyên nhân chắc chắn hoặc bảo đảm tăng tốc. Tham số và mặc định nhà cung cấp model được mô tả tại [DeepSeek Thinking Mode](https://api-docs.deepseek.com/guides/thinking_mode/); hành vi qua gateway phải kiểm bằng request thật, không suy từ tài liệu rằng gateway chắc chắn áp dụng đúng.

Bằng chứng và giới hạn phép đo: `outputs/draft-performance-20261216/REPORT.md`. Symbol chính: `app/agents/qa_agent.py:_generate_node`, `_grounding_feedback`, `_draft_check_schema`; prompt ở `app/core/prompts.py:QA_GROUNDING_CHECK_PROMPT`.
