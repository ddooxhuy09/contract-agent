# Đọc lỗi QA và phân tích theo từng bước

Feedback lượt sửa gộp đủ lỗi từ hai checker; lỗi nội dung được ưu tiên hơn lỗi schema để không tái dùng nháp sai. Mọi mã `uncovered` đều kèm nguyên văn trong feedback, không chỉ phần đầu; chỉ dẫn sửa đặt sau toàn bộ phụ lục nguồn. Không tăng số lượt hoặc bỏ validation.

Kiểm chứng QA hiện dùng hai nhánh song song trong node hiện có: `qa.checker.facts` kiểm đủ từng câu A về dữ kiện/phạm vi; `qa.checker.legal` kiểm luật, proof và toàn bộ coverage. Cả hai phải đạt. `contract_facts_supported` ở nhánh luật chỉ bắt buộc khi có proposal P, tránh lỗi do hai schema cùng đòi một cờ dư cho QA thường. Thời gian checker là stage ngoài `qa.checker`, không cộng hai stage con đang chồng nhau.

Coverage dùng một định dạng trực tiếp: `provision_checks` có đúng mọi mã phần nguồn làm khóa,
bao gồm `.lead`; giá trị từng mã là `covered`, `uncovered` hoặc `irrelevant`. Mọi khóa bắt buộc
trong schema. Backend vẫn kiểm toàn bộ tập mã, kiểu phân loại và nhất quán với proof; phần thiếu
hoặc chưa kiểm không được tự điền. Không dùng dãy/range hoặc định dạng ba nhóm cũ. Chọn biểu diễn
rõ ràng này sau khi phép đo thật phát hiện model bỏ mã ở dãy nén; chấp nhận output dài hơn.
`returned_provisions` đếm các mã được model phân loại thật. `text_ref` là mảng tham chiếu các đoạn khớp duy nhất trong
chính nguồn, nối bằng xuống dòng (ID rỗng là dòng trống). Mọi đoạn đều khôi phục đúng nguyên văn;
không khớp chắc chắn hoặc không nhỏ hơn thì giữ text đầy đủ. Các marker chỉ định vị, không phải
ID provision để trả trong proof. Toàn văn nguồn và schema/cap kiểm chứng giữ nguyên.

Checker có hai nhánh đồng thời bên trong node `generate`, không thêm node/cạnh LangGraph:
`qa.checker.facts` kiểm từng câu với nguyên câu hỏi/hợp đồng; `qa.checker.legal` đối chiếu toàn bộ
nguồn luật và coverage, gồm cả nguồn nháp chưa dẫn. `qa.checker` là thời gian đợi cả hai nhánh;
không cộng hai nhánh vào tổng vì chúng chồng thời gian. `parent_stage` của `llm_request` phân biệt
hai loại request. `fact_scope_result` phải đủ `statements > 0`, `rejected=0`, `issue_count=0`;
đồng thời `checker_result` phải đạt đủ schema/proof/coverage. SSE done chỉ phát sau cả hai.
`checker_fact_scope_unsupported` và `checker_statement_unsupported` yêu cầu sửa nháp; lỗi schema
vẫn dùng lượt retry checker hiện có. Schema `statement_checks` kiểm đủ mọi câu A, không chỉ verdict
tổng. Nguồn/hợp đồng đầy đủ giữ nguyên; không cắt input, đổi model, giảm budget hay tăng số lượt.
Test cancellation xác nhận hai task được hủy/drain; không có request mồ côi sau hủy.

Lỗi giao thức checker (JSON/schema/coverage không hợp lệ) được giữ mã máy trong feedback nội bộ. Lượt `generate` kế tiếp dùng lại đúng nháp đã qua validation và kiểm lại toàn bộ validator + checker cùng nguồn, không gọi LLM sinh nháp lại. Vẫn dùng ngân sách tối đa 2 lượt hiện có; không thêm retry/node/checkpointer. Lỗi nội dung vẫn sửa nháp như trước, kết quả chưa đạt không được phát. Dẫn chiếu nội bộ được so tọa độ Điều/khoản/điểm của chính nguồn, không ép lặp nguyên văn từ nối; gán trực tiếp sai Điều, bịa tọa độ hoặc mượn nguồn khác vẫn bị chặn.

