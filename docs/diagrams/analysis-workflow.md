# Analysis workflow (LangGraph)

Đồ thị supervisor trong `app/agents/workflow.py`. Giải thích: [`../ARCHITECTURE.md`](../ARCHITECTURE.md).

Trước đồ thị, upload ảnh chạy `document/parser.py`: xử lý EXIF/nền trắng → OCR xám → thử nhị phân nếu độ tin cậy thấp → chọn toàn bộ lượt đọc có điểm tốt hơn và giữ độ phủ. Node `extract` không chấp nhận năm bị cắt còn 3 chữ số; ngày LLM bổ sung phải có trong nguồn, tránh chọn hiệu lực luật theo ngày OCR sai. Các bước này không thêm node, retry hay checkpoint vào đồ thị.

`judge_clause` gửi thêm bối cảnh công việc dưới thẻ dữ liệu hợp đồng. Với căn cứ được ghép toàn Điều, ngữ cảnh liệt kê path từng khoản và bước ground dùng chunk nguồn thật tương ứng, thay vì luôn trỏ khoản đầu tiên.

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
