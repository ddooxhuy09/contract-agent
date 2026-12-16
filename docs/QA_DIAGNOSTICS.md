# Đọc lỗi QA và phân tích theo từng bước

Vilao generation dùng stream nội bộ và ainvoke ghép đủ JSON để có `first_reasoning_ms`/`first_content_ms` trên mỗi lượt thật. Hai số đo tách chờ token đầu và thời gian trước JSON; không phải thời gian checker hoặc thời điểm UI được phép hiện đáp án. Checker vẫn non-streaming; API SSE chỉ phát tiến trình rồi terminal cuối sau kiểm chứng. Số đo provider còn biến động, không suy streaming luôn nhanh hơn non-streaming.

`checker_unsupported` có thể đến từ thiếu chủ đề truy hồi: khi rà toàn hợp đồng, `_whole_contract_articles` phải gọi `topic_articles(..., all_topics=True)` cho từng Điều, vì một Điều có nhiều chủ đề trong thân dù tiêu đề chỉ nêu một nội dung. Không bật chế độ này cho mọi câu hỏi hẹp. Ca đối chứng `outputs/qa-retry-root-cause-20261216/`: nháp gộp đồng ý/trả lương làm thêm vào nguồn chỉ quy định giờ làm việc bình thường, nên checker bác đúng; sửa truy hồi và hướng dẫn từng vế có căn cứ, giữ nguyên checker.

`llm_response` ghi thêm các số đo provider cung cấp: `input_tokens`, `output_tokens`, `reasoning_tokens`, `cache_hit_tokens` và `reasoning_chars`. Transport Vilao streaming còn ghi `first_reasoning_ms`/`first_content_ms` để phân biệt chờ token đầu với suy luận trước JSON; checker production vẫn gọi non-streaming và chỉ trả verdict hoàn chỉnh. Không giữ hoặc log `reasoning_content`; metadata thiếu/sai dạng không được làm hỏng response. Không suy thời gian suy luận chính xác của lượt cũ chưa có số đo từ số token của một lượt khác.

Checker nhận thêm `statement_source_ids`/`source_provision_ids` là bảng tra mã có sẵn, không phải kết luận nguồn đúng. Toàn văn nguồn, khoản/điểm, nháp, proposals, schema và validator giữ nguyên; dòng không ghi mã vẫn phải kiểm và mã sai vẫn bị bác. Đối chứng cùng hash, kiểm soát model thật và lượt chat đúng phiên tại `outputs/checker-performance-20261216/`.

Mỗi dòng `DIAG` là một JSON. Lọc theo `contract_id` hoặc `thread_id`, rồi gom cùng `trace_id` để đọc đúng một request. `parent_stage` phân biệt lời gọi model thuộc planner, sinh câu trả lời hay checker. `stage_start` chưa có `stage_end` cho biết bước đang chờ; `elapsed_ms` cho biết thời gian thực tế, không cần suy từ log HTTP 200.

Kiểm tra bản sửa 16/12/2026: khi `review_only` có nguyên văn đã nhận diện, không còn `qa.plan`; truy hồi nguồn và checker giữ nguyên. Lượt giả lập cuối có `qa.retrieve` 3,43 giây, checker lần đầu 53,79 giây bị `checker_unsupported`, lần sửa/checker tiếp theo 34,41 giây; HTTP review tổng 107,43 giây. Đây là ca mẫu khác request người dùng, không phải phép đo trước/sau cùng payload. Không quy mọi độ trễ cho planner hoặc hứa thời gian cố định. Bằng chứng local: `outputs/review-ux-20261216/`.

```powershell
docker logs -f --since 5m contractlens-api-1 2>&1 | Select-String -SimpleMatch 'DIAG '
```

