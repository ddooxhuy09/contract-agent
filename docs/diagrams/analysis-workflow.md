# Analysis workflow (LangGraph)

Vòng v8 giữ nguyên đồ thị và ngân sách retry. Bổ sung nguồn giải thích hợp đồng Điều 404; với câu BHXH khẳng định đơn thuần đã kiểm nguyên văn và nguồn, nhận xét suy diễn loại trừ thời gian được giữ thành góp ý `info/gop_y`, không đổi thành xác nhận sạch. Điều khoản có miễn/ngừng đóng, mức đóng hoặc nhiều nghĩa vụ không đi qua quy tắc này. Nhận xét bị bác về nội dung dùng lời nhắc sửa suy luận riêng. Raw model và kết quả bộ kiểm lưu tách; C028 ổn định 3/3 theo rubric chỉ xét Điều 2, không xác nhận cả báo cáo hợp đồng.

Vòng hồi quy v7 bổ sung kiểm nhận xét loại trừ theo giai đoạn: một cam kết trong thời gian đầu không tự mang nghĩa ngoài thời gian đó ngừng thực hiện. Nhận xét vi phạm dựa trên suy diễn này phải sửa trong hai lần thử hiện có; hết lượt vẫn sai thì chưa kiểm. Câu ngừng/không thực hiện thật và các hành vi khác không bị tự động bỏ. C028 hiện còn chưa kết luận, không được tính là đã sửa hoàn toàn. Không đổi node/cạnh hoặc schema API.

Vòng v6 bổ sung kiểm chứng nhận xét giữ giấy tờ với điều kiện trả ngay sau đối chiếu; vi phạm khác và trường hợp giữ kéo dài vẫn được kiểm. Nhận xét mâu thuẫn nguyên văn phải sửa trong hai lần thử hiện có; hết lượt vẫn sai thì chưa kiểm, không coi sạch tự động. Không đổi schema API, node/cạnh hoặc retry budget.

Sửa 07/12/2026 trong bước hiện có: kiểm phủ định cho dấu hiệu chấm dứt vì thai sản và đặt cọc bảo đảm HĐLĐ; prompt yêu cầu phân biệt xuất trình/đối chiếu với giữ giấy tờ, không tự thêm ý “chỉ/duy nhất” cho thỏa thuận theo giai đoạn. Kết quả đo lưu cả lỗi còn lại; C026 chưa được xử lý đúng ở lượt đầu. Không đổi node/cạnh hay ngân sách retry.

Đồ thị supervisor trong `app/agents/workflow.py`. Giải thích: [`../ARCHITECTURE.md`](../ARCHITECTURE.md).

Sau khi có kết quả từng Điều, `_finalize` rà lại mọi `legal_citations` ở risk/finding và căn cứ, không chỉ các văn bản ở pre-pass. Snapshot ghi nguồn chưa xác minh và các điều khoản chịu ảnh hưởng; hết hiệu lực từng phần tra ngày ở tổ tiên của evidence path. Giao diện chỉ hiển thị một dòng nguồn luật sắp thay đổi và ngày tương ứng; không có tác vụ nền hay hộp thông báo.

Trước đồ thị, upload ảnh chạy `document/parser.py`: xử lý EXIF/nền trắng → OCR xám → thử nhị phân nếu độ tin cậy thấp → chọn toàn bộ lượt đọc có điểm tốt hơn và giữ độ phủ. Node `extract` không chấp nhận năm bị cắt còn 3 chữ số; ngày LLM bổ sung phải có trong nguồn, tránh chọn hiệu lực luật theo ngày OCR sai. Các bước này không thêm node, retry hay checkpoint vào đồ thị.

`judge_clause` gửi thêm bối cảnh công việc dưới thẻ dữ liệu hợp đồng. Với căn cứ được ghép toàn Điều, ngữ cảnh liệt kê path từng khoản và bước ground dùng chunk nguồn thật tương ứng, thay vì luôn trỏ khoản đầu tiên.

Trong cùng node, `evaluate_clause` ưu tiên Điều BLLĐ được dẫn rõ, giữ nguồn của các văn bản khác khi bổ sung topic anchor và tìm riêng văn bản bảo vệ dữ liệu cá nhân. Không cắt giữa toàn văn Điều hợp đồng hoặc nguồn luật đã chọn. `_judgement_feedback` yêu cầu `contract_quote` có trong dữ liệu gốc và đối chiếu `missing_content` với điều khoản/điều dẫn chiếu/bối cảnh; nhận xét sai phải sửa trong số lượt thử sẵn có, vẫn sai thì đi nhánh chưa kiểm hiện có. Grounding strict chỉ nhận nguồn có vị trí và trích đoạn nhất quán, đúng ngày đối chiếu; không có nguồn xác minh thì trả giới hạn kiểm chứng thay kết luận, hành động hoặc bản sửa chưa có căn cứ. Không đổi node/cạnh, API hoặc ngân sách retry.

