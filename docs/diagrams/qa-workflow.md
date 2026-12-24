# QA workflow (LangGraph)

Nguồn theo ngày được kiểm tra cả cửa sổ văn bản và Điều/khoản/điểm: hết hiệu lực một phần không đồng nghĩa mọi Điều bị loại. Vector search giới hạn ứng viên trước khi kiểm tra cây hiệu lực; augmentation thay nguồn BLLĐ gốc đã tìm được bằng phần tương ứng trong bản hợp nhất theo ngày. Câu thẩm quyền có thể cần nghị định hướng dẫn bên cạnh luật khung; số Điều được đọc từ tiêu đề trong văn bản đã xác minh. Không đổi node, retry, model hoặc tiêu chí chấm.

Feedback lượt sửa gộp đủ lỗi từ hai checker; lỗi nội dung được ưu tiên hơn lỗi schema để không tái dùng nháp sai. Mọi mã `uncovered` đều kèm nguyên văn trong feedback, không chỉ phần đầu; chỉ dẫn sửa đặt sau toàn bộ phụ lục nguồn. Không tăng số lượt hoặc bỏ validation.

QA độc lập có I/O chọn nguồn trong node `retrieve`, sau augmentation và trước tạo `_legal_context`/`_legal_provisions`. Model cấu hình chỉ chọn/xếp hạng ID nguồn có thật; giữ nguồn phụ thuộc, Điều yêu cầu và quy tắc tính hạn. Kết quả chọn sai định dạng giữ cả tập ứng viên; lỗi API/ngân sách truyền ra ngoài. Các nguồn được giữ nguyên toàn văn và đánh lại Lx trước generation/checker; không thêm blurb ngoài tập nguồn đã chọn. Không thêm node/cạnh LangGraph, không đổi model/checker/retry. Planner trả thêm `requests_draft` boolean: hỏi về việc sửa đổi không tự chuyển sang soạn proposal; không thêm lời gọi LLM. Diagnostic stage: `qa.rerank`; kiểm thử nguồn đã lưu dùng `qa.rerank.screen`. Khi planner không có kế hoạch hợp lệ, QA độc lập vẫn dùng nhánh tìm luật độc lập theo câu gốc trước fallback chung; không thay retry hoặc thêm lời gọi model.

Trong `retrieve`, câu hỏi độc lập chỉ dùng phần đề A–D để chọn topic bổ sung và số Điều yêu cầu; planner/generation vẫn nhận đủ phương án. Phạm vi viên chức/công chức và chế độ bảo hiểm không tự kích hoạt nhóm Điều về chấm dứt HĐLĐ. Tìm kiếm phục hồi giữ đúng chế độ trong đề, vẫn giữ nguồn áp dụng chung/văn bản hỗn hợp. Mỗi nguồn được giữ nguyên toàn văn; không đổi node/cạnh, model hoặc checker. Hồi quy: `test_qa_retrieval_precision.py`.

Checker hiện tách kiểm dữ kiện/phạm vi khỏi khối nguồn luật dài. Hai task độc lập dùng cùng model
và effort đang cấu hình, chạy song song trong node hiện có, đợi đủ trước khi chấp nhận. Mỗi câu
được kiểm riêng; coverage gồm cả nguồn ngoại lệ nháp không viện dẫn. Câu hỏi hẹp không lấy thêm
chủ đề luật từ các phần không được hỏi của cùng Điều hợp đồng; nguyên văn Điều vẫn giữ làm dữ kiện.
Nhánh dữ kiện/phạm vi luôn bắt buộc cho từng câu A. Cờ `contract_facts_supported` của nhánh luật chỉ dùng khi kiểm proposal P; QA thường không có field trùng này. Hướng dẫn phạm vi được đặt sau toàn bộ phụ lục nguồn của generation, vẫn giữ đầy đủ lời dẫn/điều kiện.

Calendar facts có thể bổ sung phép cộng ngày/tháng thiếu năm từ thời lượng trong nguồn. Không suy ngày nhận từ ngày gửi hoặc đoán thứ/ngày nghỉ; không thêm cạnh/node hoặc làm lỏng checker. Hướng dẫn theo câu hỏi nằm trước generation, kết quả vẫn qua các validator hiện có.

