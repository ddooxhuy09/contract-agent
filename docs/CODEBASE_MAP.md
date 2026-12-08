# Bản đồ mã nguồn

Hồi quy nút kiểm tra câu chữ Điều 3: `_asks_contract_writing_only` nhận động từ ghi/chép/nêu theo ranh giới từ, tránh khớp `ghi` trong `thất nghiệp`. `_linked_legal_citations.check_article` chỉ xét số Điều phía sau mã nguồn nếu mã đặt ngay trước nhãn Điều, không mượn số Điều từ nhận định kế tiếp. Test: `test_qa_answer_calibration.py`, `test_qa_citation_drafting.py`; vẫn kiểm nguồn sai và giữ grounding/retry như trước.

Hồi quy lỗi “tôi muốn sửa chế độ bảo hiểm cụ thể hơn nữa”: `revision_review_context` yêu cầu có câu chữ hoặc ý định kiểm/đánh giá bản sửa; mong muốn soạn mới không tự trở thành `_revision_context`, kể cả khi xét chuỗi hỏi tiếp. `augment_insurance_evidence` bổ sung nguồn chi tiết cho yêu cầu soạn bảo hiểm khi đã có Điều 168 BLLĐ làm căn cứ quan hệ lao động. Giữ nguyên giới hạn retry và checker; test trong `test_qa_revision.py`, `test_qa_attachment_scope.py`, `test_qa_insurance_rates.py`.

Trong `_generate_node`, “cụ thể” và “chi tiết” đều giữ yêu cầu soạn chi tiết, không bị ghi chú phương án sửa chung ghi đè. Số Điều dạng nhãn `Điều 3` từ mô hình được chuẩn hóa thành `3` trước kiểm/lưu proposal; validator `prepare_change` tại tầng ứng dụng vẫn kiểm số Điều, tiêu đề và toàn văn như trước. `test_qa_attachment_scope.py` kiểm chuẩn hóa cùng JSON/SSE và persistence.

Hồi quy log lỗi `proposals=None` rồi `answer="..."`: `_generate_node` chuẩn hóa `proposals` vắng/null thành `[]` chỉ ở nhánh giải thích trực tiếp. Nhánh soạn/kiểm sửa vẫn kiểm cấu trúc đề xuất và lưu `_rejected_draft` khi lỗi để lượt sửa có câu chữ thực tế. Không đổi checker, graph hoặc retry; `test_qa_explanation_scope.py` kiểm cả JSON/SSE, nguồn, checkpoint và bộ nhớ.

Hồi quy câu “nghỉ chăm vợ bầu ... dùng phép”: `qa_evidence._TOPICS` nhận cách nói dùng/trừ/sử dụng phép để lấy Điều 113/115 thật từ kho; `test_qa_evidence.py` kiểm ba biến thể. Planner và checker phân biệt đang mang thai với sinh con/chăm con ốm. Prompt giải thích và ghi chú cuối payload của `_generate_node` ưu tiên trả lời trực tiếp lựa chọn được hỏi, rồi giải thích ngắn theo nguồn.

Chat diễn giải: `QA_DIRECT_LEGAL_SYSTEM_PROMPT` và `_QA_SYSTEM_TASK` yêu cầu trả lời trực tiếp trước rồi giải thích bằng đoạn văn ngắn. Stream: `llm_client.VilaoChatModel._astream` đọc SSE provider; `ainvoke_masked(on_partial_json=...)` khôi phục PII trên JSON từng phần. `_generate_node` phát nội dung nháp qua LangGraph custom stream; `stream_answer_events` chuyển thành SSE `answer` (snapshot văn bản, rỗng để xóa nháp bị loại), giữ `step`/`done`/`error`. `ChatTab` hiển thị nháp có `aria-busy`, thay bằng bản cuối cùng; checker, retry, checkpoint/history chỉ nhận bản đã đạt như trước. Test: `test_qa_streaming.py`, `test_qa_self_correct.py`.

LLM mặc định: `LLM_PROVIDER=vilao`, `VILAO_API_KEY`, `VILAO_MODEL=chib/deepseek-v4.1-flash`. `agents/llm_client._vilao_model` cache `VilaoChatModel` theo JSON mode; model dùng httpx/LangChain sẵn có để gọi đúng `https://api.vilao.ai/v1/chat/completions` đồng bộ/bất đồng bộ. `get_chat_model` đổi cap riêng request thành `max_tokens` cho Vilao và dùng JSON object mode (schema Groq không gửi sang DeepSeek); backend vẫn kiểm căn cứ và điều kiện. API provider `standard`/alias cũ, PII, retry, SSE và checkpointer giữ nguyên. HTTP sync/async và key riêng: `test_llm_retry.py`, `test_qa_groq_payload.py`. `.env` cũ cần tự đặt `LLM_PROVIDER=vilao`; không đổi key thật trong repository.

Hồi quy hỏi tiếp mức đóng bảo hiểm: `query_rewrite.is_qa_followup` nhận câu hỏi mức/tỷ lệ bị lược chủ đề (kể cả “đóng tối ta bao nhiêu phần trăm”), dùng câu hỏi người dùng gần nhất qua `qa_followup_context`; câu nêu rõ chủ đề mới vẫn độc lập. `augment_qa_retrieval_query` giữ chủ đề kể cả khi không có topic booster. Test: `test_qa_query_rewrite.py`, `test_qa_insurance_followup.py` kiểm JSON/SSE, rewrite, grounding và history/memory bằng nguồn giả lập; không đổi API, graph, retry hoặc schema bộ nhớ.

Mức đóng thực tế: `_retrieve_node` gọi `qa_evidence.augment_insurance_evidence` bằng focus đã giải quyết câu nối tiếp; tra Điều 2/31/33/34 của VBHN BHXH 19/VBHN-VPQH ngày 12/02/2026 (hoặc Luật 41/2024), Điều 6 NĐ188/2025, Điều 4/5/7 NĐ374/2025, Điều 4/5 NĐ58/2020 và Điều43 NĐ158/2025. Dùng repository hiện có, xác minh định danh và hiệu lực, giữ provenance khoản/điểm cùng các nguồn khác; không ghi cứng tỷ lệ hoặc kết luận. Prompt tách mức thực đóng khỏi trần, phần NSDLĐ/NLĐ và căn cứ lương. `test_qa_insurance_rates.py` kiểm câu gốc/câu phần trăm, nguồn không phù hợp và ngày hiệu lực. Bản hợp nhất BHXH local `congbao_468972` được nạp bằng use case ingest từ Công báo; artifact nguồn ở `outputs/insurance_retrieval_20261208/`.