Coverage checker chỉ dùng bảng mã → phân loại trực tiếp ở trên. Backend kiểm tập khóa, kiểu ID, tính rời nhau và phủ đủ mọi mã đúng một lần; phần thiếu/sai ở `uncovered` vẫn bị bác, phần được dùng làm proof không được xếp `irrelevant`. Không giữ bảng boolean/đường xử lý định dạng cũ. Toàn văn nguồn và mọi phép đối chiếu vẫn giữ nguyên. Test: `test_qa_checker_coverage_partition.py`.

Validator trích dẫn phân biệt Điều được viện dẫn trực tiếp với dẫn chiếu nội bộ có nguyên cụm từ trong chính nguồn Lx. Các cụm “theo …” / “trừ trường hợp …” chỉ được chấp nhận khi khớp toàn văn nguồn tương ứng; số Điều bịa, nguồn khác hoặc gán trực tiếp sai Điều vẫn bị chặn. Checker ngữ nghĩa và coverage vẫn chạy sau validator. `_retrieve_contract_docs` giữ các mục công việc/thời hạn do `extract_job_context` nhận diện theo tiêu đề, không cố định số Điều; cờ nội bộ `qa_background` giữ dữ kiện này khi lọc theo planner. Không cắt văn bản hợp đồng đã chọn ở 8.000 ký tự. Planner nhận tối đa 4 luật đã xác minh trong corpus; truy hồi bổ sung top-1 cho văn bản được yêu cầu nhưng bị shared top-k bỏ sót. Không cố định model hoặc thêm ngoại lệ theo câu hỏi. Regression: `test_qa_source_references.py`, `test_general_qa_retrieval.py`.

Planner và sinh nháp QA Vilao dùng effort riêng qua `VILAO_QA_PLANNER_REASONING_EFFORT` và `VILAO_QA_GENERATION_REASONING_EFFORT` (mặc định `none`; `provider_default` bỏ tham số). Model vẫn lấy từ cấu hình, provider khác không đổi. Giữ đầy đủ nguồn, output budget, validator, checker độc lập và retry. Planner không mở rộng yêu cầu đề xuất câu chữ thành thủ tục triển khai; payload checker đánh dấu `proposal_stage=draft_for_review`. Giai đoạn nháp không miễn kiểm nguồn hoặc điều kiện của nhận định thủ tục thực sự được nêu. Test cấu hình: `test_qa_checker_options.py`; đối chứng checker và 10 lượt HTTP/SSE: `outputs/qa-flow-fix-20261221/`.

Benchmark 10 lượt (`outputs/qa-stability-10-20261221/`) giữ cả terminal `error` và lượt chậm: latency tới error không được tính là đáp án đạt. Báo riêng tỷ lệ done/kiểm chứng, tỷ lệ đạt dưới ngưỡng và p95 với phương pháp rõ ràng; 10 mẫu dùng nearest rank cho p95 nên bằng max. Runner lưu đủ số lượt trước khi báo thất bại tổng, không gọi lại để thay mẫu lỗi. Đối chứng trước tối ưu planner/sinh nháp: mean 25,99 giây, p95 51,27 giây; 9/10 done, 7/10 vừa verified vừa dưới 30 giây.