Theo dõi chi phí của benchmark câu lỗi lấy usage qua callback ở planner/generation/checker. Bộ điều khiển ngoài đồ thị kiểm phê duyệt và dự phòng trước HTTP, ghi usage theo từng request và dừng lượt đánh giá nếu không đủ ngân sách hoặc thiếu usage. Model, prompt, schema và các cạnh kiểm chứng trong snapshot không đổi. Xem [log chi phí](../QA_DIAGNOSTICS.md#log-token-và-chi-phí-cho-lượt-kiểm-tra-câu-lỗi).

Trong cạnh retry `generate → generate` hiện có, nếu lỗi do định dạng checker thì tái dùng nháp đã được kiểm tra cấu trúc, rồi kiểm lại toàn bộ validator/checker cùng nguồn. Nếu lỗi nội dung thì gọi sinh nháp như trước. Ngân sách vẫn tối đa 2 lượt; không thêm node/cạnh hoặc chấp nhận JSON thiếu.

Checker vẫn đọc đủ nguồn và phân loại từng mã vào đúng một trong ba nhóm `covered` / `uncovered` / `irrelevant` trong object `provision_checks`. Backend giữ guard đầy đủ, không đổi input, node/cạnh, retry, budget hoặc model.

Coverage trả trực tiếp mọi mã phần nguồn làm khóa bắt buộc, giá trị covered/uncovered/irrelevant.
Backend kiểm đủ toàn bộ tập mã; không tự phân loại phần thiếu, không dùng dãy/range. `.lead` vẫn
được kiểm riêng như mọi phần khác. Chấp nhận kết quả dài hơn để tránh lỗi bỏ mã khi nén dãy.
`text_ref` là mảng đoạn nguồn khớp duy nhất, nối lại được đúng từng ký tự của phần gốc. Đây chỉ
là đổi biểu diễn lặp; toàn văn, mọi điều kiện/ngoại lệ và hai nhánh kiểm vẫn được giữ đầy đủ.

Trong contract IO, dữ kiện công việc/thời hạn được nhận diện theo tiêu đề và giữ qua bước lọc planner. Planner chọn tối đa 4 luật; legal IO bổ sung nguồn cho luật bị shared top-k bỏ sót, vẫn xác minh hiệu lực và giữ nguyên văn. Validator citation nhận dẫn chiếu nội bộ chỉ khi khớp đúng nguồn; checker vẫn kiểm toàn bộ nhận định sau đó. Không thêm node/cạnh hoặc thay model.

Planner/generation dùng effort cấu hình riêng (mặc định `none`, `provider_default` bỏ override), không đổi model hoặc node/cạnh. Nháp chưa áp dụng được checker đối chiếu nội dung; hướng dẫn thủ tục thực sự vẫn cần đủ điều kiện. Xem [cấu hình](../QA_DIAGNOSTICS.md) và [10 HTTP/SSE](../../outputs/qa-flow-fix-20261221/REPORT.md).

Nội bộ `retrieve` có hai task độc lập; không thêm node/cạnh LangGraph. Nguồn và memory chỉ được đưa sang generation sau fan-in. I/O/embedding đồng bộ của nguồn chạy worker với revision/diagnostic ContextVar; lỗi hoặc cancel hủy/drain peer trước khi thoát.

Hủy task không cưỡng bức dừng được worker đồng bộ đã chạy: truy vấn đọc đó có thể hoàn tất trong nền, kết quả không được publish sau hủy. Audit cap/fan-out/reducer của analysis và phép đo HTTP/SSE thật: [báo cáo 21/12](../../outputs/qa-http-under30-20261221/REPORT.md).

```mermaid
flowchart LR
  R[retrieve] --> C[contract IO]
  R --> M[memory async]
  C --> P[planner]
  P --> L[legal IO]
  L --> A[augmentation IO]
  A -->|independent QA| S[source selection IO]
  A -->|contract QA| J[fan-in]
  S --> J
  M --> J
  J --> G[generate]
  G --> F[fact and scope checker]
  G --> K[full legal checker]
  F --> B[both must pass]
  K --> B
  B --> V[validators / remember / persistence]
  V --> D[SSE done]
```

Thảo luận sửa hợp đồng dùng `require_coverage=True` cùng `proposal_claims`: mọi khoản/điểm của nguồn đã truy hồi phải được phân loại, mọi P vẫn phải kiểm riêng. Khung proposal không loại bảng coverage. Checker Vilao stream nội bộ và ghép đủ verdict trước validator; không phát token nháp ra API.

Checker đối chiếu đầy đủ điều kiện bắt đầu, thời hạn thông báo và nhánh không đủ điều kiện/không đạt thỏa thuận của chính thủ tục mà answer đã hướng dẫn, kể cả khi `check_source_coverage=false`. Thiếu điều kiện bắt buộc vẫn bác; không yêu cầu soạn mọi thủ tục vào hợp đồng hoặc mở rộng ngoài câu hỏi. Tùy chọn effort không thay validator, nguồn hay graph.

Nháp thảo luận được nhắc đối chiếu các điều kiện đó ngay lượt đầu, trước checker độc lập. Không đổi output budget generation hay tự chấp nhận nháp; khi chưa đạt vẫn đi cạnh retry hiện có. Số đo HTTP/SSE tính tới `done`, bao gồm planner/retrieval và persistence/nhả khóa; checkpoint RAM chỉ dùng trong nhóm benchmark pipeline riêng.

Trong checker của `generate`, `_checker_evidence` gắn mã phần kiểm chứng vào toàn văn nguồn và dùng `text_ref` thay đoạn lặp chỉ khi khớp nguyên văn duy nhất trong đúng Lx; phần không khớp vẫn giữ toàn văn riêng. Các nguồn, mã khoản/điểm, schema, coverage, validator, hai lượt sinh và model cấu hình giữ nguyên; không thêm node hoặc cạnh.

Vilao generation bind effort generation đã cấu hình và `stream=True` riêng để đo token đầu. Checker cũng stream nội bộ, vẫn ghép đủ JSON trước validator; nhánh thảo luận kiểm thêm coverage cùng proposal. Luồng nội bộ: token provider → ainvoke ghép đủ JSON → code validators → checker → remember → END → done; token/reasoning không phát ra SSE user. Không cắt nguồn, giảm cap, bỏ checker hoặc đổi node/cạnh/retry. Provider khác và mặc định cache không đổi. Chi tiết checker lịch sử ở `../QA_CHECKER_REVIEW_20261216.md`, đối chứng generation cũ ở `outputs/draft-performance-20261216/`.

Trong nhánh toàn hợp đồng, `retrieve` lấy chủ đề từ toàn thân mỗi Điều (`topic_articles(..., all_topics=True)`), ghép đủ Điều luật không có cap rồi truyền vào `generate`. Không đổi node/cạnh hoặc checker. Mỗi vế kết luận phải có nguồn trực tiếp, không dùng nguồn của vế trước để kết luận thêm nội dung khác. Hồi quy: `test_qa_whole_contract.py`; đối chứng nháp/checker và bảo toàn nguồn ở `outputs/qa-retry-root-cause-20261216/`.

Checker giữ nguyên vị trí trong `generate`, model, output budget, nguồn và điều kiện bác. Effort Vilao lấy riêng từ `VILAO_QA_CHECKER_REASONING_EFFORT` (`none` mặc định; `provider_default` bỏ tham số), độc lập với policy planner/generation/analysis/provider khác. Payload bổ sung bảng tra mã dòng → mã nguồn và mã nguồn → mã khoản/điểm, không chứng nhận nội dung hoặc loại dòng trống chỉ mục. Metadata token và thời điểm token đầu giúp tách độ trễ provider khỏi validation Python; không phát nháp/reasoning đến client. Đối chứng cũ ở `outputs/checker-performance-20261216/`, toàn pipeline ở `outputs/qa-latency-20261221/`.

Đồ thị hỏi đáp trong `app/agents/qa_agent.py`.

Ghi chú rà toàn hợp đồng yêu cầu `cited_clauses` chứa cả Điều được nhận xét không cần ưu tiên sửa/chưa đủ căn cứ, giữ riêng số Điều luật. Không tự bổ sung mã nguồn bằng regex và không thay điều kiện checker. Đối chứng đúng phiên ở `outputs/current-session-flow-20261215/`.

Vòng đời SSE sau đồ thị: `retrieve → generate (kiểm chứng/sửa nội bộ) → remember → END → lưu đề xuất → nhả khóa → done`. Use case chờ pipeline đóng trước terminal event; lỗi cuối luồng hoặc nhả khóa thất bại chỉ trả `error`. Client dừng tại `done`, không chờ EOF/hủy transport; danh sách hội thoại làm mới nền và không giữ trạng thái đang xử lý. Không đổi node/cạnh, checkpointer, checker hay ngân sách retry. Hồi quy: `test_contract_collaboration.py`, `frontend/src/lib/chatLifecycle.test.js`.

Câu “Điều khoản nào cần ưu tiên sửa?” và các cách hỏi chọn Điều cần sửa được coi là rà toàn hợp đồng. `retrieve` gọi `list_clauses` của phiên bản hiện hành, không dùng top-k hoặc để planner loại hết các Điều. `generate` nhận toàn văn đã lấy và ghi chú trả Điều cụ thể theo thứ tự ưu tiên, lý do/căn cứ và hướng xử lý; không mặc định hỏi gửi lại văn bản. Câu có số Điều hoặc chủ đề cụ thể vẫn dùng nhánh hẹp. Giữ nguyên node/cạnh, checker và hai lượt sinh/sửa. Hồi quy: `test_qa_whole_contract.py`.

Planner nhận câu hỏi gốc cùng ngữ cảnh follow-up, không nhận keyword mở rộng làm ý định mới. Truy hồi vẫn dùng keyword đó để tìm nguồn. Yêu cầu liệt kê danh mục không kích hoạt ghi chú “có phải chép thủ tục vào hợp đồng không”. Khi checker bác scope/coverage, lượt sửa nhận cả issue cụ thể và hướng dẫn chung; các điều kiện bác và cạnh retry không đổi. Prompt sinh trả đúng dạng liệt kê, không tự thêm chủ đề chỉ vì đã có nguồn. Đối chứng tại `outputs/qa-checker-root-cause-20261215/`; hồi quy tại `test_qa_answer_calibration.py`, `test_qa_turn_grounding.py`, `test_qa_diagnostics.py`.

Chẩn đoán giữ nguyên node/cạnh: `qa.request` bao JSON/SSE, các stage `qa.retrieve` (contract/legal/augment/memory), `qa.plan`, `qa.rewrite`, `qa.generate`, `qa.checker`, `qa.remember`, `qa.refusal`, `qa.finalize` dùng cùng `trace_id`. `llm.invoke`/`llm.invoke.sync` giữ `parent_stage` để biết lời gọi thuộc planner, sinh nháp hay checker. Các sự kiện `draft_rejected`/`checker_rejected` ghi mã lý do; `contract_citations` và `response_ready` ghi số nguồn trước/sau xác minh và trạng thái trả ra. `stage_end=ok` chỉ nghĩa hàm chạy xong, không thay kết luận kiểm chứng. Không ghi prompt/raw response/feedback/token. Xem [QA_DIAGNOSTICS.md](../QA_DIAGNOSTICS.md).

Transport Vilao dùng chỉ dẫn JSON chống phản chiếu cấu hình; schema nhiệm vụ vẫn nằm trong payload để backend kiểm đầy đủ. Checker bind effort theo cấu hình riêng, giữ 32.768 token đầu ra và read timeout 300 giây; Groq giữ cap 8.192 và structured schema hiện có. Giữ logic chấp nhận, nguồn/khoản/điểm, node/cạnh và hai lượt sinh. Phép thử HTTP lịch sử đạt 21/21; endpoint duyệt câu chữ giảm 357 → 75 giây, riêng checker 40 giây với 45 phần nguồn. Chi tiết đối chứng cũ và giới hạn: [CHECKER_OPTIMIZATION_20261215.md](../CHECKER_OPTIMIZATION_20261215.md).

Nhánh trả lời trực tiếp phân biệt bảng nguồn có sẵn với các nguồn thực sự dùng trong `answer`: không khai báo nguồn chỉ tham khảo/ngoài phạm vi. Prompt yêu cầu tự đối chiếu đủ các nhóm quyền, nghĩa vụ, điều kiện và ngoại lệ của nguồn được viện dẫn; định nghĩa phải giữ tiêu chí và hệ quả. Không suy hành vi bị cấm chỉ vì vắng trong danh sách quyền. Không lọc bớt nguồn sau khi sinh hoặc nới checker; `test_qa_explanation_scope.py` vẫn xác nhận nguồn Điều 13 đã khai báo phải qua kiểm đủ trước khi chấp nhận.

Trong `generate`, `answer` rỗng/chỉ dấu câu bị loại trước checker và JSON nháp được giữ trong `_rejected_draft` để lượt sửa nhận đúng đầu ra đã bị từ chối. Giữ nguyên bộ kiểm chứng và tối đa hai lượt sinh; JSON/SSE không phát hoặc lưu nháp lỗi vào lịch sử/bộ nhớ. Hồi quy: `test_qa_citation_drafting.py`, `test_qa_self_correct.py`. Đối chứng transport Vilao chưa tái hiện lỗi; phép thử phục hồi giả lập lượt đầu `answer="..."`, lượt hai và checker dùng Vilao thật với 4 nguồn/41 phần nguồn, không ghi lịch sử. Bằng chứng ở `outputs/qa_empty_answer_20261215/`.

Hỏi chọn giá trị thay thế giữ nguyên dữ kiện Điều hợp đồng nhưng truy vấn và topic anchor chỉ bám nội dung đang hỏi. Với mức lương, `qa_evidence` lấy Điều 90/91 cùng bảng mức và hiệu lực của nghị định được kho chọn theo ngày; nhận xét báo cáo không thay nguồn luật. `generate` nhắc giữ đúng giá trị/giới hạn cần trả lời, không chuyển sang mọi lỗi trong Điều. Các node/cạnh, bộ kiểm chứng và hai lượt sinh bên dưới giữ nguyên. Hồi quy: `test_qa_salary_scope.py`; tái hiện Vilao thật dùng nguyên payload, lịch sử trước lượt hỏi và report context từ checkpoint lỗi.

Trong `generate`, nhận diện câu hỏi về nghĩa vụ ghi hợp đồng dùng đúng ranh giới từ; nội dung bảo hiểm thất nghiệp trong bản cần kiểm không tự kích hoạt giới hạn cho câu hỏi “có cần ghi”. Bộ kiểm mã nguồn không dùng Điều của nhận định sau để bác trích dẫn diễn giải trước đó trên cùng dòng; mã đứng trước nhãn Điều vẫn được đối chiếu. Không thay node/cạnh, retry hay bộ kiểm chứng nhận định.

Trong `retrieve`, ý định muốn sửa nhưng chưa có câu chữ và chưa yêu cầu đánh giá bản sửa đi vào `generate` với ngữ cảnh soạn mới; không đưa nguyên câu yêu cầu làm “Nội dung đề xuất cần kiểm tra”. Yêu cầu soạn chế độ bảo hiểm được bổ sung nguồn chi tiết về đóng/căn cứ lương khi đã có Điều 168 BLLĐ. Không thêm node/cạnh, không nới kiểm số liệu hoặc ngân sách thử lại.

Trong `generate`, bản nháp được giữ nội bộ tới khi qua toàn bộ kiểm chứng. SSE chỉ phát tiến trình `step`, không phát `answer`; client chỉ hiện nội dung cuối từ `done`. Hết hai lượt sinh mà chưa đạt thì chỉ phát `error`, không phát `done` trước lỗi. Bản nháp bị loại không vào messages/history/memory; thông báo thất bại vẫn vào checkpoint/history theo luồng cũ. Bộ kiểm chứng, node/cạnh và giới hạn thử lại giữ nguyên. Prompt đặt câu trả lời trực tiếp trước phần giải thích; không ép kết luận chắc chắn khi thiếu nguồn. Test: `test_qa_self_correct.py` kiểm nháp không rò ra trước kiểm chứng, sửa thành công và hết lượt; `test_qa_streaming.py` vẫn kiểm transport LLM riêng.

Giải thích trực tiếp cho phép `proposals` vắng/null và chuẩn hóa thành danh sách rỗng trước kiểm định dạng; nhánh soạn sửa giữ kiểm cấu trúc. Retrieve nhận “dùng/trừ/sử dụng phép” để bổ sung căn cứ nghỉ hằng năm. Planner/generate/checker giữ thời điểm sự kiện của câu gốc (mang thai khác sinh con), không thay dữ kiện theo diễn đạt lại. Không thêm node/cạnh hoặc lượt thử.

Trong retrieve/generate, câu “nhưng mà … thì sao?” nhận ngữ cảnh từ chuỗi câu hỏi người dùng tới câu độc lập gần nhất; không lấy chủ đề từ câu trả lời AI sai trước đó. Checker nhận cùng `followup_context` để kiểm phạm vi cả câu trả lời lẫn câu hỏi làm rõ. Câu hỏi làm rõ sai phạm vi đi cạnh validation failed hiện có; không thêm node/cạnh hoặc ngân sách retry. Hồi quy: `tests/unit/test_qa_leave_followup.py`.

Trong generate của thảo luận phương án mới, prompt soạn tách khỏi kiểm bản sửa. Kiểm chứng bắt buộc từng proposal và điều kiện/ngoại lệ qua JSON Schema phẳng trên Groq, sau đó backend đối chiếu ID nguồn; không thay node/cạnh/retry. Guard trước lưu chặn bỏ khoản gốc hoặc tự đặt thủ tục hòa giải chung không giữ ngoại lệ. Số Điều hợp đồng được tách khỏi số Điều luật trong liên kết trích dẫn. Test JSON/SSE và kiểm chứng mô hình thật đã đối chiếu kết quả với Postgres checkpoint đọc lại từ graph mới.

Envelope UI `Trích đoạn đính kèm` là dữ liệu tham khảo, không tham gia nhận diện ý định kiểm bản sửa hoặc số Điều được hỏi. Các node dùng phần yêu cầu riêng; checkpoint/history giữ tin gốc. Trong generate, checker câu hỏi luật chung kiểm bao phủ nguồn, checker bản soạn chỉ kiểm các nhận định/câu chữ đúng yêu cầu. Request Groq của checker có `max_completion_tokens=8192`; JSON không hợp lệ hoặc kết luận không được hỗ trợ vẫn đi cạnh validation failed, không tăng retry hay bỏ kiểm chứng.

Kiểm đầy đủ nguồn trong `generate`: diễn đạt pháp lý của câu hỏi là dữ liệu phụ để hiểu câu gốc, không là căn cứ. Với câu luật độc lập dùng prompt ngắn. Trong cùng lượt kiểm chứng, checker đọc từng phần nguồn được viện dẫn (`provision_checks`) rồi mới đối chiếu từng dòng nhận định với `provision_ids` thật; phần liên quan chưa được trả lời quay về cạnh validation failed hiện có. Không thêm node, cạnh hoặc lượt thử.

Trong `retrieve`, mọi nguồn tìm được (kể cả GraphRAG fallback/labor_scope) đi qua `complete_legal_articles` trước chọn anchor: ghép các khoản/điểm của đúng Điều, gộp nguồn trùng, cắt phần tràn sang Điều sau và giữ provenance. Không lấy một vài khoản làm toàn bộ quy định. Planner chuẩn hóa cách nói đời thường; câu hỏi chung được trả theo các nhóm điều kiện có nguồn. Không đổi graph hay ngân sách retry.

Trong `retrieve`, planner đồng thời chọn số Điều hợp đồng thực sự liên quan; dữ liệu chưa chọn không được đưa sang `generate` cho câu hỏi hẹp. Không có Điều phù hợp thì nêu giới hạn tra hợp đồng và vẫn đối chiếu luật. Planner lỗi vẫn tra luật bằng câu gốc; `rewrite` lập lại plan. Trong `generate`, bộ kiểm chứng dùng mã dòng A/P thay vì diễn đạt lại nhận định, xác minh trích đoạn theo đúng thứ tự trong nguồn Lx. Node/cạnh và hai lượt sửa giữ nguyên.

Hồi quy phạm vi theo log 15:28 giữ nguyên node/cạnh: `retrieve` luôn tra luật của lượt hỏi, không dùng vấn đề khác trong hợp đồng để thêm blurb; `generate` chỉ nhận báo cáo cũ khi planner xác nhận người dùng đang hỏi báo cáo. Kiểm chứng yêu cầu cả `in_scope` và `supported` trước cạnh `remember`. Bản nháp có nguồn nhưng lạc đề vẫn đi cạnh validation failed, dùng hai lượt hiện có. Test JSON/SSE so sánh đáp án trả ra với checkpoint/history và nội dung ghi nhớ cuối.

Sửa 08/12/2026 giữ nguyên sơ đồ node/cạnh bên dưới. Trong `retrieve`, câu độc lập không lấy chủ đề hoặc ký ức từ lịch sử; planner tên luật phục vụ cả câu hỏi có hợp đồng và giữ nguồn tìm được khi bổ sung topic anchor. Trong `generate`, câu độc lập không nhận các câu trả lời cũ; `_grounding_feedback` gọi LLM kiểm chứng riêng với câu hỏi, dữ kiện và nguồn của lượt hiện tại, không dùng lịch sử hay báo cáo cũ làm căn cứ. Bản nháp thiếu nguồn, nguồn lệch hành vi hoặc kiểm chứng lỗi đi theo cạnh validation failed hiện có; hết hai lượt thì `finalize`, không lưu bản nháp vào `remember`. Bước kiểm chứng tăng số lần gọi LLM, không thay ngân sách retry hay schema API/SSE.

Vòng v9 giữ nguyên node/cạnh và hai lượt sinh: khi câu pháp luật độc lập yêu cầu người dùng tự cung cấp/giải thích quy tắc luật, nhánh generate trả feedback để mô hình nêu phần có căn cứ và phần còn thiếu trong answer. Câu hỏi dữ kiện (ngày hợp lệ, giấy hẹn, tỉnh, bản quyết định) vẫn được phép. Không dùng guard này để tự chọn Đúng/Sai. DS48 được chạy riêng một lần; kết quả khớp gold không thay thế thẩm định pháp lý về ngày nghỉ.

Vòng v8 giữ nguyên đồ thị: ngày tháng đơn lẻ không tự đưa thủ tục hành chính vào phạm vi BLDS. Ánh xạ 145/147/148 chỉ bổ sung khi câu nêu quan hệ dân sự; dữ kiện lịch ghi riêng khoảng cách hai ngày. Bộ kiểm câu trả lời yêu cầu sửa phép đếm bao gồm mâu thuẫn và không suy từ nguồn không nhắc ngày nghỉ thành hạn chót chắc chắn. DS48 giữ gold, cờ mơ hồ và kết quả không kết luận thay vì chọn lượt khớp nhãn nhưng sai lý do. Không đổi schema hay số lượt thử.

Vòng hồi quy v7 giữ nguyên đồ thị: tìm luật độc lập để tên do planner chọn sai không loại luật điều chỉnh; nạp một bước dẫn chiếu cùng văn bản; ngày trong đề nhận thêm Điều 145/147/148 và dữ kiện thứ trong tuần từ thư viện chuẩn. Việc áp dụng quy tắc ngày nghỉ vẫn phải đối chiếu phạm vi. Topic lao động của câu độc lập dùng câu gốc, tránh rewrite tự thêm ngành; nhận diện thêm “lương … thanh toán”. Không thay model hoặc số lượt thử. Kết quả chọn lọc không phải điểm toàn bộ mới.

Vòng sửa tiết kiệm v6 giữ nguyên node/cạnh và ngân sách LLM: scoped retrieval giữ cả câu hỏi gốc; tra Điều người dùng nêu trong văn bản kho xác minh; tên luật bỏ khác biệt dấu phẩy/khoảng trắng. Khi tên gợi ý không tồn tại hoặc không có nội dung tìm được, phục hồi nguồn theo đúng loại văn bản; kiểu “Luật” xét doc_type thay vì nhận thông tư có chữ Luật trong tiêu đề. Planner không được quyết định danh tính nguồn hay số Điều gold. Prompt tách chủ thể ban hành khỏi chủ thể xây dựng/trình/tổ chức thực hiện.

Sửa 07/12/2026 trong node retrieve hiện có: tách Điều bối cảnh khỏi Điều mục tiêu; tên luật tra theo đầu tên và đúng loại văn bản, tránh thông tư hướng dẫn chiếm chỗ luật gốc. Kết quả scoped retrieval ghép đủ các khoản của Điều thực sự được tìm thấy, không nhận số Điều do model tự đoán. Topic anchor ưu tiên thời giờ làm bình thường/lương thử việc/cắt lương. Không thêm node, cạnh, retry hoặc thay API.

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

Lượt duyệt có `review_only` và đã nhận diện nguyên văn bản sửa bỏ lời gọi planner trong node `retrieve`; truy vấn revision không dùng kết quả planner để chọn luật. Vẫn giữ nguyên truy hồi Điều hợp đồng, căn cứ theo bản sửa và chủ đề bản gốc, checker, hai lượt sinh và mọi cạnh hiện có. Nhận xét duyệt yêu cầu bốn mục kết luận/cần chỉnh/cần xác minh/lưu ý; giao diện mở thêm từng nhận xét, soạn yêu cầu sửa tiếp kèm nguyên văn và giữ thao tác áp dụng riêng. Hồi quy `test_qa_revision.py` kiểm nguồn trước/sau giống nhau và checker vẫn được gọi.

Với bản sửa, `revision_review_context` giữ nội dung đề xuất từ lượt người dùng hiện tại hoặc lượt người dùng gần nhất khi hỏi tiếp; Khi người dùng nhắc “bản mới”/“bản đó”, lấy riêng một blockquote trong mục “Gợi ý câu chữ” của câu trả lời ngay trước; không lấy kết luận AI làm căn cứ. Nội dung mới người dùng cung cấp được ưu tiên; chỉ chọn giữa nhiều bản khi có đúng một bản ghi rõ Điều đang hỏi, không lấy bản của Điều khác. Truy vấn luật bám bản mới, không thêm nội dung bản gốc vào truy vấn. Topic anchor bổ sung riêng các chủ đề của Điều gốc đang thay thế để kiểm tra trước khi khuyên giữ nguyên; các lệnh cấm được đánh dấu trong ngữ cảnh. Prompt tách đánh giá bản mới khỏi nội dung cũ và không khuyên giữ nội dung bị luật cấm vì bố cục/cân bằng hợp đồng. `generate` nhận riêng bản đề xuất được bọc bằng `fence` và hướng dẫn đánh giá/căn cứ/link/gợi ý câu chữ. Thiếu nội dung đề xuất dùng nhánh clarification hiện có. Không đổi node/cạnh, retry, checkpointer hoặc schema API/SSE; không tự ghi đè hợp đồng hay báo cáo; áp dụng chỉ qua use case duyệt riêng bên dưới.

Khi kiểm tra bản sửa, không đưa câu trả lời AI/ký ức cũ vào prompt đánh giá mới. `_unsupported_revision_quantities` kiểm tra số lần/mức tiền/thời hạn trong mục gợi ý với dữ kiện người dùng và nguồn luật; nếu thêm ngưỡng chưa được cung cấp, không lưu bản nháp đó và dùng lại nhánh generate với feedback, trong giới hạn retry hiện có. Khi đã xác định bản gợi ý ở lượt trước nhưng LLM vẫn hỏi gửi lại câu chữ, không lưu câu hỏi thừa đó; dùng cùng nhánh generate với feedback yêu cầu đánh giá bản đã có.

Trong node `retrieve`, `_retrieve_contract_docs` ưu tiên Điều nêu trong câu hỏi qua `get_contract_chunks().get_text_by_clause` của đúng hợp đồng. `contract_clause_references` bỏ tham chiếu có tên văn bản luật; `ground_qa_retrieval_query` thêm nội dung Điều đã lấy được vào truy vấn luật. Câu không chỉ số Điều giữ truy vấn trước đó. Không thêm node/cạnh hoặc đổi retry/checkpointer; thí nghiệm trước/sau ở `evaluation/contract_eval_v2/README.md`.

Câu hỏi rà toàn hợp đồng được nhận diện từ câu hỏi gốc, kể cả sau rewrite: `_all_contract_docs` lấy mọi Điều theo thứ tự; `_whole_contract_articles` lấy đủ chủ đề của từng Điều. Chế độ này không cắt hợp đồng/ngữ cảnh luật ở 16.000 ký tự, từng Điều luật ở 1.200 ký tự hoặc giới hạn 14 Điều luật. Khi không lấy được các Điều hợp đồng, không fallback sang top-k: dùng nhánh rewrite/refusal hiện có. Câu hỏi riêng một Điều giữ giới hạn ngữ cảnh cũ. Văn bản dài có thể vượt giới hạn của nhà cung cấp LLM; lỗi vẫn đi qua retry/finalize hiện có, không tự bỏ phần cuối để sinh kết luận.

Vòng v3: `qa_evidence.augment_legal_evidence` nhận diện chủ đề trong phạm vi lao động, tra chính xác Điều qua repository và ghép văn bản không lặp/tràn Điều kế tiếp. Dùng luật được resolver chọn theo ngày; ánh xạ số Điều 2019 không dùng cho luật đời trước. Khi có `topic_anchor`, không chèn thêm blurb cố định lệch chủ đề. `_legal_evidence` ghi metadata các nguồn thực để đánh giá; không thay schema/API. Prompt phân biệt thiếu dữ kiện với thiếu luật, còn `_verified_contract_citations` xác minh số Điều hợp đồng ở đầu ra.

V4: retrieval bổ sung Điều 1 để hiểu bối cảnh, ưu tiên chỉ căn cứ cốt lõi khi đã có; thêm nguyên tắc thỏa thuận và quyền tiếp cận Tòa án ở các chủ đề phù hợp. Phép đo/cost v4 ở `docs/bo_test_hoi_dong/CAI_THIEN_V4_KET_QUA.md`.

Mã hiện tại đã bỏ lượt LLM kiểm chứng bản nháp theo quyết định ngày 24/11/2026 (`evaluation/contract_eval_v2/DECISIONS.md`); các số đo khi còn lượt này là lịch sử, cần đánh giá lại trên bộ hợp đồng mới trước khi công bố cho bản hiện tại.
`app/agents/qa_agent.py`: `_retrieve_node`, `_route_after_retrieve`, `_rewrite_query_node`, `_generate_node`, `_route_after_generate`, `_refusal_node`, `_remember_node`, `_finalize_node`; node và cạnh ở `_graph_builder`. Ngưỡng điểm: `Settings.similarity_threshold`; giới hạn: `_MAX_RETRIEVAL_ATTEMPTS`, `_MAX_GENERATE_RETRIES`.

## QA pháp luật độc lập

Câu hỏi độc lập không có Điều hợp đồng dùng kế hoạch tìm luật trong node `retrieve`: `_general_legal_query` tách tên tối đa hai văn bản và nội dung cần tìm, không sinh số Điều hay đáp án. Repository xác minh tên và cửa sổ hiệu lực, rồi vector search giới hạn theo doc ID và `as_of_date`. Không xác minh được tên/không tìm được đoạn thì dùng truy xuất thường hiện có. Kế hoạch được reset mỗi lượt và giữ qua rewrite, không thêm node/cạnh hay đổi retry/checkpointer. GraphRAG loại văn bản tương lai/hết hiệu lực khỏi đầu ra kể cả khi không có nguồn thay thế; văn bản đã hết hiệu lực hôm nay vẫn có thể dùng trong cửa sổ lịch sử có ngày kết thúc đã biết.

`generate` nhắc rõ ngày áp dụng và phân biệt thiếu luật với thiếu dữ kiện. Không suy từ việc một đoạn không đề cập thành kết luận mệnh đề sai. Bộ trắc nghiệm nếu đủ căn cứ được yêu cầu mở đầu bằng kết luận rõ; đề mơ hồ vẫn giữ giới hạn. Nguồn corpus chính thức bổ sung cho thí nghiệm được ghi riêng trong `OFFICIAL_CORPUS_ADDITIONS.json`, không dùng gold làm đầu vào suy luận.
## Giả định chưa xác minh

- Giá trị cụ thể của hai hằng giới hạn chưa được ghi lại ở đây.

## Vòng làm việc với báo cáo và phiên bản

Đồ thị node/cạnh ở trên giữ nguyên. Trước `retrieve`, use case xác minh conversation và phiên bản, lấy mục báo cáo nguồn từ DB theo `report_id`/`item_id`, truyền góc nhìn và thiết lập scope đọc chunk/vector. `generate` có thể trả thêm đề xuất có cấu trúc và danh sách nguồn đã xác minh; history/checkpoint giữ metadata này. History/memory được lọc theo phiên bản, còn giao diện vẫn xem toàn bộ các lượt cũ.

Vòng duyệt bên ngoài graph: **mục báo cáo → thảo luận → chọn/biên tập đề xuất → kiểm tra câu chữ trên bản hiện hành → người dùng xác nhận → tạo bản ứng viên và vector → đồ thị phân tích toàn hợp đồng → transaction CAS công bố bản hợp đồng + báo cáo mới → tiếp tục cùng chat**. Kiểm tra câu chữ dùng thread tạm riêng; không đưa kết luận kiểm tra vào memory của cuộc tranh luận. Thiếu nguồn/dữ kiện thì chưa mở bước áp dụng. Lỗi hoặc xung đột giữ nguyên bản hiện hành.

Graph căn cứ UI tái dùng `ProvisionGraph` với path đã xác minh trong từng câu trả lời; nguồn mở rộng trong đồ thị là ngữ cảnh tra cứu, không được gắn nhãn là nguồn đã trích.

Kiểm tra đầu ra tranh luận dùng lại cạnh retry `generate`: field kỹ thuật bị in trong `answer` hoặc yêu cầu soạn toàn văn không trả `proposals` sẽ bị từ chối trước khi lưu. Bước kiểm tra người dùng biên tập có `review_only`, không tự tạo phương án thay thế. Topic kỷ luật truy hồi thêm Điều 122/129/125 từ repository; nguồn nhóm được chuẩn hóa trước khi xác minh, graph nguồn ghép biểu diễn cấp Điều thay vì chỉ khoản đầu.

Bước `generate` còn kiểm tra diễn đạt nghĩa vụ/thời hạn qua `_answer_calibration_feedback`. Lỗi diễn đạt đã biết → `_parse_ok=false`, trả `_answer_feedback` → cùng cạnh retry `generate`; chỉ bản đạt mới vào history/memory. Không thêm node/cạnh, không tăng retry; hết lượt vẫn `finalize` hiện có. Truy hồi bổ sung căn cứ nghĩa vụ ghi hợp đồng và hai chủ thể chấm dứt khi câu hỏi yêu cầu, không dùng dữ kiện của hợp đồng đang mở để thay thế giả định riêng.

`retrieve` giữ câu hỏi gốc cùng truy vấn viết lại và Điều được nhắc tới khi chọn nguồn. Điều hợp đồng không thay thế ý định câu hỏi; nguồn điều kiện/ngoại lệ hòa giải được ưu tiên trước các nguồn thời hiệu mở rộng.

Các nguồn đã chọn giữ nguyên toàn văn thay vì cắt ở 6.000 ký tự. `generate` chuẩn hóa cú pháp mã nguồn ghép/có khoảng trắng và đối chiếu với cụm Điều gần mã. Mã không khớp phải qua retry hiện có trước khi ghi lịch sử; không tự đổi sang nguồn cùng số Điều vì số đó có thể chỉ là dẫn chiếu trong nguồn thực sự hỗ trợ nhận định. Dẫn chiếu điểm–khoản–Điều chỉ được giữ nguyên mã khi chuỗi tham chiếu khớp chính xác trong chính nguồn đó, rồi vẫn qua checker; nhắc chung một Điều khác không đủ. Trường hợp chưa xác định được phải nêu rõ Điều chứa quy định cùng Điều được dẫn chiếu. Bản soạn lẫn mã nguồn chat, lặp toàn văn trong phần giải thích hoặc liệt kê ngoài yêu cầu chỉ dẫn chiếu cũng dùng cùng retry; các lỗi được gộp để sửa một lần.

Đề xuất giữ trong metadata được đưa vào bản sao history gửi LLM đúng phiên bản; không thêm vào câu trả lời hiển thị. Khi hỏi “bản sửa đó”, truy hồi lấy câu chữ của thẻ đúng Điều, không lấy nhận định cũ làm kết luận. Nhánh soạn chỉ dẫn chiếu dùng prompt ngắn và vẫn đi qua các bộ kiểm tra/retry ở node `generate` hiện có.

Nhánh rà toàn hợp đồng nhận các câu hỏi tổng quát tự nhiên như “hợp đồng của tôi sai cái gì sửa như nào?”. Hệ thống lấy đủ các Điều của phiên bản, thay vì để AI trả lời toàn hợp đồng từ một số chunk gần nghĩa; câu hỏi chỉ rõ Điều hoặc chủ đề riêng vẫn dùng nhánh truy hồi hẹp. Log trích dẫn bị loại có kèm danh sách Điều đã truy hồi và phạm vi, không kèm nội dung hợp đồng.

Hồi quy sau lượt chốt: cùng cạnh retry `generate` kiểm tra kết luận Sai có tự thêm tính loại trừ vào cam kết giai đoạn hay không, hỏi quy tắc tính hạn thay vì hỏi dữ kiện, và khẳng định hạn chót chỉ từ việc nguồn không nhắc ngày nghỉ (cả khi lý do đứng sau kết luận). Không tự đổi nhãn; thiếu căn cứ vẫn nêu giới hạn hoặc kết thúc theo `finalize` hiện có. Không thêm node, cạnh hay lượt retry.


### Đính kèm ảnh và vòng đời giao diện

Ảnh PNG/JPEG → kiểm giới hạn và nội dung → OCR từng ảnh local → tài liệu tham khảo chưa xác minh → prompt đã che PII → luồng QA/kiểm chứng hiện có. Metadata HumanMessage giữ preview/câu hỏi gốc; history trả đủ ảnh của từng câu hỏi. Không thêm node/cạnh đồ thị hoặc đổi retry/checkpointer.

Client lấy giới hạn từ `/chat/image-limits`, khóa gửi đồng bộ và chỉ nhận callback của request còn hiệu lực. Trong lúc phản hồi vẫn có thể soạn/chọn ảnh; không gửi, chuyển hoặc xóa hội thoại đang chạy. Chưa hỗ trợ dừng bản trả lời giữa chừng. Xóa hội thoại đánh dấu `deleted_at` sau kiểm quyền và khóa hàng, không thay đổi các snapshot đã áp dụng.

Checklist suy từ câu hỏi được gửi cả generation và checker để kiểm thiếu ý và hành vi/mục đích; không đổi node/cạnh/schema hoặc dùng nhãn chuẩn. Các nguồn hướng dẫn được truy xuất theo ngày tại legal IO, giữ validator độc lập.