Khi có nguồn thực đóng, helper bỏ Điều13 Luật BHYT/Điều33 Luật Việc làm chỉ nêu trần khỏi câu hỏi mức thực tế, vẫn giữ nếu hỏi trần/tối đa/tối thiểu. `_generate_node` lưu nháp bị từ chối do trích dẫn/checker vào `_rejected_draft` để lượt sửa hiểu đúng phản hồi; `_qa_input` reset trường này, history/memory chỉ nhận bản đạt. `QA_GROUNDING_CHECK_PROMPT` yêu cầu `issues` chỉ chứa lỗi cần sửa, nhận diễn đạt tương đương và không bắt liệt kê nhóm chủ thể không liên quan câu hẹp. Test: `test_qa_insurance_rates.py`, `test_qa_citation_drafting.py`.

Hồi quy hỏi tiếp về phép năm: `query_rewrite.qa_followup_context` lấy chuỗi câu hỏi người dùng tới câu độc lập gần nhất, bỏ envelope đính kèm và câu trả lời AI. `is_qa_followup` nhận “nhưng mà … thì sao?”. `qa_agent._retrieve_node`, `_generate_node`, `_grounding_feedback` cùng nhận ngữ cảnh đó; câu hỏi làm rõ không còn bỏ qua kiểm chứng phạm vi. `qa_evidence` nhận nghỉ cưới/phép năm/nghỉ việc riêng trước nhóm thai sản. Test: `test_qa_leave_followup.py`; không đổi API/SSE, graph hoặc ngân sách retry.

Sửa kiểm chứng Điều 5: `_retrieve_node` luôn giữ Điều hợp đồng được nêu rõ nếu đã lấy được nguyên văn; `_linked_legal_citations(contract_articles=...)` không dùng số Điều hợp đồng làm số Điều luật. Thảo luận phương án mới dùng `QA_DISCUSSION_DRAFT_SYSTEM_PROMPT`, không chung prompt kiểm bản sửa. `_draft_check_schema` tạo schema phẳng cho Groq (không anyOf gây lỗi discriminator), bắt buộc `proposal_claims.Pn`, `conditions_preserved`, `contract_facts_supported`; backend vẫn kiểm ID phần nguồn thuộc đúng Lx. `_generate_node` chặn làm mất khoản số trong bản thay toàn Điều và trình tự hòa giải không giữ ngoại lệ; feedback đặt cuối payload. Test: `test_qa_attachment_scope.py`, `test_qa_groq_payload.py`, `test_qa_revision.py`; kiểm chứng mô hình thật/Postgres bằng dữ liệu giả lập, dọn checkpoint UUID thử riêng.

Payload/attachment QA: `query_rewrite.split_qa_turn` tách envelope UI khỏi yêu cầu; `_retrieve_node`, `_rewrite_query_node`, `_revision_messages`, generate và checker dùng đúng phần yêu cầu, trong khi `_qa_input.messages` và history giữ nguyên bản gốc. Trích đoạn báo cáo đã có `report_context.item` không được đưa lặp vào prompt. `_grounding_feedback(require_coverage=...)` chỉ yêu cầu bao phủ mọi phần nguồn ở câu hỏi luật chung; bản soạn vẫn kiểm chứng từng nhận định/proposal. `llm_client.get_chat_model(max_completion_tokens=...)` bind cap riêng request Groq, checker dùng 8192 và không đổi cached defaults/caller khác. Hồi quy: `test_qa_attachment_scope.py` (JSON/SSE, proposal, lỗi checker và lưu cuối), `test_qa_groq_payload.py` (wire payload SDK, không mạng/khóa thật).

QA kiểm đầy đủ nguồn: planner trả `resolved_question` như cách diễn đạt câu hỏi (không là dữ kiện/luật), truyền cho cả generate và `_grounding_feedback`. Câu hỏi giải thích pháp luật hẹp dùng `QA_DIRECT_LEGAL_SYSTEM_PROMPT` cả khi đã chọn được Điều HĐ liên quan, không kèm hướng dẫn soạn hợp đồng; `cited_clauses` chỉ chứa Điều HĐ thực sự được dùng. Hồi quy JSON/SSE, kiểm chứng nguồn và lưu lịch sử: `test_qa_explanation_scope.py`. `_legal_provisions` là state nội bộ theo path khoản/điểm, cắt phần tràn sang khoản sau; checker phải kiểm mỗi phần của nguồn được viện dẫn đúng một lần (`provision_checks`). Nhận định gắn `claim_id` với `provision_ids` thuộc đúng nguồn; thiếu nhóm liên quan hoặc sai ID trả feedback qua vòng sửa hiện có. Không đổi API/SSE, graph hay retry.

Hồi quy log nghỉ tang lễ 15:48: `qa_evidence.complete_legal_articles` ghép đủ Điều theo `doc_id`/path của nguồn đã truy hồi, dùng `evidence_chunks` có sẵn hoặc repository; áp dụng cả seed và GraphRAG/labor_scope fallback trước chọn anchor. Tái dùng `_article_text` để gộp chồng lặp, bỏ Điều kế tiếp và giữ provenance từng khoản/điểm. Planner chuẩn hóa cách nói đời thường nhưng không đoán số Điều; QA hỏi chung trình bày các trường hợp có căn cứ. `test_qa_evidence.py` và `test_qa_turn_grounding.py` bao phủ nguồn thiếu khoản 1, câu hỏi tang lễ, JSON/SSE và đáp án cuối đã lưu.

Chọn ngữ cảnh QA: `_general_legal_query(question, provider, contract_docs)` trả các số Điều ứng viên liên quan đã xác minh (`relevant_contract_clauses`), không nhận số Điều bịa. `_retrieve_node` chỉ đưa các Điều được chọn vào câu trả lời hẹp; planner lỗi dùng lookup luật gốc và ngữ cảnh hợp đồng chưa xác định, không khôi phục toàn bộ Điều không liên quan. `_rewrite_query_node` xóa plan để lập lại với ứng viên mới. `_grounding_feedback` kiểm `claim_id` theo các dòng A/P và trích đoạn nguyên văn có thứ tự trong đúng Lx; không bắt mô hình chép lại câu nhận định. Không thay graph/retry/schema API/SSE.