| Bước | Dấu hiệu/mã lỗi | Ý nghĩa |
|---|---|---|
| Truy hồi | `retrieval_no_context`, `retrieval_weak_context` | Không có nguồn hoặc điểm thấp; xem tuyến rewrite/refusal |
| Planner | `planner_invalid_schema`, `planner_empty_plan`, `planner_fallback` | Kế hoạch không dùng được; vẫn giữ truy hồi dự phòng hiện có |
| Model | `timeout`, `rate_limit`, `provider_access_denied`, `http_error`, `connection_error` | Lỗi transport; xem `http_status`, `error_type`, stage và thời gian |
| Đầu ra model | `model_output_truncated` | Provider báo `finish_reason=length`; đầu ra có thể thiếu JSON |
| Sinh nháp | `generation_invalid_json`, `generation_empty_answer` | JSON không parse được hoặc answer rỗng/chỉ dấu câu |
| Nguồn hợp đồng | `contract_citations_missing` | Answer nhắc Điều đã truy hồi nhưng danh sách nguồn sau xác minh còn thiếu |
| Nguồn hợp đồng | `contract_citations_unverifiable` | Model khai báo nguồn không nằm trong tập nguồn hợp lệ; bị lọc |
| Nguồn luật | `legal_citation_mismatch`, `checker_source_mismatch` | Mã nguồn/Điều/quote/mã dòng không khớp nguồn thật |
| Checker | `checker_invalid_json`, `checker_schema_invalid`, `checker_*_schema` | Bản kiểm chứng không có kết luận/định dạng cần thiết; không đồng nghĩa answer sai luật |
| Checker | `checker_out_of_scope` | Checker đánh giá câu trả lời ngoài phạm vi câu hỏi |
| Checker | `checker_unsupported` | Checker đánh giá nhận định chưa được nguồn hỗ trợ |
| Checker | `checker_coverage_incomplete` | Không trả đủ mã phần nguồn để backend xác minh coverage |
| Checker | `checker_relevant_provision_uncovered` | Có phần nguồn liên quan chưa được answer bao phủ |
| Bản soạn | `proposal_schema_invalid`, `proposal_validation_failed`, `checker_conditions_lost` | Cấu trúc/câu chữ/điều kiện bản soạn chưa đạt |
| Số liệu | `revision_unsupported_quantities`, `proposal_unsupported_quantities` | Tự thêm mức tiền/thời hạn hoặc số liệu chưa có căn cứ |
| Hết lượt | `retry_budget_exhausted` | Hệ quả cuối; xem `cause_code` và sự kiện `checker_rejected` trước đó để biết nguyên nhân |
| Phân tích | `judge_unparsable`, `analysis_incomplete` | Judge không có đầu ra dùng được hoặc có Điều chưa kiểm |

`contract_citations` ghi `field_present`, `field_is_list`, `retrieved_count`, `claimed_count`, `verified_count` và `missing_clauses`. Nhờ vậy biết nguồn thiếu từ đầu ra model hay mất khi xác minh. Không tự điền nguồn vào answer chỉ để test qua. `response_ready` ghi số nguồn ở state và message; JSON còn ghi việc hai danh sách có khớp nhau không.

`stage_end=ok` chỉ xác nhận hàm đã chạy xong. Một checker có thể chạy xong nhưng trả verdict từ chối; phải đọc `checker_result`, `checker_rejected`, `draft_rejected` và kết quả terminal. Lỗi model/DB thật có `stage_end=failed`, loại exception và vị trí file/dòng/hàm; không có nội dung exception. `memory_save_returned` chỉ xác nhận hàm lưu đã trả về, không cam kết store đã ghi vì adapter memory hiện có thể tự xử lý lỗi.

Với `checker_out_of_scope` hoặc `checker_relevant_provision_uncovered`, feedback nội bộ cho lượt sửa giữ cả issue cụ thể do checker trả về; không chỉ nhắc “đúng phạm vi” hoặc chép nguyên khoản luật. Issue không đi vào log và không thay điều kiện chấp nhận. Khi phân xử lỗi model/checker, phải đối chiếu câu hỏi gốc, nháp, phần nguồn được dùng và issue của đúng lượt; `resolved_question` do planner tạo không được coi là yêu cầu bổ sung.

Với `legal_citation_mismatch`, bước gắn link không tự chuyển Lx sang nguồn khác dù chỉ có một nguồn cùng số Điều. Dẫn chiếu đủ điểm–khoản–Điều được giữ nguyên mã khi chuỗi tham chiếu đó khớp chính xác trong chính nguồn đang dẫn, rồi vẫn qua checker. Nếu không đủ để xác minh, model phải nói rõ Điều chứa quy định. Sai điểm/khoản/Điều hoặc chỉ nhắc chung một Điều khác vẫn bị bác. Việc chuẩn hóa dấu ngoặc/khoảng trắng giữ nguyên ID; nháp không khớp chưa tới checker và không được ghi thành tin nhắn thành công.

Các dòng chẩn đoán không ghi câu hỏi, hợp đồng, prompt, raw answer, feedback, body lỗi, tool args hay token. Log vẫn chứa ID vận hành để đối chiếu request. Context được dọn khi xong/lỗi/cancel, không trộn giữa request đồng thời; được kiểm bằng test chạy hai request và `asyncio.to_thread`.

## Probe nhanh bằng dữ liệu giả lập

```powershell
$probeId = 'qa-diag-' + [guid]::NewGuid().ToString('N')
docker exec contractlens-api-1 python -u /app/scripts/diagnose_qa_live.py --run-id $probeId --output /tmp/$probeId
```

Runner tạo tài khoản và DOCX giả lập mới, hỏi đúng Điều đang áp dụng qua HTTP và lưu summary/answer của dữ liệu giả. Không lưu thông tin đăng nhập. Probe kiểm câu trả lời hoàn tất, version và nguồn Điều; không phân tích lại toàn hợp đồng hoặc chạy vòng duyệt/áp dụng. Dùng `verify_report_chat_live.py` cho vòng đầy đủ.

Hồi quy: `test_qa_diagnostics.py` kiểm JSON/SSE, nguồn thiếu/nguồn bị loại/nguồn hợp lệ, JSON checker sai, scope, unsupported, timeout, đầu ra bị cắt, bảo mật log và tách trace đồng thời. `test_party_extraction.py` tiếp tục xác nhận tool args và PII không lọt vào log callback model.
