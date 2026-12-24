# API request lifecycle

Hai luồng đại diện: phân tích hợp đồng và chat streaming. Các route còn lại theo cùng khuôn (JWT → use case → repository). Ánh xạ route: [`../CODEBASE_MAP.md`](../CODEBASE_MAP.md).

Trong luồng phân tích, route bọc `AnalyzeContract.execute` bằng `AppContainer.analysis_processes.run`; use case này kiểm sở hữu rồi đăng ký UUID `process_id` và cổng điều khiển trước khi chạy pipeline. Client giữ request `/analyze` mở và gọi riêng `POST /api/v1/analyze/control` với `contract_id`, `process_id`, `action=pause|continue|cancel`. Lệnh đi qua JWT → `AnalysisProcesses.execute` → `contracts.get_owned` → đối chiếu người dùng/lượt → cổng. Pause chặn ở ranh giới bước và trước khi lưu; continue giữ kết quả đã làm; cancel trả `/analyze` HTTP 409 (`code=analysis_cancelled`) mà không lưu. Sai chủ/lượt hoặc đã hoàn tất trả 404; trùng lượt đang chạy trả 409. Không đổi SSE, `/analyze/resume` hoặc checkpointer; trạng thái chỉ có trong một API process.


```mermaid
sequenceDiagram
    actor U as Client
    participant R as routes.py
    participant D as deps.py
    participant A as ResolveUserId
    participant US as users repo
    participant UC as AnalyzeContract
    participant P as AnalyzePipeline
    participant DB as contracts repo

    U->>R: POST /api/v1/analyze (Bearer JWT)
    R->>D: get_current_user_id
    D->>A: execute(authorization)
    A->>A: parse_access_token
    A->>US: get_by_id(sub)
    US-->>A: user or none
    alt user missing
        A-->>D: AuthError
        D-->>U: 401 (stop before route use case)
    else user exists
        A-->>D: user_id
    D-->>R: user_id
    R->>UC: execute(contract_id, user_id, provider)
    UC->>DB: get_owned(contract_id, user_id)
    DB-->>UC: contract or none
    UC->>P: run(full_text, contract_id, provider)
    P-->>UC: analysis, risks
    UC->>DB: save_analysis
    UC-->>R: result
    R-->>U: AnalyzeResponse or error via _http_error
    end
```

```mermaid
sequenceDiagram
    actor U as Client
    participant R as routes.py chat_stream
    participant DB as contracts repo
    participant Q as QaPipeline
    participant G as qa_agent graph

    U->>R: POST /api/v1/chat/stream
    R->>DB: get_owned(contract_id, user_id)
    alt not owned
        R-->>U: 404
    else owned
        R-->>U: 200 text/event-stream
        R->>Q: stream(contract_id, question, provider, checkpoint_id)
        Q->>G: stream_answer_events
        G-->>U: SSE frames
    end
```

## Evidence

Xuất báo cáo: `GET /api/v1/contracts/{contract_id}/report` → JWT → `BuildContractReport.execute` → repository `get_owned` → `render_markdown` → `markdown_blocks` → `to_docx` hoặc `to_html` (trình duyệt in/PDF). Nội dung đọc/in bỏ mã hợp đồng và thống kê AI, dùng tên hợp đồng và ngày `dd/mm/yyyy` (timestamp đổi UTC+7); JSON giữ dữ liệu ISO. `kind=revised` đi qua `BuildRevisedContract` → `contract_blocks`, dùng cùng bộ xuất và cách trình bày ngày. File đính kèm có tên UTF-8 theo tên hợp đồng.

Đồ thị pháp luật dùng cùng xác thực JWT và container: `GET /api/v1/legal-graph/{network,search,nodes/{id}/neighborhood}` → `BrowseLegalGraph` → port `LegalGraphRepository` → adapter module `legal_graph_repository` → Postgres. Adapter là module không trạng thái, được gán vào `AppContainer.legal_graph` và có thể thay bằng fake khi test. Lỗi driver đi qua `_http_error`, không lộ chi tiết cho client.

```mermaid
flowchart LR
    UI["Đồ thị / báo cáo"] --> API["JWT + legal-graph routes"]
    API --> UC["BrowseLegalGraph"]
    UC --> PORT["LegalGraphRepository"]
    PG["legal_graph_repository"] -.-> PORT
    PG --> DB[(Postgres)]
```
- `app/api/routes.py`: `analyze`, `chat_stream`, `_http_error`; `app/api/deps.py`.
- `app/application/use_cases/contracts.py`: `AnalyzeContract.execute` (`get_owned`, `_pipeline.run` / `run_review`, `save_analysis`).
- `app/infrastructure/agents/pipelines.py`: `LangGraphQaPipeline.stream`.

## Giả định chưa xác minh
- Với `review_mode`, `AnalyzeContract` gọi `run_review` và trả bản nháp thay vì `save_analysis`; nhánh này không vẽ và chưa đọc hết thân hàm.
- Khuôn frame SSE nằm trong `stream_answer_events`, không vẽ ở đây.
- Trong luồng stream, tại route 404 xảy ra trước khi mở stream (đúng theo comment trong `chat_stream`).

`GET /api/v1/contracts/{contract_id}/original` → JWT → `GetOriginalContract` → `contracts.get_owned` → `ObjectStorage.resolve_path`. Mặc định `FileResponse` trả đúng byte đã tải lên. `DocumentPreview` gọi `?preview=true` bằng Bearer. PDF và ảnh vẫn dùng file gốc. Riêng DOCX, `app/document/docx_preview.py` dựng HTML từ đoạn văn, bảng và ảnh nhúng trong tệp, không tải ảnh từ URL ngoài. Trình duyệt mở HTML trong iframe sandbox và thu hồi blob URL khi đóng hoặc chuyển bản. Cả hai chế độ giữ private/no-store và nosniff. Kiểm thử tại `tests/unit/test_original_contract.py`.