Điều khoản sở hữu trí tuệ tìm riêng luật gốc và các luật sửa đổi bằng tên đầy đủ; nguồn ghép Điều từ truy hồi thông thường cũng giữ path từng khoản. Với quyền đơn phương chấm dứt, bổ sung nguồn Điều 35/36 và chặn nhận xét buộc liệt kê lại luật khi đã giới hạn trường hợp/trình tự theo pháp luật. Pre-pass chỉ đề xuất văn bản thay thế khớp tên văn bản chính; nếu quan hệ corpus trỏ sang luật khác đối tượng, giữ trạng thái cần xác minh thay vì khẳng định hết hiệu lực hoặc tự thay căn cứ.

Chốt kiểm tra cũng bác nhận xét chỉ yêu cầu chép lại thời hạn/thủ tục/mức luật (ví dụ Điều 29 về tạm chuyển công việc). Nhận xét thiếu nội dung phải có `contract_requirement_quote` trích nguyên văn nguồn yêu cầu ghi nội dung trong hợp đồng, được so lại với nguồn đã truy hồi. Thiếu nội dung bắt buộc thật vẫn giữ phân loại `thieu_noi_dung`; không đổi nhãn để tránh kiểm tra. Nguồn quyền tác giả lấy trực tiếp Điều 19/20/39 của Luật SHTT 50/2005/QH11 cùng nguồn sửa đổi; không áp số Điều này cho văn bản kế nhiệm.

Completeness đối chiếu giá trị định danh trên toàn văn gốc trước khi che PII, có trạng thái `can_xac_minh` nếu đầu vào chỉ còn token. Checklist ghi nguồn kiểm tra/tên trường được che, không sao chép thêm PII. `PiiVault` giữ token có sẵn tách khỏi token thực sự tạo từ giá trị gốc; các lời gọi LLM nhận manifest token đã tạo để phân biệt dữ liệu che với nội dung không có. Không đổi node/cạnh hoặc retry/checkpointer.

```mermaid
flowchart TD
    S([START]) --> SUP{"supervisor"}
    SUP -->|"plan extract"| EX["extract: parse_contract"]
    EX --> SUP
    SUP -->|"plan evaluate"| EV
    subgraph EV["evaluate subgraph"]
        DET["deterministic: red-flags, completeness, preamble"]
        DET -->|"Send per clause"| J["judge_clause: evaluate_clause, parallel"]
        DET -->|"nothing to judge"| AGG["aggregate"]
        J --> AGG
    end
    EV --> SUP
    SUP -->|"plan review"| RV["review: human gate"]
    RV --> E([END])
    SUP -->|"plan end"| E
```

Quy tắc của `_supervisor_node` theo thứ tự: chưa extract → `extract`; extract lỗi tạm thời và còn ngân sách retry → `extract` lại; có điều khoản và chưa evaluate → `evaluate`; còn lại, `review_mode` → `review`, ngược lại → `end`.

## Evidence
`app/agents/workflow.py`: `_build_extract_subgraph`, `_build_evaluate_subgraph`, `_build_review_subgraph`, `_supervisor_node`, `_route_by_plan`, `_fan_out`, `_deterministic_node`, `_judge_clause_node`, `_aggregate_node`, `_review_node`; cạnh `add_edge` / `add_conditional_edges` ở dòng 220-308.

## Giả định chưa xác minh
- Nhánh "nothing to judge" của `_fan_out` (`Send("aggregate", state)`, dòng ~250) suy từ một dòng; chưa đọc đầy đủ điều kiện.
- Cơ chế dừng/tiếp tục trong `_review_node` chưa được đọc nên chỉ vẽ là "human gate".

## Đầu vào và đầu ra theo phiên bản

`extract_job_context` giữ cả phần “Bối cảnh”/“Điều kiện áp dụng”, gồm mức lương và điều kiện đối tượng đã nêu. Trong `evaluate_clause`, nguyên văn Điều dẫn truy xuất, bối cảnh chỉ bổ sung phạm vi; không lấy từ khóa của phần bối cảnh thay cho chủ đề Điều đang kiểm. Làm thêm khi mang thai ưu tiên nguồn bảo vệ đặc biệt trước nguồn làm thêm chung.

Khi có yêu cầu phân loại phát hiện (cấu hình, topic anchor hoặc rule hint), `_judge` kiểm tra cả nhãn `loai`, không chỉ `severity`. Thiếu/không nhất quán nhãn dùng lại đúng số lần thử sẵn có; vẫn lỗi thì `JudgeUnparsable` đi vào cơ chế chưa kiểm hiện có. Nhãn thiếu nội dung/góp ý có thể dùng `info`; không được giấu `vi_pham` dưới mức này. Đồ thị và giới hạn retry không đổi.

Luồng node/cạnh không đổi. Phân tích từ một đề xuất đã duyệt chạy trên văn bản và chunk/vector của bản ứng viên, không đọc nhầm bản hiện hành qua repository. Sau graph, use case mới công bố snapshot và chuyển con trỏ hiện hành bằng CAS. Phân tích lại cùng văn bản tạo report snapshot mới; checkpoint review giữ version ID từ lúc tạo draft và từ chối lưu nếu bản hợp đồng đã thay đổi. Bản gốc và báo cáo cũ không bị ghi đè.