Hồi quy log 15:28: `_general_legal_query` xác nhận `use_report_context` chỉ với boolean true khi câu hỏi yêu cầu báo cáo; `_generate_node` không tự đưa summary rủi ro cũ vào prompt. Blurb luật bổ sung chỉ dựa trên câu hỏi/Điều được hỏi (toàn hợp đồng chỉ khi rà toàn bộ). `_grounding_feedback` yêu cầu `in_scope=true` bên cạnh căn cứ: kết luận khác chủ đề bị trả về vòng sửa ngay cả khi có nguồn. `_retrieve_node` vẫn tra luật trước khi từ chối rà toàn bộ vì thiếu hợp đồng. `test_qa_turn_grounding.py` chạy cả JSON/SSE, đọc lại checkpoint/history và kiểm chỉ ghi nhớ bản sửa cuối.

QA 08/12/2026: `query_rewrite.is_qa_followup` chỉ cho phép lịch sử giải quyết tham chiếu rõ, không dựa vào độ ngắn hay việc câu hỏi có chữ “đúng luật”. `qa_agent._retrieve_node` dùng planner tên luật cho cả câu hỏi có hợp đồng, giữ nguồn semantic khi bổ sung topic anchor; không nạp ký ức cho câu mới. `_generate_node` bỏ history cho câu độc lập và gọi `_grounding_feedback` kiểm tra nhận định/đề xuất với nguồn hiện tại trước khi lưu. Kiểm chứng lỗi hoặc JSON sai dùng retry/finalize hiện có; không đổi API/SSE, node/cạnh hoặc ngân sách retry. Test: `test_qa_turn_grounding.py`, `test_qa_query_rewrite.py`.

Tra cứu nhanh "sửa gì ở đâu". Tên symbol lấy từ mã hiện tại; tra chi tiết bằng Serena `find_symbol`, đừng đọc cả file. Hiểu hệ thống: [`ARCHITECTURE.md`](ARCHITECTURE.md).

## Thư mục gốc

| Đường dẫn | Vai trò |
|---|---|
| `app/` | Backend FastAPI |
| `frontend/` | React/Vite (`src/App.jsx`, `api.js`, `AuthContext.jsx`, `components/`, `lib/`, `content/`) |
| `scripts/` | Nạp corpus, backfill, restore DB, audit, crawl (`crawl_vbpl/`) |
| `tests/` | `unit/`, `integration/test_api.py`, `evaluation/`, `fixtures/` |
| `evaluation/` | Benchmark (`benchmark/v04/`), gold set (`gold/`), v1 đóng băng (`contract_eval_v1/`), thí nghiệm dev đối chứng và audit (`contract_eval_v2/`); xem `evaluation/README.md` |
| `evaluation/defense_candidate_20261203/` | Bộ ứng viên 54 tình huống / 108 câu để duyệt trước inference: `PREVIEW.md`, input không gold, nhãn đề xuất và hai phiếu duyệt. Chưa có gold cuối; chưa bao phủ toàn hợp đồng/OCR |
| `evaluation/contract_binary_48/`, `evaluation/external/alqac2024/` | Bộ nhị phân 48 điều khoản lao động và private test ALQAC 2024 100 câu; generator `dual_benchmark.py`, chấm `dual_judge.py`, rà hiệu lực `temporal_audit.py`, báo cáo `dual_report.py`. Kết quả riêng ở `outputs/defense_eval_20261206/`; nhãn AI chưa được chuyên gia xác nhận |
| `evaluation_results/`, `data/` | Kết quả và dữ liệu cục bộ; không đọc/index |
| `schema.sql` | Schema Postgres (nạp lúc khởi động) |
| `docker-compose.yml`, `Dockerfile`, `docker/` | Triển khai (postgres, api, frontend) |
| `.env.example` | Mẫu cấu hình: mặc định Vilao qua `VILAO_API_KEY`/`VILAO_MODEL`, Groq tùy chọn qua `GROQ_API_KEY`; chunking qua `EMBEDDING_MAX_SEQ_LENGTH`, DB host theo `POSTGRES_PORT`; `.env` thật chỉ ở local |

## `app/` theo lớp

| Gói | Nội dung chính |
|---|---|
| `main.py` | `lifespan` (khởi tạo), `health`, CORS, mount `frontend/dist` |
| `api/` | `routes.py` (16 route dưới `/api/v1`), `deps.py` (`get_current_user_id`, `get_container_dep`), `login_throttle.py` (giới hạn đăng nhập sai, trong bộ nhớ) |
| `application/use_cases/` | `auth.py` (`RegisterUser`, `LoginUser`), `contracts.py` (`UploadContract`, `AnalyzeContract`, `ResumeAnalysisReview`, `ListContracts`, `ChatWithContract`, `GetChatHistory`, `GetChatStates`, `RewindChat`), `legal_ingest.py` (`IngestLegalDocument`), `legal_graph.py` (`BrowseLegalGraph`) |
| `domain/` | `entities/`, `ports/repositories.py`, `ports/services.py`, `errors.py` |
| `schemas/contract.py` | Pydantic: request/response, `ContractAnalysis`, `Clause`, `RiskItem`, `LegalCitation` |
| `core/` | `settings.py` (`Settings`, `get_settings`), `logging.py` (`logger`), `prompts.py`, `dates.py` (`parse_as_of`), `masking.py` (`PiiVault`, `mask_for_log`: che dữ liệu cá nhân trước LLM và trong log), `prompt_guard.py` (`fence`, `looks_like_prompt_injection`) |
| `document/` | `parser.py` (`parse_document`, `parse_pdf` (OCR trang không có lớp chữ ở 300 DPI), `parse_image`, `_ocr_image`, `_ocr_candidate`: Tesseract `vie` local, EXIF/nền trắng, chọn giữa lượt xám và nhị phân theo độ tin cậy + độ phủ), `chunker.py` (`chunk_by_clause`) |
| `vectorstore/retriever.py` | `retrieve_contract`, `retrieve_legal`, `format_legal_context` (cầu nối agents → search) |
| `agents/` | Xem bảng dưới |
| `infrastructure/` | Adapter; xem bảng dưới |

