# Bản đồ mã nguồn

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
| `.env.example` | Mẫu cấu hình: tên chuẩn `GROQ_API_KEY`, chunking qua `EMBEDDING_MAX_SEQ_LENGTH`, DB host theo `POSTGRES_PORT`; `.env` thật chỉ ở local |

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
| `qa_evidence.py` | `topic_articles`, `augment_legal_evidence`: chọn Điều luật theo chủ đề lao động, lấy văn bản thật qua repository, ghép đúng Điều và giữ `evidence_chunks`/`evidence_paths` từng khoản để format ngữ cảnh + ground trích dẫn đúng nguồn; không quyết định nhãn vi phạm |
| `clause_parser.py` | `parse_contract` (LLM trích xuất điều khoản) |
| `risk_flagger.py` | `evaluate_clause` (LLM + RAG cho một điều khoản; điều khoản chứa câu lệnh nhắm vào AI được báo rủi ro, không gửi LLM); kiểm tra/sửa nhãn verdict trong tối đa hai lần gọi, chỉ verdict bác bỏ nhất quán mới hạ cảnh báo quy tắc; log `Rule verdict accepted` |
| `labor_red_flags.py` | Pattern xác định cho điều khoản trái luật lao động: `check_labor_red_flags`, `skip_llm_clause_numbers` |
| `labor_completeness.py` | Nội dung bắt buộc Điều 21 BLLĐ: `check_labor_completeness`; phân biệt vắng mặt/chưa đủ/đã đề cập, tách BHXH–BHYT–BHTN; ghi chú riêng tính hợp pháp của điều khoản loại trừ |
| Đối chiếu PII với bản gốc | `labor_completeness.py`: giá trị định danh, phạm vi NLĐ, `can_xac_minh` khi chỉ có token; `core/masking.py`: token manifest không chứa giá trị gốc; `agents/llm_client.py`: thông báo che dữ liệu cho LLM |
| `preamble_citations.py` | Kiểm tra phần "Căn cứ…": `check_preamble_citations`; truyền tên, loại, ngày ban hành để phân biệt văn bản trùng số hiệu, giữ danh tính khi tra cứu thay đổi sau ký |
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
- Frontend: `AnalysisResult.jsx` giữ snapshot/context điều hướng; `ReportVersions.jsx` chọn/so sánh; `ChatTab.jsx` lịch sử, thread, graph; `ProposalReview.jsx` biên tập/kiểm tra/xác nhận; `lib/collaboration.js` dựng timeline.
- API mới: `/contracts/{id}/versions`, `/reports/{report_id}`, `/conversations`, `/proposals/review`, `/proposals/apply` (mọi route thuộc `/api/v1`); chat/history/states/rewind và export tương thích client cũ.
- Test: `tests/unit/test_contract_collaboration.py`, `tests/integration/test_contract_collaboration.py` (schema Postgres tạm), frontend `lib/collaboration.test.js`; hồi quy pipeline/QA/report hiện có.

Hồi quy luồng LLM thật: `test_qa_revision.py` kiểm tra retry khi đề xuất không thể áp dụng hoặc lộ trường kỹ thuật; `test_contract_collaboration.py` kiểm tra nguồn nhóm/danh sách. `labor_red_flags.py` nhận cả câu tái khẳng định phạt tiền là kỷ luật để bản sửa không giữ sót; `labor_completeness.py` nhận các cách ghi rõ thông tin như trụ sở, tên sau Bên B, làm tại trụ sở Bên A, hợp đồng có thời hạn, trả bằng chuyển khoản ngày N và đào tạo theo nhu cầu công việc. Có hồi quy trong `test_labor_red_flags.py`, `test_labor_completeness.py`; các test cũ giữ nguyên kỳ vọng trừ danh sách Điều nguồn đã mở rộng.

Hiệu chỉnh cách diễn đạt nghĩa vụ/thời hạn QA: `core/prompts.py` (`QA_OBLIGATION_CALIBRATION`), `agents/qa_agent.py` (`_retrieve_node` giữ câu hỏi gốc khi chọn nguồn theo Điều hợp đồng, `_focused_answer_note`, `_answer_calibration_feedback`, dùng `_answer_feedback` để retry trước lưu), `agents/qa_evidence.py` (nguồn Điều 21 cho nghĩa vụ ghi, Điều 122/131 cho thủ tục/quyền khiếu nại, Điều 188 cho điều kiện hòa giải, Điều 35/36 và 34 cho đơn phương/thỏa thuận chấm dứt). Không đổi API/SSE, graph hay retry budget. Test riêng: `tests/unit/test_qa_answer_calibration.py`.

Trích dẫn QA và bản soạn ngắn: `qa_agent._linked_legal_citations` chuẩn hóa mã ghép/có khoảng trắng, đối chiếu từng cụm Điều và báo `issues` cho cạnh retry trước khi lưu; `_retrieve_node` không cắt giữa các nguồn đã chọn. `_generate_node` kiểm tra bản soạn lẫn mã nguồn, lặp toàn văn trong answer hoặc liệt kê thủ tục trái yêu cầu chỉ dẫn chiếu; tổng hợp phản hồi trong cùng lượt sửa. Hồi quy: `tests/unit/test_qa_citation_drafting.py`.

Bản soạn chỉ dẫn chiếu có system prompt ngắn riêng `QA_REFERENCE_DRAFT_SYSTEM_PROMPT` (tái dùng các quy tắc grounding và dữ liệu không tin cậy). Hỏi tiếp không phụ thuộc bản soạn bị lặp trong answer: `qa_agent._revision_messages` đưa câu chữ thẻ vào bản sao history đúng phiên bản; `query_rewrite._previous_suggested_revision` giải quyết một thẻ hoặc thẻ đúng Điều, giữ mơ hồ khi có nhiều lựa chọn.