`VILAO_QA_CHECKER_REASONING_EFFORT` điều khiển riêng effort checker (`none` mặc định), độc lập với model đang cấu hình; `provider_default` bỏ tham số effort. Giữ nguồn, schema, cap, timeout và các điều kiện chấp nhận. Prompt nhắc kiểm đủ điều kiện/thời hạn/nhánh áp dụng của thủ tục mà answer đã hướng dẫn, cả khi `check_source_coverage=false`; không bắt chép thủ tục ngoài phạm vi vào hợp đồng. Không thay analysis/provider khác; planner/generation có effort độc lập. Khi đo toàn QA, `qa.retrieve` đã gồm `qa.plan`, `qa.generate` đã gồm `qa.checker`; không cộng trùng hai bước con. Benchmark `outputs/qa-latency-20261221/` chạy lại planner/retrieval, dùng checkpoint RAM và memory DB namespace riêng rồi dọn; số đo pipeline không gồm HTTP/auth/lưu conversation của tầng ứng dụng hoặc khởi động model embedding. Có thêm cặp đo HTTP/SSE thật qua `done` trên hội thoại tạm, gồm persistence và nhả khóa. Không coi replay generation/checker từ nguồn lưu sẵn là latency toàn QA.

Checker dùng `text_ref` để tránh gửi lặp nguyên văn khoản/điểm đã có trong `legal_sources`. Đoạn tương ứng được bao bằng `⟦Lx.n⟧` / `⟦/Lx.n⟧` ngay trong toàn văn; các dấu chỉ định vị, không là nguồn hay nội dung luật mới. Các phần có thể chồng nhau hoặc là lời dẫn dùng chung. Chỉ dùng tham chiếu khi khớp chính xác, duy nhất trong đúng nguồn và tổng biểu diễn ngắn hơn, tính cả hướng dẫn đọc mã; thiếu/khác định dạng/trùng vị trí hoặc ít dữ liệu lặp thì giữ `text` đầy đủ. Hướng dẫn chỉ thêm khi payload thực sự dùng tham chiếu. Không cắt nguồn hoặc đổi state, schema, validator, budget hay model cấu hình. `prompt_chars` và `input_tokens` cho biết thay đổi kích thước; phải đối chiếu latency trên cùng fixture, không suy số token giảm là thời gian chắc chắn giảm.

Vilao generation và checker dùng stream nội bộ, `ainvoke` ghép đủ JSON để có `first_reasoning_ms`/`first_content_ms` trên mỗi lượt thật. `parent_stage` phân biệt hai bước. Đây không phải thời điểm UI được phép hiện đáp án: API SSE chỉ phát tiến trình rồi terminal cuối sau kiểm chứng. Số đo provider còn biến động, không suy streaming luôn nhanh hơn non-streaming.

`checker_unsupported` có thể đến từ thiếu chủ đề truy hồi: khi rà toàn hợp đồng, `_whole_contract_articles` phải gọi `topic_articles(..., all_topics=True)` cho từng Điều, vì một Điều có nhiều chủ đề trong thân dù tiêu đề chỉ nêu một nội dung. Không bật chế độ này cho mọi câu hỏi hẹp. Ca đối chứng `outputs/qa-retry-root-cause-20261216/`: nháp gộp đồng ý/trả lương làm thêm vào nguồn chỉ quy định giờ làm việc bình thường, nên checker bác đúng; sửa truy hồi và hướng dẫn từng vế có căn cứ, giữ nguyên checker.

`llm_response` ghi thêm các số đo provider cung cấp: `input_tokens`, `output_tokens`, `reasoning_tokens`, `cache_hit_tokens` và `reasoning_chars`. Transport Vilao streaming ghi `first_reasoning_ms`/`first_content_ms` để phân biệt chờ token đầu với thời gian trước JSON; checker production chỉ cho validator dùng verdict hoàn chỉnh. Không giữ hoặc log `reasoning_content`; metadata thiếu/sai dạng không được làm hỏng response. Không suy thời gian suy luận chính xác của lượt cũ chưa có số đo từ số token của một lượt khác.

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
Lỗi QA ngày 20/12/2026: `checker_result.missing_fields` chỉ chứa tên field trong schema do backend tạo, không ghi raw verdict/prompt. Khi có proposal mà `contract_facts_supported` thiếu hoặc không phải boolean, trả `checker_schema_invalid`; giá trị `false` thật vẫn là `checker_contract_facts` và chuyển tiếp issues cụ thể cho vòng sửa. Việc thiếu kết quả checker không chứng minh hợp đồng bị mô tả sai. Scope của sửa một phần không đồng nghĩa toàn bộ Điều đã hợp pháp; mọi thay đổi thực tế và citation vẫn được kiểm. Request HTTP 422 phải đọc chi tiết validation; log chỉ có status không đủ xác định field gây lỗi.