### `agents/`

| File | Việc |
|---|---|
| `workflow.py` | Đồ thị phân tích: `run_analysis_workflow`, `run_analysis_workflow_review`, `resume_analysis_review`; node `_supervisor_node`, `_extract_node`, `_deterministic_node`, `_judge_clause_node`, `_review_node` |
| `qa_agent.py` | Đồ thị hỏi đáp: `answer_question`, `stream_answer_events`, `get_state_history`, `rewind_state`, `get_conversation_history`; `_retrieve_contract_docs` lấy Điều được hỏi; rà toàn hợp đồng qua `_all_contract_docs`/`_whole_contract_articles`, không cắt ngữ cảnh hoặc fallback sang top-k khi thiếu các Điều |
| `qa_evidence.py` | `topic_articles`, `augment_legal_evidence`: chọn Điều luật theo chủ đề lao động, lấy văn bản thật qua repository, ghép đúng Điều và giữ `evidence_chunks`/`evidence_paths` từng khoản để format ngữ cảnh + ground trích dẫn đúng nguồn; `augment_ip_evidence` bổ sung Điều 19/20/39 đúng Luật SHTT 50/2005/QH11, giữ nguồn sửa đổi. Không quyết định nhãn vi phạm. `risk_flagger._judgement_feedback` so `contract_requirement_quote` với luật truy hồi trước khi nhận kết luận thiếu nội dung phải ghi trong hợp đồng |
| `clause_parser.py` | `parse_contract` (LLM trích xuất điều khoản) |
| `risk_flagger.py` | `evaluate_clause` (LLM + RAG cho một điều khoản; điều khoản chứa câu lệnh nhắm vào AI được báo rủi ro, không gửi LLM); ưu tiên Điều BLLĐ được dẫn rõ, giữ nguồn khác khi bổ sung topic anchor, truy hồi riêng dữ liệu cá nhân; `_judgement_feedback` kiểm trích nguyên văn và nhận xét thiếu nội dung trong tối đa hai lần gọi; grounding strict chặn nhận xét/bản sửa không có nguồn xác minh. Chỉ verdict bác bỏ nhất quán mới hạ cảnh báo quy tắc; log `Rule verdict accepted` |
| `labor_red_flags.py` | Pattern xác định cho điều khoản trái luật lao động: `check_labor_red_flags`, `skip_llm_clause_numbers` |
| `labor_completeness.py` | Nội dung bắt buộc Điều 21 BLLĐ: `check_labor_completeness`; phân biệt vắng mặt/chưa đủ/đã đề cập, tách BHXH–BHYT–BHTN; ghi chú riêng tính hợp pháp của điều khoản loại trừ |
| Đối chiếu PII với bản gốc | `labor_completeness.py`: giá trị định danh, phạm vi NLĐ, `can_xac_minh` khi chỉ có token; `core/masking.py`: token manifest không chứa giá trị gốc; `agents/llm_client.py`: thông báo che dữ liệu cho LLM |
| `preamble_citations.py` | Kiểm tra phần "Căn cứ…": `check_preamble_citations`; truyền tên, loại, ngày ban hành để phân biệt văn bản trùng số hiệu, giữ danh tính khi tra cứu thay đổi sau ký. Tạo `revised_clause` để copy khi các căn cứ được xác minh; văn bản thay thế phải có quan hệ thay thế rõ ràng, khớp tên văn bản chính (`_instrument_subject`), mới hơn, duy nhất và còn hiệu lực tại ngày đối chiếu. Quan hệ khác đối tượng → báo dữ liệu hiệu lực mâu thuẫn, không khẳng định hết hiệu lực toàn bộ hay đoán văn bản thay thế |
| `legal_citations.py` | Chuẩn hóa/ground trích dẫn: `resolve_legal_citations`, `ground_citations` |
| `effectivity.py` | `evaluate_document_effectivity`, `citation_status_for_labor` |
| `legal_alerts.py` | `scan_legal_alerts`: toàn bộ citation ở risk/finding + căn cứ; danh tính theo evidence path, thời hạn từng phần và các Điều hợp đồng bị ảnh hưởng; không gọi LLM |
| `labor_code_resolver.py` | Tìm BLLĐ có hiệu lực theo ngày và lấy chunk Điều N, qua `get_legal_docs()` / `get_legal_chunks()` |
| `llm_client.py` | `get_providers`, `resolve_provider`, `get_chat_model`, `chat_completion` (backoff 429, giữ `json_mode` khi đổi key), `ainvoke_masked`; mọi lời gọi LLM văn bản đi qua `chat_completion` hoặc `ainvoke_masked` để được che PII; judge dùng JSON mode |
| `checkpointer.py`, `memory.py` | Checkpoint LangGraph và bộ nhớ hỏi đáp dài hạn (Postgres) |
| `json_parsing.py` | `parse_json_object` cho đầu ra LLM |

### `infrastructure/`

| Gói | Việc |
|---|---|
| `container.py` | `AppContainer`, `build_container` |
| `db/` | `connection.py`, `*_repository.py` (Pg adapter; `legal_repository.expand_paths` = bước mở rộng GraphRAG), `hierarchy_chain.py`, `schema_loader.py` |
| `vector/` | `pg_search.py` (`PgContractVectorSearch`, `PgLegalVectorSearch`), `rrf.py` |
| `retrieval/` | `legal_graph_rag.py` (`LegalGraphRag`), `query_rewrite.py` (`contract_clause_references`, `ground_qa_retrieval_query`), `scope_match.py` (ngành nghề và chế độ viên chức/công chức; không dùng tên cơ quan/nghề thay đối tượng hợp đồng), `normative_rank.py`, `context.py` (`bind_retrieval`, `get_legal_docs`, `get_legal_chunks`, bộ lọc phạm vi dùng chung) |
| `legal_corpus/` | Parse folder crawl → artifact ingest: `assemble.load_document_folder`, `muc_luc_paths`, `van_ban_chunker`, `thuoc_tinh_mapper`, `internal_refs` (dẫn chiếu nội bộ, vị trí chính xác), `external_refs` (số hiệu/ID VBPL/tên luật + năm, loại văn bản để phân biệt số hiệu trùng → dẫn chiếu chéo; lọc cụm không chỉ vị trí), `clause_amendments`, `luoc_do_flatten`, `appendix`, `checkpoint`, `discover`, `effectivity` (nhận diện tiêu đề "Hiệu lực thi hành", khác với `agents/effectivity.py`) |
| `agents/pipelines.py` | `LangGraphAnalyzePipeline`, `LangGraphQaPipeline` (bọc đồ thị, retry khi mất kết nối DB) |
| `embeddings/`, `llm/`, `auth/`, `storage/` | `HuggingFaceEmbedder`, `GeminiChatModel`, `JwtTokenService`/`BcryptPasswordHasher`, `LocalObjectStorage` |

