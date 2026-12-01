# QA workflow (LangGraph)

Đồ thị hỏi đáp trong `app/agents/qa_agent.py`.

```mermaid
flowchart TD
    S([START]) --> RT["retrieve: resolve Điều HĐ → tìm luật → bổ sung Điều luật theo chủ đề; memory"]
    RT -->|"context ok, or attempts exhausted"| GEN["generate"]
    RT -->|"weak or no context, attempts left"| RW["rewrite query"]
    RT -->|"no context, attempts exhausted"| RF["refusal"]
    RW --> RT
    GEN -->|"parsed ok"| RM["remember"]
    GEN -->|"parse failed, retries left"| GEN
    GEN -->|"parse failed, retries exhausted"| FIN["finalize"]
    RF --> E([END])
    RM --> E
    FIN --> E
```

## Evidence

Trong node `retrieve`, `_retrieve_contract_docs` ưu tiên Điều nêu trong câu hỏi qua `get_contract_chunks().get_text_by_clause` của đúng hợp đồng. `contract_clause_references` bỏ tham chiếu có tên văn bản luật; `ground_qa_retrieval_query` thêm nội dung Điều đã lấy được vào truy vấn luật. Câu không chỉ số Điều giữ truy vấn trước đó. Không thêm node/cạnh hoặc đổi retry/checkpointer; thí nghiệm trước/sau ở `evaluation/contract_eval_v2/README.md`.

Câu hỏi rà toàn hợp đồng được nhận diện từ câu hỏi gốc, kể cả sau rewrite: `_all_contract_docs` lấy mọi Điều theo thứ tự; `_whole_contract_articles` lấy đủ chủ đề của từng Điều. Chế độ này không cắt hợp đồng/ngữ cảnh luật ở 16.000 ký tự, từng Điều luật ở 1.200 ký tự hoặc giới hạn 14 Điều luật. Khi không lấy được các Điều hợp đồng, không fallback sang top-k: dùng nhánh rewrite/refusal hiện có. Câu hỏi riêng một Điều giữ giới hạn ngữ cảnh cũ. Văn bản dài có thể vượt giới hạn của nhà cung cấp LLM; lỗi vẫn đi qua retry/finalize hiện có, không tự bỏ phần cuối để sinh kết luận.

Vòng v3: `qa_evidence.augment_legal_evidence` nhận diện chủ đề trong phạm vi lao động, tra chính xác Điều qua repository và ghép văn bản không lặp/tràn Điều kế tiếp. Dùng luật được resolver chọn theo ngày; ánh xạ số Điều 2019 không dùng cho luật đời trước. Khi có `topic_anchor`, không chèn thêm blurb cố định lệch chủ đề. `_legal_evidence` ghi metadata các nguồn thực để đánh giá; không thay schema/API. Prompt phân biệt thiếu dữ kiện với thiếu luật, còn `_verified_contract_citations` xác minh số Điều hợp đồng ở đầu ra.

V4: retrieval bổ sung Điều 1 để hiểu bối cảnh, ưu tiên chỉ căn cứ cốt lõi khi đã có; thêm nguyên tắc thỏa thuận và quyền tiếp cận Tòa án ở các chủ đề phù hợp. Phép đo/cost v4 ở `docs/bo_test_hoi_dong/CAI_THIEN_V4_KET_QUA.md`.

Mã hiện tại đã bỏ lượt LLM kiểm chứng bản nháp theo quyết định ngày 24/11/2026 (`evaluation/contract_eval_v2/DECISIONS.md`); các số đo khi còn lượt này là lịch sử, cần đánh giá lại trên bộ hợp đồng mới trước khi công bố cho bản hiện tại.
`app/agents/qa_agent.py`: `_retrieve_node`, `_route_after_retrieve`, `_rewrite_query_node`, `_generate_node`, `_route_after_generate`, `_refusal_node`, `_remember_node`, `_finalize_node`; node và cạnh ở `_graph_builder`. Ngưỡng điểm: `Settings.similarity_threshold`; giới hạn: `_MAX_RETRIEVAL_ATTEMPTS`, `_MAX_GENERATE_RETRIES`.

## Giả định chưa xác minh
- Giá trị cụ thể của hai hằng giới hạn chưa được ghi lại ở đây.
