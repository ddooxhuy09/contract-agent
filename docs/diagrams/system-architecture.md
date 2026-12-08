# System architecture

Thành phần runtime và các kết nối thật trong mã. Giải thích: [`../ARCHITECTURE.md`](../ARCHITECTURE.md).

LLM mặc định là Vilao (`chib/deepseek-v4.1-flash`) tại `https://api.vilao.ai/v1/chat/completions`, dùng `VILAO_API_KEY`. `LLM_PROVIDER` vẫn cho phép Groq/Gemini; cả adapter và hai graph dùng chung `agents/llm_client.py`.

Trong node generate của QA, câu hỏi giải thích pháp luật dùng prompt trả lời trực tiếp cả khi có Điều hợp đồng liên quan; việc truy hồi Điều hợp đồng không tự kích hoạt soạn sửa. Kiểm chứng nguồn vẫn chạy trước khi lưu và phát kết quả JSON/SSE; cấu trúc đồ thị và giới hạn thử lại giữ nguyên.

Đối chiếu mã Lx đọc đúng phần nguồn trong `legal_context`: khi có dòng sửa đổi/bổ sung toàn Điều, cho phép trích Điều được sửa và giữ liên kết tới văn bản sửa đổi. Answer rỗng hoặc chỉ dấu câu được đưa lại vòng sửa trước bộ kiểm chứng; không lưu bản nháp đó.

Retrieval QA bổ sung nguồn mức đóng bảo hiểm bằng `qa_evidence.augment_insurance_evidence` qua repository hiện có: mức đóng, căn cứ lương và ngoại lệ từ đúng văn bản đã xác minh danh tính/ngày/hiệu lực. Câu nối tiếp dùng focus có chủ đề người dùng trước đó. Toàn văn bản hợp nhất BHXH được nạp qua `IngestLegalDocument`; không thêm node hoặc cạnh đồ thị QA.

```mermaid
flowchart LR
    FE["Frontend React/Vite"]
    subgraph API["FastAPI app/main.py"]
        R["api/routes.py (prefix /api/v1)"]
        UC["application/use_cases"]
        C["AppContainer"]
    end
    subgraph AG["app/agents"]
        WF["workflow.py - phan tich"]
        QA["qa_agent.py - hoi dap"]
    end
    PL["infrastructure/agents/pipelines.py"]
    RET["infrastructure/retrieval + vector"]
    PG[("Postgres + pgvector")]
    FS[["data/uploads"]]
    GM["LLM: Vilao / Groq / Gemini"]
    HF["BAAI/bge-m3 embedder"]

    FE -->|HTTP, SSE| R
    R --> UC
    UC --> C
    C --> PL
    PL --> WF
    PL --> QA
    UC -->|repositories| PG
    UC -->|storage| FS
    UC -->|embed| HF
    WF --> GM
    QA --> GM
    WF --> RET
    QA --> RET
    RET -->|vector, ltree, dan_chieu, sua_doi, bai_bo| PG
    REFS["Rebuild / audit provision links"]
    REFS -->|doc_id roots, exact provisions, backup before write| PG
    RET --> HF
    WF -->|checkpoint| PG
    QA -->|checkpoint, memory| PG
```

## Evidence
- `app/main.py`: `lifespan` dựng `build_container()`, `LangGraphAnalyzePipeline`, `LangGraphQaPipeline`, `bind_retrieval`, `init_checkpointer`; `include_router(router)`; mount `frontend/dist`.
- `app/infrastructure/container.py`: `AppContainer` gồm repository Pg, `LocalObjectStorage`, `HuggingFaceEmbedder`, `GeminiChatModel`, `PgLegalVectorSearch` (không còn Neo4j từ 15/11/2026).
- `app/infrastructure/agents/pipelines.py`: import `qa_agent`, `workflow`.
- `app/agents/memory.py`: docstring ghi bộ nhớ dài hạn dùng `AsyncPostgresStore`.

## Giả định chưa xác minh
- Checkpointer lưu vào Postgres: suy từ `memory.py` và tên `init_checkpointer`; chưa đọc thân `checkpointer.py`.
- Frontend gọi API trực tiếp theo `VITE_API_BASE_URL`; chưa mở `frontend/src/api.js`.
- Luồng embed từ `UC` vẽ chung cho upload; truy vấn embed của retrieval vẽ riêng qua `RET`.
