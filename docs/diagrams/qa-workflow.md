# QA workflow (LangGraph)

Đồ thị hỏi đáp trong `app/agents/qa_agent.py`.

```mermaid
flowchart TD
    S([START]) --> RT["retrieve: nhận diện bản sửa; tìm luật theo đề xuất hoặc Điều HĐ; memory"]
    RT -->|"context ok, or attempts exhausted"| GEN["generate"]
    RT -->|"weak or no context, attempts left"| RW["rewrite query"]
    RT -->|"no context, attempts exhausted"| RF["refusal"]
    RW --> RT
    GEN -->|"parsed ok"| RM["remember"]
    GEN -->|"parse/validation failed, retries left"| GEN
    GEN -->|"parse/validation failed, retries exhausted"| FIN["finalize"]
    RF --> E([END])
    RM --> E
    FIN --> E
```

## Evidence

Với bản sửa, `revision_review_context` giữ nội dung đề xuất từ lượt người dùng hiện tại hoặc lượt người dùng gần nhất khi hỏi tiếp; Khi người dùng nhắc “bản mới”/“bản đó”, lấy riêng một blockquote trong mục “Gợi ý câu chữ” của câu trả lời ngay trước; không lấy kết luận AI làm căn cứ. Nội dung mới người dùng cung cấp được ưu tiên; chỉ chọn giữa nhiều bản khi có đúng một bản ghi rõ Điều đang hỏi, không lấy bản của Điều khác. Truy vấn luật bám bản mới, không thêm nội dung bản gốc vào truy vấn. Topic anchor bổ sung riêng các chủ đề của Điều gốc đang thay thế để kiểm tra trước khi khuyên giữ nguyên; các lệnh cấm được đánh dấu trong ngữ cảnh. Prompt tách đánh giá bản mới khỏi nội dung cũ và không khuyên giữ nội dung bị luật cấm vì bố cục/cân bằng hợp đồng. `generate` nhận riêng bản đề xuất được bọc bằng `fence` và hướng dẫn đánh giá/căn cứ/link/gợi ý câu chữ. Thiếu nội dung đề xuất dùng nhánh clarification hiện có. Không đổi node/cạnh, retry, checkpointer hoặc schema API/SSE; không ghi đè hợp đồng hay báo cáo.

Khi kiểm tra bản sửa, không đưa câu trả lời AI/ký ức cũ vào prompt đánh giá mới. `_unsupported_revision_quantities` kiểm tra số lần/mức tiền/thời hạn trong mục gợi ý với dữ kiện người dùng và nguồn luật; nếu thêm ngưỡng chưa được cung cấp, không lưu bản nháp đó và dùng lại nhánh generate với feedback, trong giới hạn retry hiện có. Khi đã xác định bản gợi ý ở lượt trước nhưng LLM vẫn hỏi gửi lại câu chữ, không lưu câu hỏi thừa đó; dùng cùng nhánh generate với feedback yêu cầu đánh giá bản đã có.

Trong node `retrieve`, `_retrieve_contract_docs` ưu tiên Điều nêu trong câu hỏi qua `get_contract_chunks().get_text_by_clause` của đúng hợp đồng. `contract_clause_references` bỏ tham chiếu có tên văn bản luật; `ground_qa_retrieval_query` thêm nội dung Điều đã lấy được vào truy vấn luật. Câu không chỉ số Điều giữ truy vấn trước đó. Không thêm node/cạnh hoặc đổi retry/checkpointer; thí nghiệm trước/sau ở `evaluation/contract_eval_v2/README.md`.

Câu hỏi rà toàn hợp đồng được nhận diện từ câu hỏi gốc, kể cả sau rewrite: `_all_contract_docs` lấy mọi Điều theo thứ tự; `_whole_contract_articles` lấy đủ chủ đề của từng Điều. Chế độ này không cắt hợp đồng/ngữ cảnh luật ở 16.000 ký tự, từng Điều luật ở 1.200 ký tự hoặc giới hạn 14 Điều luật. Khi không lấy được các Điều hợp đồng, không fallback sang top-k: dùng nhánh rewrite/refusal hiện có. Câu hỏi riêng một Điều giữ giới hạn ngữ cảnh cũ. Văn bản dài có thể vượt giới hạn của nhà cung cấp LLM; lỗi vẫn đi qua retry/finalize hiện có, không tự bỏ phần cuối để sinh kết luận.

Vòng v3: `qa_evidence.augment_legal_evidence` nhận diện chủ đề trong phạm vi lao động, tra chính xác Điều qua repository và ghép văn bản không lặp/tràn Điều kế tiếp. Dùng luật được resolver chọn theo ngày; ánh xạ số Điều 2019 không dùng cho luật đời trước. Khi có `topic_anchor`, không chèn thêm blurb cố định lệch chủ đề. `_legal_evidence` ghi metadata các nguồn thực để đánh giá; không thay schema/API. Prompt phân biệt thiếu dữ kiện với thiếu luật, còn `_verified_contract_citations` xác minh số Điều hợp đồng ở đầu ra.

V4: retrieval bổ sung Điều 1 để hiểu bối cảnh, ưu tiên chỉ căn cứ cốt lõi khi đã có; thêm nguyên tắc thỏa thuận và quyền tiếp cận Tòa án ở các chủ đề phù hợp. Phép đo/cost v4 ở `docs/bo_test_hoi_dong/CAI_THIEN_V4_KET_QUA.md`.

Mã hiện tại đã bỏ lượt LLM kiểm chứng bản nháp theo quyết định ngày 24/11/2026 (`evaluation/contract_eval_v2/DECISIONS.md`); các số đo khi còn lượt này là lịch sử, cần đánh giá lại trên bộ hợp đồng mới trước khi công bố cho bản hiện tại.
`app/agents/qa_agent.py`: `_retrieve_node`, `_route_after_retrieve`, `_rewrite_query_node`, `_generate_node`, `_route_after_generate`, `_refusal_node`, `_remember_node`, `_finalize_node`; node và cạnh ở `_graph_builder`. Ngưỡng điểm: `Settings.similarity_threshold`; giới hạn: `_MAX_RETRIEVAL_ATTEMPTS`, `_MAX_GENERATE_RETRIES`.

## Giả định chưa xác minh
- Giá trị cụ thể của hai hằng giới hạn chưa được ghi lại ở đây.