Replay LLM thật xác nhận có response kết thúc `stop` nhưng thiếu dấu đóng object ngoài. Checker chỉ đọc một object ngoài hoàn chỉnh rồi kiểm schema, không dùng object con từ JSON bị cắt hoặc chọn giữa nhiều object. JSON hoàn chỉnh sai schema vẫn được phân biệt với JSON không hoàn chỉnh. Schema đặt đối chiếu trước các trường kết luận; không tự thêm dấu đóng hay suy ra kết luận còn thiếu.

## Log token và chi phí cho lượt kiểm tra câu lỗi

evaluation.qa_failed_budget prepare chỉ đọc log cũ và tạo snapshot/PLAN.json, không gọi model. Tập đề xuất gồm 19 câu chưa đạt từ r7 đã chấm đủ; không cộng riêng các ca HTTP 402 của lượt r8 bị ngắt. Giá chib/deepseek-v4.1-flash được ghim cùng URL và ngày kiểm tra trong plan. Người dùng duyệt ngân sách trước khi tạo APPROVAL.json chứa approved=true, plan_sha256 và budget_limit_vnd. Runner từ chối khi thiếu/sai phê duyệt, thay source/input/gold, khác model/cấu hình, giá quá ngày đã xác minh hoặc chạy lặp một plan đã có usage/kết quả.

Callback sẵn có đi qua context của qa.plan, qa.generate và qa.checker, kể cả luồng asyncio.to_thread. Mỗi request có reservation rồi usage, gồm case ID, stage, số thứ tự request, input/output/total, cached input, reasoning token, trạng thái usage, lỗi HTTP an toàn và chi phí tính theo bảng giá. Không ghi prompt, đáp án, header hoặc API key vào log chi phí. Summary của luồng phân tích hợp đồng giữ cấu trúc cũ.

Reasoning là thông tin phân tách trong output, không cộng phí hai lần. Cache read được giảm giá chỉ khi API có số rõ ràng. Thiếu usage là null/unknown, không coi như 0 đồng. provider_billed_cost_vnd luôn null vì chưa có dữ liệu hóa đơn xác minh; token_priced_cost_vnd là ước tính theo usage và bảng giá. Phí tối thiểu áp dụng theo từng request.

Runner kiểm tra mức dự phòng ngay trước mỗi HTTP payload, chạy tuần tự và dừng trước request vượt dự phòng, sai model hoặc trần số request. Lỗi API đầu tiên, thiếu usage và lỗi ghi log đều chặn request sau. Lượt bị ngắt được đánh dấu budget_interrupted, không giả thành kết quả chất lượng hoàn chỉnh. Nếu payload không khai báo max_tokens, dự phòng theo kích thước context công khai 1.048.576 token; không tự thêm cap hoặc thay effort vào request. Đây là giới hạn theo mô hình giá ước tính, không phải công cụ khóa hóa đơn của nhà cung cấp.

Lượt 200 câu dùng python -m evaluation.qa_full_budget để chuẩn bị offline. Chỉ sau khi duyệt PLAN đầy đủ, chạy evaluation.qa_failed_budget run --full-dataset --output /result trong snapshot worker. Chế độ full_200 kiểm đủ hai input đã khóa, không dùng phê duyệt của lượt lỗi để mở rộng phạm vi. Bộ ledger và chính sách thiếu usage/ngân sách giữ nguyên. Planner provider_default, generation low, checker none được ghim qua môi trường của worker để so cùng cấu hình trước đó.