## Ánh xạ API → use case → adapter

| Route | Use case | Phụ thuộc chính |
|---|---|---|
| `POST /auth/register`, `/auth/login` | `RegisterUser`, `LoginUser` | `users`, `password_hasher`, `tokens` |
| `POST /upload` | `UploadContract` | `storage`, `embedder`, `contracts`, `contract_chunks` |
| `POST /analyze`, `/analyze/resume` | `AnalyzeContract`, `ResumeAnalysisReview` | `analyze_pipeline` → `agents/workflow.py` |
| `GET /contracts` | `ListContracts` | `contracts` |
| `POST /chat`, `/chat/stream` | `ChatWithContract`; stream gọi `qa_pipeline.stream` | `qa_pipeline` → `agents/qa_agent.py` |
| `GET /chat/{id}/history`, `/states`; `POST /chat/{id}/rewind` | `GetChatHistory`, `GetChatStates`, `RewindChat` | `qa_pipeline` |
| `GET /models` | gọi thẳng `get_providers` | `agents/llm_client.py` |
| `GET /legal-graph/network`, `/search`, `/nodes/{id}/neighborhood` | `BrowseLegalGraph` qua `AppContainer.legal_graph` (`LegalGraphRepository`) | adapter module `infrastructure/db/legal_graph_repository.py` → `legal_documents`, `legal_document_relations`; test `tests/unit/test_legal_graph_repository.py`, `tests/unit/test_legal_graph_api.py` |
| UI đồ thị (`frontend/src/components/`) | `LegalGraph.jsx` (khung, tìm kiếm), `LegalOverview.jsx` (tổng quan), `LegalFocus.jsx` (một văn bản, quan hệ gộp nhóm), toàn văn mở thẳng `source_url` trên vbpl.vn; báo cáo (`IssueCard.jsx`) mở `/legal-graph?q=<số hiệu>` | nhãn quan hệ và màu hiệu lực: `frontend/src/lib/legalGraph.js` |
| `GET /health` (ngoài prefix) | — | `app/main.py` |

## Sửa gì ở đâu

Ba ca bối cảnh làm thêm còn lại: `_judge` cung cấp schema JSON có kiểu danh sách rõ ràng và yêu cầu `comparison` trước kết luận ở lần sửa suy luận. Mô hình phải tách câu nghĩa vụ hợp đồng, câu luật mâu thuẫn và nguồn buộc ghi nội dung; không tự sửa verdict hoặc bỏ validation khi thiếu nguồn. `test_final_regression_repairs.py` kiểm tra schema và việc tiếp tục từ chối `missing_content` dạng chuỗi. Trace chẩn đoán và lượt chạy riêng C013/C030/C040: `outputs/remaining_regressions_20261207_v2/`.

Hồi quy sau lượt chốt: `labor_completeness.extract_job_context` chỉ lấy dòng công ty từ phần định danh trước các Điều; `risk_flagger._contract_requirement_supported` kiểm câu trích trong đúng Điều/khoản cha; `_judgement_feedback` tách thiếu căn cứ cho phép hành vi bị cấm khỏi thiếu trích luật và giới hạn quote theo Điều nguồn. `_judge` giữ hai lần gọi, nhưng lần sửa nội dung đọc lại nguyên văn/nguồn thay vì ghép nhận xét sai cũ vào prompt. `qa_agent._period_answer_feedback`, `_asks_user_for_legal_rule`, `_calendar_answer_feedback` dùng vòng sửa QA hiện có. Kiểm thử đối chứng: `test_final_regression_repairs.py`, `test_risk_flagger.py`; đầu ra chọn lọc và provenance: `outputs/fix_final_regressions_20261207/`.

Vòng v9: `qa_agent._asks_user_for_legal_rule` phân biệt câu hỏi yêu cầu người dùng cung cấp/giải thích luật với yêu cầu dữ kiện thật hoặc bản quyết định/giấy hẹn. Nhánh `needs_clarification` của node generate yêu cầu sửa câu trả lời qua vòng hiện có nếu hỏi quy tắc pháp luật; không tăng retry, không tự chọn nhãn. Kiểm thử `test_general_legal_clarification.py`. Nguồn và kết quả chỉ DS48 tại `outputs/defense_eval_20261207_v9/REPORT.md`; khớp nhãn nhưng thẩm định ngày nghỉ vẫn mở, không có luật mới được tự thêm vào corpus.

Vòng v8: `qa_evidence.augment_contract_interpretation_evidence` xác minh tên/loại/ngày/số hiệu để bổ sung Điều 404 BLDS; `risk_flagger._period_scope_advice` chỉ xử lý một cam kết BHXH khẳng định đơn thuần, có nguồn và không có điều kiện/miễn trừ/mức đóng: nhận xét giới hạn suy diễn được giữ thành góp ý hiển thị, không thành `ok`. `_judge` nhận riêng `clause_text`, phân biệt sửa suy luận với sửa định dạng trong hai lượt hiện có. QA chỉ tự nạp quy tắc thời hạn BLDS khi câu nêu quan hệ dân sự; `_calendar_facts` cung cấp khoảng cách lịch; `_calendar_answer_feedback` bác phép đếm bao gồm sai và suy hạn chót từ sự im lặng của nguồn. Kiểm thử tại `test_period_interpretation_and_deadline_scope.py` và cập nhật `test_general_qa_regressions_v7.py`. C028 đo ổn định 3/3; DS48 giữ cờ mơ hồ, không tính đạt; xem `outputs/defense_eval_20261207_v8/REPORT.md`.

