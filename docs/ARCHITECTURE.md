# Kiến trúc hệ thống

Tài liệu này mô tả kiến trúc **hiện có** của mã nguồn. Sơ đồ nằm ở [`diagrams/`](diagrams/); bản đồ file ở [`CODEBASE_MAP.md`](CODEBASE_MAP.md). Tài liệu chi tiết cũ hơn (`PROJECT_TECHNICAL_DOCUMENTATION.md`, `processing-design.md`, `dfd.md`) vẫn giữ nguyên và chưa được đối chiếu lại trong đợt này.

## Thành phần chính

| Thành phần | Công nghệ | Vai trò |
|---|---|---|
| API | FastAPI (`app/main.py`, `app/api/routes.py`), prefix `/api/v1` | Auth JWT, upload, phân tích, chat (JSON + SSE) |
| Agents | LangGraph (`app/agents/`) | Đồ thị phân tích hợp đồng và đồ thị hỏi đáp |
| Retrieval | Postgres/pgvector + ltree (`app/infrastructure/retrieval/`, `vector/`) | Tìm điều luật theo vector, mở rộng theo cây Phần→Điểm và quan hệ văn bản |
| LLM | Gemini qua LangChain (`agents/llm_client.py`, `infrastructure/llm/gemini_chat.py`) | Trích xuất điều khoản, đánh giá rủi ro, trả lời |
| Embedding | `BAAI/bge-m3` (`infrastructure/embeddings/hf_embedder.py`) | Vector hóa hợp đồng và văn bản luật |
| Lưu trữ | Postgres (`schema.sql`), file cục bộ (`data/uploads`) | Dữ liệu người dùng, hợp đồng, corpus pháp luật, checkpoint LangGraph |
| Frontend | React + Vite (`frontend/`) | Giao diện; build ra `frontend/dist`, API mount tĩnh nếu thư mục tồn tại |

## Phân lớp

```
api  ──►  application/use_cases  ──►  domain (entities, ports, errors)
                                           ▲
                          infrastructure (adapter) ┘   agents (LangGraph)
```

- `domain/`: entity, `ports` (Protocol cho repository và service), `errors`. Docstring ghi rõ không import framework.
- `application/use_cases/`: `auth.py`, `contracts.py`, `legal_ingest.py`, `legal_graph.py` (`BrowseLegalGraph`). Nhận port qua constructor; đồ thị pháp luật dùng port `LegalGraphRepository`, nối với adapter module không trạng thái qua `AppContainer.legal_graph`.
- `infrastructure/`: adapter Postgres (`db/`), vector search, embedding, Gemini, JWT/bcrypt, lưu file, `legal_corpus/` (parse folder crawl), `retrieval/`, `agents/pipelines.py`.
- `infrastructure/container.py`: `AppContainer` + `build_container()` dựng adapter; `lifespan` trong `app/main.py` gán `analyze_pipeline`, `qa_pipeline`, gọi `bind_retrieval(...)`.
- `agents/`: logic LangGraph và các bộ kiểm tra xác định (red-flag lao động, đủ nội dung Điều 21, trích dẫn phần căn cứ, hiệu lực văn bản).
- `schemas/contract.py`: Pydantic cho request/response và `ContractAnalysis`, `RiskItem`, `LegalCitation`.

### Ngoại lệ phân lớp còn lại (đã xác minh bằng AST, xem `REFACTOR_PLAN.md`)
- `agents/` → `infrastructure/retrieval/` (8 import: `context`, `query_rewrite`, `scope_match`) và `vectorstore/`: **chấp nhận có chủ đích**. `retrieval/context.py` là chỗ giữ repository/search đã `bind_retrieval` để agents không import vòng; `query_rewrite`, `scope_match` là logic thuần. Agents không còn truy vấn SQL hay import `db.connection`: các câu truy vấn nằm trong `PgLegalDocumentRepository` / `PgLegalChunkRepository`, agents lấy qua `get_legal_docs()` / `get_legal_chunks()` (mặc định là repository Postgres không trạng thái khi chưa bind).
- `infrastructure/` → `agents/`: `infrastructure/agents/pipelines.py` bọc đồ thị thành `AnalyzePipeline` / `QaPipeline`; adapter `infrastructure/llm/gemini_chat.py` dùng model chung. `document/parser.py` không gọi LLM: OCR ảnh dùng Tesseract (`vie`) local qua `pytesseract`.
- `application/use_cases/legal_ingest.py` → `infrastructure.legal_corpus.muc_luc_paths`.
- Không có import vòng ở mức module (kiểm tra bằng script AST trên toàn bộ `app/`, tính cả import trong hàm).

