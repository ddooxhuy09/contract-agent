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
| `document/` | `parser.py` (`parse_document`, `parse_image`, `_ocr_candidate`: Tesseract `vie` local, EXIF/nền trắng, chọn giữa lượt xám và nhị phân theo độ tin cậy + độ phủ), `chunker.py` (`chunk_by_clause`) |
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