Vòng hồi quy v7: `retrieve_general_legal` luôn giữ tìm kiếm luật độc lập bên cạnh tên planner gợi ý, nạp tối đa bốn Điều dẫn chiếu cùng văn bản qua một bước và bổ sung quy tắc tính thời hạn khi đề có ngày. `qa_agent._calendar_facts` cung cấp thứ trong tuần, không tự quyết định hạn pháp lý; chủ đề lao động của câu độc lập lấy từ câu gốc, không lấy từ từ khóa rewrite. `qa_evidence.topic_articles` nhận thêm cách diễn đạt thanh toán lương. `risk_flagger._positive_period_commitments`/`_period_exclusion_feedback` bác suy diễn loại trừ không có trong cam kết giai đoạn, giữ nguyên câu ngừng/không đóng và hai lượt thử; không sửa được thì chưa kiểm. Kiểm thử: `test_general_qa_regressions_v7.py`. Kết quả chọn lọc và giới hạn tại `outputs/defense_eval_20261207_v7/REPORT.md`; C028 còn chưa kết luận, DS48 cần thẩm định nhãn.

Vòng v6 tiết kiệm: `evaluation/defense_focus.py` chọn ID trên dữ liệu bất biến, lưu trace planner, chỉ chấm ngữ nghĩa chín câu tự luận; `defense_budget_report.py` lưu nguồn từng ca và phân biệt QA một lượt với phân tích tiếp tục qua các phiên bản. `risk_flagger._document_inspection_return`/`_retention_feedback` kiểm điều kiện đối chiếu và trả ngay, đưa chủ thể/hành vi xuống cuối prompt; giữ hai lượt thử, không tự chuyển nhận xét sai thành hợp lệ. `retrieve_general_legal` giữ nguyên câu hỏi, nhận Điều do người dùng nêu và phục hồi luật gốc khi tên gợi ý không xác minh hoặc không có nội dung; `PgLegalVectorSearch._base_where` lọc doc_type thật cho hint loại văn bản. Kiểm thử tại `test_legal_reading_regressions.py`, `test_defense_focus.py`, `test_defense_budget_gate.py`.

Đánh giá đối chứng 07/12/2026: `evaluation/defense_round.py` tái dùng runner/judge trên dữ liệu gốc hoặc tập bổ sung; `defense_evidence_audit.py` đo căn cứ trong context L1 thực tế; `defense_round_report.py` xuất đủ các lượt, so sánh và dao động theo cặp. Tập bổ sung khóa tại `evaluation/defense_validation_20261207/`. Tra luật chung: `PgLegalDocumentRepository.find_rows_by_title` khớp đầu tên và đúng loại văn bản, `retrieve_general_legal` ghép toàn Điều đã thực sự được tìm thấy. QA loại tham chiếu “bối cảnh Điều N” khỏi chủ đề mục tiêu; `topic_articles` ưu tiên giờ làm bình thường, lương thử việc và cắt lương. Red flags kiểm phủ định thai sản và đặt cọc bảo đảm HĐLĐ; không đổi API/graph/retry.

| Việc | Nơi sửa | Test liên quan |
|---|---|---|
| Thêm/đổi route hoặc mã lỗi HTTP | `api/routes.py`, `schemas/contract.py` | `tests/integration/test_api.py` |
| Đổi luồng phân tích (node, retry, review) | `agents/workflow.py` | `test_analysis_retry.py`, `test_analysis_review.py` |
| Thêm red-flag lao động | `agents/labor_red_flags.py` (`_FLAGS`) | `test_labor_red_flags.py` |
| Đổi cách kiểm tra hiệu lực/trích dẫn | `agents/effectivity.py`, `legal_citations.py`, `preamble_citations.py` | `test_effectivity.py`, `test_legal_citations.py`, `test_preamble_citations.py` |
| Đổi truy xuất điều luật | `infrastructure/retrieval/`, `vector/pg_search.py` | `test_graphrag.py`, `test_qa_query_rewrite.py`, `test_scope_match.py` |
| Đổi luồng hỏi đáp | `agents/qa_agent.py`, `memory.py` | `test_qa_memory.py`, `test_qa_self_correct.py`, `test_qa_whole_contract.py` |
| Bối cảnh / phân loại phát hiện từng Điều | `labor_completeness.extract_job_context`, `risk_flagger.evaluate_clause` / `_judge`, `qa_evidence.topic_articles`; không đổi graph/retry | `test_labor_completeness.py`, `test_risk_flagger.py`, `test_qa_evidence.py`; so sánh ba lượt: `evaluation/compare_three_runs.py` |
| QA pháp luật độc lập / ngày áp dụng | `qa_agent._general_legal_query` → `vectorstore/retriever.retrieve_general_legal` → `LegalDocumentRepository.find_rows_by_title` và `PgLegalVectorSearch.search(as_of_date=...)`; tên luật do model gợi ý được kho xác minh, không nhận số Điều đoán | `test_general_qa_retrieval.py`; so sánh giữ nguyên đề/nhãn: `evaluation/compare_dual_runs.py` |
| Kiểm tra điều khoản sửa đổi trong chat | `infrastructure/retrieval/query_rewrite.py`: `revision_review_context` (hỏi “bản mới” lấy riêng câu chữ gợi ý ở lượt trước, ưu tiên bản mới người dùng cung cấp); `agents/qa_agent.py`: truy hồi theo bản đề xuất và bổ sung topic anchor cho điều khoản gốc đang thay thế để kiểm tra khuyến nghị giữ nguyên; `core/prompts.py`: `QA_REVISION_REVIEW_NOTE` | `test_qa_revision.py` |
| Trình bày câu trả lời chat | `frontend/src/components/ChatAnswer.jsx`, `CiteBlock.jsx` (thẻ nguồn dùng chung với `IssueCard.jsx`, chat dùng dòng nguồn gọn và trích đoạn thu/mở), `lib/chatPresentation.js`, `index.css`; prompt tại `core/prompts.py` | `frontend`: `npm test`; `test_qa_memory.py` |
| Trình bày báo cáo, tên hợp đồng và ngày Việt Nam | `application/use_cases/report.py` (`render_markdown`: kết quả → chi tiết/cách xử lý → nội dung bắt buộc → phạm vi); `document/export.py` (Word A4, HTML in/PDF); `core/dates.py` (`format_display_dates`); `frontend/src/lib/presentation.js` (ngày, tên, tách khoản/điểm), `IssueCard.jsx` | `test_usage_report.py`, `frontend`: `npm test` (`presentation.test.js`) |
| Nguồn đối chiếu chat | `agents/qa_agent.py`: nhãn L1… và `cited_legal_sources` nội bộ LLM → link qua `legal_citations.build_source_deep_link` và trích đoạn từ retrieval; API/SSE giữ nguyên schema | `test_qa_memory.py` |
| Đổi parse/chunk hợp đồng | `document/`, `agents/clause_parser.py`, `core/dates.py` | `test_parser.py`, `test_extraction_dates.py`, `test_chunker.py`, `test_upload.py` |
| Rebuild/audit liên kết từ DB | `scripts/rebuild_internal_refs.py` (`--scope`, `--dry-run`, `--audit-only`, `--after-root`, `--report-dir`, `--findings-file`), `legal_corpus/external_refs.py`; chạy sau mỗi batch ingest | `test_external_refs.py`, `test_effectivity_internal_refs.py`, `integration/test_legal_path_relations.py` (opt-in `RUN_LEGAL_REF_DB_TESTS=1`) |
| Nạp danh sách thiếu nội dung không dùng LLM | `scripts/fill_missing_legal_content.py` (mặc định dry-run; `--download-only`, `--apply`, `--limit`, cache/checkpoint; tái dùng crawler + IngestLegalDocument) | `test_fill_missing_legal_content.py` |
| Đổi nạp corpus pháp luật | `infrastructure/legal_corpus/`, `application/use_cases/legal_ingest.py`, `scripts/ingest_*.py` | `test_legal_corpus_parser.py`, `test_legal_ingest_unit.py`, `test_ingest_checkpoint.py`, `test_clause_amendments.py` |
| Đổi schema DB | `schema.sql` (cần migration thủ công, ngoài phạm vi refactor) | — |
| Thêm biến môi trường | `core/settings.py`, `.env.example`, README | — |
| Prompt LLM | `core/prompts.py` (xem `docs/PROMPT_ARCHITECTURE.md`); dữ liệu người dùng bọc bằng `fence()` | — |
| Che dữ liệu cá nhân / chống prompt injection | `core/masking.py`, `core/prompt_guard.py`, `agents/llm_client.py` | `test_masking.py`, `test_risk_flagger.py` |