## Vòng đời request

1. `app/main.py` khởi động: kiểm tra `JWT_SECRET`, `build_container()`, áp `schema.sql` (`apply_postgres_schema`, lỗi chỉ cảnh báo), tạo pipeline, `bind_retrieval`, `init_checkpointer`, làm nóng embedding.
2. Route nhận request, `get_current_user_id` giải JWT (`api/deps.py`), `get_container_dep` lấy `AppContainer`.
3. Route tạo use case từ container và gọi `execute`. Use case kiểm tra quyền sở hữu hợp đồng bằng `contracts.get_owned`, rồi gọi repository hoặc pipeline.
4. Tại route: `NotFoundError` → 404, `AuthError` (login) → 401, lỗi đăng ký trùng và lỗi file upload không hợp lệ → 400; lỗi khác qua `_http_error` (lỗi mất kết nối DB → 503, còn lại không lộ chi tiết driver).
5. `/chat/stream` kiểm tra quyền trước khi mở stream, rồi trả `StreamingResponse` (`text/event-stream`) từ `qa_pipeline.stream`.

Sơ đồ: [`diagrams/api-request-lifecycle.md`](diagrams/api-request-lifecycle.md).

## Luồng nghiệp vụ chính

**Upload** (`UploadContract`): lưu file → `parse_document` → `chunk_by_clause` → embed → ghi `contracts` và `contract_chunks`.

**Phân tích** (`AnalyzeContract` → `LangGraphAnalyzePipeline` → `agents/workflow.py`): đồ thị supervisor điều phối ba subgraph `extract` (parse điều khoản, thử lại khi lỗi tạm thời), `evaluate` (bước xác định `deterministic` rồi fan-out `judge_clause` song song bằng `Send`, gom ở `aggregate`) và `review` (chỉ khi `review_mode`, dừng chờ người duyệt; tiếp tục bằng `/analyze/resume`). Kết quả lưu qua `contracts.save_analysis`.

**Hỏi đáp** (`agents/qa_agent.py`): `retrieve` chạy hai task độc lập: `_retrieve_sources` (hợp đồng → planner → luật/augmentation, có `as_of_date`) và memory; đợi cả hai trước `generate`. I/O/embedding đồng bộ dùng worker và giữ ContextVar phiên bản/trace. Lỗi/cancel hủy và drain peer, giữ nguyên exception gốc. Cạnh `rewrite`/`refusal`, `generate` → `remember`/`finalize`, checkpointer và budget retry giữ nguyên. Thảo luận kiểm cả bảng từng phần nguồn đã viện dẫn và proposal; checker transport stream nội bộ vẫn phải ghép/kiểm đủ JSON trước đáp án cuối.

Sơ đồ: [`diagrams/analysis-workflow.md`](diagrams/analysis-workflow.md), [`diagrams/qa-workflow.md`](diagrams/qa-workflow.md).

## Luồng dữ liệu

- Ghi: file upload → `data/uploads`; chunk và vector hợp đồng → Postgres; corpus pháp luật → Postgres (`legal_documents`, hierarchy, `legal_embeddings`, quan hệ) qua `IngestLegalDocument`.
- Đọc: vector search (Postgres, RRF ở `vector/rrf.py`) lấy seed; với câu hỏi về lao động còn tìm riêng trong Bộ luật Lao động 2019 và Nghị định 145/2020 (`RAG_LABOR_SCOPE`, role `labor_scope`) → mở rộng qua ltree (anh em, tổ tiên, khoản cha) dẫn chiếu nội bộ/chéo văn bản `legal_path_relations` (`dan_chieu` đi từ nguồn đến đích, `sua_doi`/`bai_bo` đi hai chiều và giữ chiều cạnh gốc trong metadata; một bước, tối đa 6 chunk mỗi nhóm), và bảng `legal_document_relations` (văn bản liên quan, văn bản bãi bỏ/thay thế), `PgLegalChunkRepository.expand_paths` → hydrate theo path (`legal_graph_rag.py`).
- Hiệu lực: `agents/effectivity.py` dùng `status_flag` 0..5 cùng `eff_from`/`eff_to` để quyết định có được trích dẫn theo ngày hợp đồng hay không.

