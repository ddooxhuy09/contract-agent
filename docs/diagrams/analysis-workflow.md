# Analysis workflow (LangGraph)

Đồ thị supervisor trong `app/agents/workflow.py`. Giải thích: [`../ARCHITECTURE.md`](../ARCHITECTURE.md).

Sau khi có kết quả từng Điều, `_finalize` rà lại mọi `legal_citations` ở risk/finding và căn cứ, không chỉ các văn bản ở pre-pass. Snapshot ghi nguồn chưa xác minh và các điều khoản chịu ảnh hưởng; hết hiệu lực từng phần tra ngày ở tổ tiên của evidence path. Giao diện chỉ hiển thị một dòng nguồn luật sắp thay đổi và ngày tương ứng; không có tác vụ nền hay hộp thông báo.

Trước đồ thị, upload ảnh chạy `document/parser.py`: xử lý EXIF/nền trắng → OCR xám → thử nhị phân nếu độ tin cậy thấp → chọn toàn bộ lượt đọc có điểm tốt hơn và giữ độ phủ. Node `extract` không chấp nhận năm bị cắt còn 3 chữ số; ngày LLM bổ sung phải có trong nguồn, tránh chọn hiệu lực luật theo ngày OCR sai. Các bước này không thêm node, retry hay checkpoint vào đồ thị.

`judge_clause` gửi thêm bối cảnh công việc dưới thẻ dữ liệu hợp đồng. Với căn cứ được ghép toàn Điều, ngữ cảnh liệt kê path từng khoản và bước ground dùng chunk nguồn thật tương ứng, thay vì luôn trỏ khoản đầu tiên.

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