Cảnh báo nguồn luật sắp thay đổi: `AnalysisResult.jsx` + `lib/legalExpiry.js`, một dòng trong báo cáo, không có tác vụ nền/API thông báo.

## Liên kết báo cáo – tranh luận – phiên bản

- `application/use_cases/collaboration.py`: `ContractCollaboration` kiểm tra sở hữu, context theo report/item ID, chat/history, kiểm tra câu chữ đã sửa, stage/phân tích/publish; `prepare_change`, `article_spans`, `apply_changes` chỉ thay/bổ sung Điều xác định.
- `domain/ports/repositories.py`: port `CollaborationRepository`; `domain/revisions.py`: scope phiên bản theo request (ContextVar, truyền sang task/thread), ID mục báo cáo bất biến trong snapshot.
- `infrastructure/db/collaboration_repository.py`: snapshot, conversation, proposal, operation; transaction ngắn và CAS ở publish, khóa có mã lần thử. `container.py` nối adapter.
- `schema.sql` và mirror `schemas/empty/contractlens_postgres.sql`: các bảng `contract_versions`, `contract_reports`, `contract_version_chunks`, `contract_conversations`, `contract_proposals`, `contract_applications`; view `contract_revision_chunks` hợp nhất chunk gốc và chunk từng bản.
- Đọc đúng bản: `contract_chunk_repository.py`, `vector/pg_search.py` dùng version scope hoặc bản hiện hành; `contract_repository.py` giữ văn bản gốc trong DB, trả văn bản hiện hành, ghi snapshot mỗi lần phân tích. `workflow.py` giữ phiên bản trong checkpoint review và kiểm tra khi lưu.
- `agents/qa_agent.py`: context cuộc trò chuyện, góc nhìn, nguồn đã xác minh, đề xuất có cấu trúc; lọc history/memory theo phiên bản. `pipelines.py` bọc scope cho cả JSON/SSE.
- `application/use_cases/report.py`: export theo report ID; `BuildWorkingContract` xuất bản đã chốt, `BuildRevisedContract` giữ bản đề xuất chưa duyệt.
- Frontend: `AnalysisResult.jsx` giữ snapshot, trạng thái đóng độc lập và context theo conversation; `DiscussionPicker.jsx` chọn phiên mới/cũ (mặc định mới); `ReportVersions.jsx` chọn/so sánh; `ChatTab.jsx` lịch sử, thread, graph; `ProposalReview.jsx` biên tập/kiểm tra/xác nhận; `lib/collaboration.js` dựng timeline và đính kèm nhận xét/checklist. `lib/riskDisplay.js` đánh số trước khi lọc, phân nhóm góp ý bổ sung, ghép nguồn checklist và trình bày điểm–khoản–Điều–văn bản; `CiteBlock.jsx` nâng cấp link anchor của snapshot cũ bằng trích đoạn đã xác minh. Backend `legal_citations.build_source_deep_link` giữ anchor và tô phạm vi trích dẫn; `build_provision` giữ `source_quote` nội bộ trước khi cắt ngắn quote hiển thị.
- API mới: `/contracts/{id}/versions`, `/reports/{report_id}`, `/conversations`, `/proposals/review`, `/proposals/apply` (mọi route thuộc `/api/v1`); chat/history/states/rewind và export tương thích client cũ.
- Test: `tests/unit/test_contract_collaboration.py`, `tests/integration/test_contract_collaboration.py` (schema Postgres tạm), frontend `lib/collaboration.test.js`; hồi quy pipeline/QA/report hiện có.
- Nguồn checklist theo từng mục: `labor_completeness.enrich_required_content` dùng chung bộ tạo citation của bước kiểm tra thiếu nội dung; `AnalyzePipeline.enrich_required_content` nối qua adapter tới các use case đọc cache/snapshot và lưu báo cáo mới/duyệt/áp dụng. Thêm `legal_citations` trong từng phần tử `required_content` cho mọi trạng thái, giữ ngày đối chiếu và ID của báo cáo cũ; không chạy LLM, không ghi lại snapshot khi đọc. Frontend `requiredCitations` ưu tiên nguồn riêng của mục rồi mới dùng nguồn chung của cảnh báo. Hồi quy: `tests/unit/test_required_content_sources.py`.