Sơ đồ: [`diagrams/system-architecture.md`](diagrams/system-architecture.md), [`diagrams/module-dependencies.md`](diagrams/module-dependencies.md).

## Tích hợp ngoài

Gemini (cần `GEMINI_API_KEY`), Hugging Face (tải model embedding, tùy chọn `HF_TOKEN`), LangSmith (`LANGCHAIN_API_KEY`, `LANGCHAIN_PROJECT`, tùy chọn), cổng VBPL qua `scripts/crawl_vbpl/` (chỉ dùng lúc crawl, không phải runtime).

## Quyết định và đánh đổi

- Port/adapter ở `domain/ports` cho phép test use case bằng fake; đổi lại `agents/` vẫn lấy repository qua service-locator `retrieval/context.py` thay vì nhận qua constructor (chọn cách này để tránh import vòng và để script/evaluation dùng được mà không phải truyền tham số).
- Toàn bộ retrieval (vector, FTS, mở rộng cây và quan hệ văn bản) nằm trong một Postgres: một phụ thuộc runtime, không phải đồng bộ hai kho. Neo4j từng được dùng cho bước mở rộng và đã gỡ ngày 15/11/2026 sau khi benchmark cho thấy ltree cho kết quả bằng hoặc tốt hơn (`docs/NHAT_KY_THAY_DOI.md`). Schema lỗi chỉ ghi cảnh báo lúc khởi động, nên API lên được và lỗi lộ ra ở request đầu dùng đến nó.
- Bước xác định (`deterministic`) chạy trước LLM để bổ sung dấu hiệu và căn cứ. Mọi Điều đều qua `judge_clause`, chạy tối đa bốn Điều cùng lúc trên mỗi lượt phân tích.

## Phiên bản và tranh luận hợp đồng

`ContractCollaboration` đi qua port `CollaborationRepository`, không truy cập SQL từ route/agent. File tải lên và `uploaded_contracts.full_text` giữ bản gốc. `contract_versions` lưu văn bản; `contract_reports` lưu từng kết quả phân tích (kể cả phân tích lại cùng văn bản). Cache analysis/risks trên hợp đồng và con trỏ hiện hành chỉ đổi cùng transaction publish. Các use case phân tích/review hiện có cũng lưu report snapshot, không ghi đè lịch sử.

Trước khi áp dụng: xác minh chủ sở hữu, conversation/report/item/proposal thuộc đúng hợp đồng; chỉnh câu chữ phải kiểm tra lại trên bản hiện hành. Bản ứng viên có chunk/vector riêng; scope phiên bản qua ContextVar bảo đảm các bộ kiểm tra, truy hồi Điều trực tiếp và vector search đọc cùng bản kể cả trong task/thread. Chỉ công bố sau khi toàn pipeline trả kết quả; coverage vẫn giữ các mục chưa kiểm tra. CAS chặn thay đổi dựa trên bản cũ. Operation fingerprint và mã lần thử chống ghi trùng, chống lần thử hết hạn công bố sau lần mới; không giữ DB transaction khi gọi mô hình.

Conversation tách biệt với checkpoint và report version. Thread cũ theo contract ID được giữ làm mặc định; thread mới dùng ID riêng. History lưu metadata căn cứ/phiên bản của mỗi lượt; các mốc áp dụng đọc từ snapshot đã công bố. Prompt chỉ dùng lịch sử/bộ nhớ cùng phiên bản; tại bản gốc, hội thoại cũ không có metadata vẫn được dùng trong thread mặc định. Graph dùng nguồn đã xác minh của từng lượt, không dùng mọi chunk truy hồi làm căn cứ.