Hồi quy luồng LLM thật: `test_qa_revision.py` kiểm tra retry khi đề xuất không thể áp dụng hoặc lộ trường kỹ thuật; `test_contract_collaboration.py` kiểm tra nguồn nhóm/danh sách. `labor_red_flags.py` nhận cả câu tái khẳng định phạt tiền là kỷ luật để bản sửa không giữ sót; `labor_completeness.py` nhận các cách ghi rõ thông tin như trụ sở, tên sau Bên B, làm tại trụ sở Bên A, hợp đồng có thời hạn, trả bằng chuyển khoản ngày N và đào tạo theo nhu cầu công việc. Có hồi quy trong `test_labor_red_flags.py`, `test_labor_completeness.py`; các test cũ giữ nguyên kỳ vọng trừ danh sách Điều nguồn đã mở rộng.

Hiệu chỉnh cách diễn đạt nghĩa vụ/thời hạn QA: `core/prompts.py` (`QA_OBLIGATION_CALIBRATION`), `agents/qa_agent.py` (`_retrieve_node` giữ câu hỏi gốc khi chọn nguồn theo Điều hợp đồng, `_focused_answer_note`, `_answer_calibration_feedback`, dùng `_answer_feedback` để retry trước lưu), `agents/qa_evidence.py` (nguồn Điều 21 cho nghĩa vụ ghi, Điều 122/131 cho thủ tục/quyền khiếu nại, Điều 188 cho điều kiện hòa giải, Điều 35/36 và 34 cho đơn phương/thỏa thuận chấm dứt). Không đổi API/SSE, graph hay retry budget. Test riêng: `tests/unit/test_qa_answer_calibration.py`.

Trích dẫn QA và bản soạn ngắn: `qa_agent._linked_legal_citations` chuẩn hóa mã ghép/có khoảng trắng, đối chiếu từng cụm Điều và báo `issues` cho cạnh retry trước khi lưu; nhận thêm `legal_context` để xác minh Điều được sửa khi đúng phần nguồn có dòng sửa đổi/bổ sung toàn Điều đó, không nhận mọi Điều được dẫn chiếu. Liên kết vẫn thuộc văn bản sửa đổi. `_retrieve_node` không cắt giữa các nguồn đã chọn. `_generate_node` bác answer rỗng/chỉ dấu câu trước checker; kiểm tra bản soạn lẫn mã nguồn, lặp toàn văn trong answer hoặc liệt kê thủ tục trái yêu cầu chỉ dẫn chiếu; tổng hợp phản hồi trong cùng lượt sửa. Hồi quy: `tests/unit/test_qa_citation_drafting.py`, `test_qa_explanation_scope.py` (JSON/SSE với nguồn sửa đổi).

Log lỗi nháp: `llm_client.ainvoke_masked` ghi metadata phản hồi; `qa_agent._generate_node` ghi mode/số nguồn, độ dài nháp, lý do từ chối và chấp nhận; `_grounding_feedback` ghi kết quả kiểm, số phần nguồn mong đợi/thực nhận; `_finalize_node` ghi hết lượt với cờ feedback. Log mới không chứa nội dung prompt/answer/feedback; đối chiếu theo contract/thread/attempt. `QA_DIRECT_LEGAL_SYSTEM_PROMPT` yêu cầu answer thật và nêu giới hạn dữ liệu thay cho dấu ba chấm. Test caplog xác nhận lý do `empty_answer`, lượt sửa thành công và log hết lượt không lộ feedback.

Bản soạn chỉ dẫn chiếu có system prompt ngắn riêng `QA_REFERENCE_DRAFT_SYSTEM_PROMPT` (tái dùng các quy tắc grounding và dữ liệu không tin cậy). Hỏi tiếp không phụ thuộc bản soạn bị lặp trong answer: `qa_agent._revision_messages` đưa câu chữ thẻ vào bản sao history đúng phiên bản; `query_rewrite._previous_suggested_revision` giải quyết một thẻ hoặc thẻ đúng Điều, giữ mơ hồ khi có nhiều lựa chọn.

`qa_agent.asks_whole_contract` nhận cả câu hỏi tự nhiên như “hợp đồng của tôi sai cái gì sửa như nào?” để dùng `list_clauses`, không giới hạn top-k. Câu nêu số Điều hoặc chủ đề riêng vẫn theo truy hồi hẹp. Log loại trích dẫn ghi thêm các Điều đã truy hồi và `whole_contract`, không ghi văn bản hợp đồng. Hồi quy trong `test_qa_whole_contract.py`.

So sánh báo cáo: `ReportVersions.jsx` phân biệt phiên bản câu chữ và lần phân tích; `lib/versionDiff.js` dựng diff dòng có số dòng cũ/mới, đánh dấu thêm/xóa và thay đổi đánh giá rủi ro, bỏ ID snapshot khỏi phép so sánh. Người dùng chọn báo cáo đối chiếu; lịch sử phân tích được giữ nguyên. Kiểm thử: `lib/versionDiff.test.js`.

Luồng áp dụng: `ProposalReview.jsx` hủy kết quả xác nhận cũ ngay khi bắt đầu kiểm tra đề xuất khác; lỗi kiểm tra không giữ nút áp dụng bản cũ. `ContractCollaboration.history` chỉ tạo một mốc chuyển phiên bản cho báo cáo đầu tiên của mỗi `version_id`; phân tích lại không thêm mốc hợp đồng mới. Test Postgres `test_edit_review_apply_report_and_retry_end_to_end` kiểm chứng review chưa tạo bản mới, phân tích đúng chunk của bản staged, publish đồng bộ ID/câu chữ/báo cáo, giữ bản cũ và retry không tạo trùng.
