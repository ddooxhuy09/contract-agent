# Analysis workflow (LangGraph)

Gap-fill trong bước extract dùng effort/budget riêng khi chạy Vilao: `VILAO_EXTRACTION_REASONING_EFFORT=none`, `VILAO_EXTRACTION_MAX_TOKENS=65536`; `provider_default`/`0` bỏ override tương ứng. Nguồn trích xuất, retry và bộ lọc dữ liệu giữ nguyên. Trong lượt semantic review, judge vẫn đọc đủ nguồn và bản nháp nhưng chỉ cần sinh phần thay đổi cùng `verified_draft_fields` thực sự có trong nháp; backend khôi phục kết quả đầy đủ và kiểm lại như cũ. Không đổi node/cạnh hoặc model cấu hình.

Điều khiển trong lúc chạy không thêm node/cạnh hoặc đổi checkpoint review: `AnalysisProcesses` đặt `AnalysisControl` vào ContextVar của lượt `/analyze` (UUID `process_id`), được kế thừa bởi các nhánh. `/analyze/control` kiểm quyền và đúng lượt trước khi đặt `paused`, `running` hoặc `cancelling`. Các cổng trước/sau extract, trước/sau mỗi lần judge (kể cả lỗi) và trước `save_analysis` chặn bước kế tiếp khi pause; continue mở lại cùng lượt, không trích xuất/đánh giá lại phần đã xong. Cancel mở cổng để thoát, không lưu báo cáo. Watcher yêu cầu hủy khi client mất kết nối, tránh lượt pause giữ khóa vô thời hạn. Bước đang chạy hoàn tất trước; trạng thái nằm trong một API process và cần giữ trang mở. Human review `/analyze/resume` vẫn là luồng riêng. Hồi quy: `tests/unit/test_analysis_processes.py`.

Fan-out chạy tối đa bốn nhánh `judge_clause` đồng thời trên mỗi lượt phân tích. Các Điều xếp hàng khi đủ bốn nhánh. `aggregate` chờ kết quả hoặc trạng thái chưa kiểm của mọi Điều rồi mới gom báo cáo.

Trong lượt semantic review, nháp hợp lệ có thể được giữ/sửa/xóa theo `draft_index`; mỗi mã cũ phải được xử lý đúng một lần, mọi finding vẫn qua bộ kiểm như trước. Các tỷ lệ chưa có trong quote được nhắc đối chiếu riêng với nguyên văn. Quote ghép nhiều điểm chỉ được tách thành citation riêng nếu khớp chính xác toàn bộ chữ với các điểm cùng khoản đã cung cấp; không suy đoán path mới hoặc cắt nguồn. Guard phân biệt caveat chưa kết luận với cáo buộc thiếu nội dung hợp đồng; không bỏ kiểm chứng nhận xét thiếu.

Trong `judge_clause`, cả lượt đánh giá và lượt rà/sửa gọi cùng model cấu hình. Riêng Vilao dùng `VILAO_JUDGE_REASONING_EFFORT` (mặc định `none`) và `VILAO_JUDGE_MAX_TOKENS` (mặc định `65536`); `provider_default`/`0` bỏ override tương ứng để phù hợp model do người dùng chọn. QA và adapter khác không nhận hai override này. Nhánh repair giữ đủ các trường nháp, gồm câu sửa/khuyến nghị, làm dữ liệu chưa xác minh cho LLM rà lại; backend chỉ nhận kết quả đã qua validator. Mỗi lượt vẫn nhận đủ nguồn; số lượt, retry, checkpointer và cạnh đồ thị giữ nguyên. `_retrieve_legal_raw` chỉ lấy nguồn; `_retrieve_legal` bổ sung, lọc ngày rồi định dạng một lần.

Trước khi định dạng, các đoạn có cùng metadata nguồn dùng chung header, kèm mọi path và nguyên văn đầy đủ (`max_chars=None`). Sau khi từng finding đã qua kiểm chứng, semantic draft chỉ lược các trường summary cấp ngoài do backend vừa dựng; mọi finding, câu trích, căn cứ, tác động và bản sửa vẫn được gửi rà. Backend tiếp tục dựng đủ summary cho kết quả cuối; nguồn gốc và validator không đổi. Hồi quy: `test_judge_prompt_compaction.py`.

Lần rà thứ hai có thể trả `verified_draft_fields` cho các trường đã rà đầy đủ và giữ nguyên, cùng các trường sửa mới. Chỉ nháp đã qua kiểm lần đầu được tham chiếu; backend khôi phục trường vắng, xóa khóa nội bộ, rồi chạy lại mọi validator. Giá trị đã trả đầy đủ được ưu tiên kiểm trực tiếp, không bị tham chiếu ghi đè; mã sai/lặp bị bác. Nhánh sửa nháp bị bác dùng chung hướng dẫn không chép summary lặp và không được tham chiếu nháp lỗi. Không thêm lượt gọi, node hoặc cạnh đồ thị.


Trong `judge_clause`, `topic_articles` và các nhánh truy hồi chuyên biệt dùng `retrieval_matches` để chọn nguồn dù OCR sai dấu tiếng Việt hoặc nhầm `d/đ`. Chỉ so khớp từ khóa trên bản bỏ dấu; toàn văn Điều, query, prompt, con số và câu trích giữ nguyên. Ví dụ “đơn phương chấm đứt” vẫn bổ sung Điều 35/36 để judge đọc và đối chiếu. Bộ kiểm quote/path/hiệu lực vẫn so nguồn gốc, đồ thị và retry không đổi.

Chẩn đoán giữ nguyên đồ thị: `analysis.request` (hoặc request.review/request.resume) nối `analysis.extract`, `analysis.supervisor`, `analysis.deterministic`, `analysis.judge` theo từng `clause_number` và `analysis.aggregate` bằng cùng `trace_id`. `analysis_extract_failed`, `analysis_judge_failed`, `judge_unparsable` và `analysis_incomplete` tách exception khỏi đầu ra không kiểm chứng được; log số Điều chưa kiểm thay vì nội dung phát hiện. Chi tiết: [QA_DIAGNOSTICS.md](../QA_DIAGNOSTICS.md).

Judge kiểm riêng từng nghĩa vụ, giữ nguyên văn Điều hiện tại và các Điều liên quan để xác minh quote; bối cảnh trích xuất chỉ chọn phạm vi áp dụng. Khung JSON và lượt sửa giữ đầy đủ phát hiện, ngày đối chiếu, con số và dữ kiện gốc. Tóm tắt được dựng từ các phát hiện đã kiểm riêng; nhãn và mức độ của cảnh báo cần xác minh được giữ đúng.

Trích dẫn được căn chỉnh theo câu luật khớp duy nhất trong cùng Điều, cùng văn bản; quote ngắn chỉ hợp lệ nếu trọn đúng khoản/điểm. Nguồn được lọc theo ngày, gồm mốc bãi bỏ toàn bộ từ văn bản kế nhiệm khi cache trạng thái cũ. Không dùng nghĩa vụ nghỉ trái luật làm trần chi phí đào tạo chung. Khuyến nghị tước lương chỉ xử lý tiền lương đã làm; trách nhiệm bồi thường hoặc hoàn trả đào tạo được xét riêng, không giới hạn chung vào nghỉ trái luật.

Bộ kiểm phân biệt thiếu nội dung bắt buộc với lưu ý thiếu bối cảnh hoặc hồ sơ cần xác minh; không suy buổi tối thành ban đêm hay thời điểm huy động thành số giờ vô hạn. Bản sửa phải giữ đủ quyền lợi theo nguồn, ngoại lệ báo trước, trả giấy tờ ngay và nghĩa vụ đào tạo hợp pháp. Chỉ giữ bản sửa cuối sau loại góp ý info khi đoạn được góp ý không đổi nguyên văn và mọi bộ kiểm bản sửa vẫn qua; cảnh báo/vi phạm chưa kiểm chứng tiếp tục chặn bản sửa. Bộ kiểm khoản bảo đảm tách các vế nghĩa vụ để câu phủ định dài không bị nhận nhầm, đồng thời vẫn bắt nghĩa vụ đặt cọc ở vế sau.

Vilao với lời gọi chuỗi đồng bộ dùng chỉ dẫn JSON hệ thống để tránh phản chiếu response_format; async và streaming giữ transport cũ. Giữ model, endpoint, PII, API, node và số lượt thử. Hồi quy: test_remaining_review_completion.py, test_contract_semantic_review.py, test_whole_contract_repairs.py, test_risk_flagger.py, test_llm_retry.py và test_qa_groq_payload.py. Bằng chứng từng lượt nằm trong outputs/remaining_completion_20261215/.



Rà soát từng vấn đề: lượt sửa nhận đủ findings/reasons để không làm mất lỗi độc lập; không dùng nháp cũ làm kết luận. Lượt cuối chỉ giữ finding đã kiểm nguyên văn, nguồn và phạm vi, dựng lại kết luận rồi kiểm lại; phần chưa đủ để sửa toàn Điều bị ẩn và ghi giới hạn. Parser judge chỉ nhận một JSON kết luận hoàn chỉnh. Bộ kiểm bản sửa đối chiếu con số bị đổi và quyền lợi cộng thêm theo nguồn. Cảnh báo đào tạo chỉ yêu cầu đối chiếu Điều 62, điều kiện và hồ sơ thực tế; không dùng bồi thường nghỉ trái luật làm trần. Không suy thời điểm yêu cầu bất kỳ thành số lượng vô hạn. Không đổi API/node/retry. Test tại test_judge_json_parsing.py, test_contract_semantic_review.py, test_risk_flagger.py và test_labor_red_flags.py.



Mỗi vấn đề từ judge giữ reason/câu hợp đồng/nguồn riêng qua `_findings_feedback` → `RiskFinding`; ghép với cờ quy tắc không làm mất các vấn đề khác. Lượt semantic review kiểm cả nhận định, hành động và toàn văn sửa theo đủ các khoản có liên quan, không để lỗi chỉ xuất hiện trong đề xuất. Checklist tách hiện diện khỏi hợp pháp và dữ kiện cần xác minh. Truy hồi lịch sử giữ cùng ngày từ tìm văn bản đến lấy toàn Điều. Không thêm node/cạnh hoặc lượt gọi.

Trong node judge, hai lượt gọi được dùng cho đánh giá rồi sửa lỗi hoặc rà soát ngữ nghĩa. Bản nháp có quote/path đúng vẫn phải kiểm nội dung nhận định, phạm vi, khuyến nghị và bản sửa; không dùng lại bản nháp nếu lượt hai lỗi. Đây là xử lý trong node hiện có, không thêm cạnh/checkpoint hoặc tăng số lần gọi tối đa. Nguồn phụ lục được cấp cả khi đánh giá Điều chính có đọc phụ lục, và nguồn chủ đề lịch sử tách khỏi số Điều dẫn trực tiếp.

Judge có thể chọn mã dòng câu trích để backend lấy nguyên văn, giảm lỗi tự sửa dấu OCR; các kiểm chứng nhận định và nguồn luật vẫn chạy. Quy tắc giữ bản chính, OT không trả tiền và thanh toán khi bàn giao bổ sung bằng chứng cho đánh giá sâu; không đổi node/cạnh hoặc tăng số lần gọi sửa. Lượt R13 khóa bản sao app/tests và lưu trace quan sát từng judge để kiểm cả kết quả được nhận lẫn đầu ra bị bác.

Mọi Điều đều đi qua `judge_clause`, kể cả đã có cờ quy tắc. Cờ chỉ bổ sung bằng chứng, không giới hạn danh sách vấn đề cần đọc; nguồn luật lấy tất cả chủ đề trong toàn Điều, không phụ thuộc xuống dòng. Kết quả sâu và cờ được ghép để giữ vấn đề mới. Khi judge lỗi, Điều vẫn được ghi chưa kiểm và cờ gốc vẫn còn. `RED_FLAG_LLM_VERIFY` chỉ cho phép kiểm chứng/bác bỏ cờ, không quyết định có đánh giá sâu hay không. Node/cạnh và ngân sách retry giữ nguyên.

Trong `evaluate_clause`, Điều có mức lương được tìm thêm nguồn lương tối thiểu theo cùng ngày ký; mức và căn cứ đều đến từ corpus. Lượt judge sửa vẫn trong hai lần thử hiện có, trả một JSON duy nhất chứa so sánh và nhãn. Không coi lời dẫn chiếu thực hiện theo pháp luật là tự từ bỏ quyền chỉ vì không chép lại thủ tục.

Sau R10, `judge_clause` đọc thêm Điều hồ sơ khi kiểm văn bằng và phụ lục liên quan khi kiểm lương hợp đồng chính. Hai lượt judge cùng giữ hướng dẫn đọc chéo, phân biệt mơ hồ với thỏa thuận trái luật, không tự sửa chữ OCR trong quote. Bước kiểm path chuẩn hóa nhãn nguồn có một path đã biết rồi kiểm nguyên văn/khoản như cũ; lỗi vẫn chưa sửa sau hai lượt tiếp tục được đánh dấu chưa kiểm. Không thêm node/cạnh hoặc thay retry.

Vòng v8 giữ nguyên đồ thị và ngân sách retry. Bổ sung nguồn giải thích hợp đồng Điều 404; với câu BHXH khẳng định đơn thuần đã kiểm nguyên văn và nguồn, nhận xét suy diễn loại trừ thời gian được giữ thành góp ý `info/gop_y`, không đổi thành xác nhận sạch. Điều khoản có miễn/ngừng đóng, mức đóng hoặc nhiều nghĩa vụ không đi qua quy tắc này. Nhận xét bị bác về nội dung dùng lời nhắc sửa suy luận riêng. Raw model và kết quả bộ kiểm lưu tách; C028 ổn định 3/3 theo rubric chỉ xét Điều 2, không xác nhận cả báo cáo hợp đồng.

Vòng hồi quy v7 bổ sung kiểm nhận xét loại trừ theo giai đoạn: một cam kết trong thời gian đầu không tự mang nghĩa ngoài thời gian đó ngừng thực hiện. Nhận xét vi phạm dựa trên suy diễn này phải sửa trong hai lần thử hiện có; hết lượt vẫn sai thì chưa kiểm. Câu ngừng/không thực hiện thật và các hành vi khác không bị tự động bỏ. C028 hiện còn chưa kết luận, không được tính là đã sửa hoàn toàn. Không đổi node/cạnh hoặc schema API.

Vòng v6 bổ sung kiểm chứng nhận xét giữ giấy tờ với điều kiện trả ngay sau đối chiếu; vi phạm khác và trường hợp giữ kéo dài vẫn được kiểm. Nhận xét mâu thuẫn nguyên văn phải sửa trong hai lần thử hiện có; hết lượt vẫn sai thì chưa kiểm, không coi sạch tự động. Không đổi schema API, node/cạnh hoặc retry budget.

Sửa 07/12/2026 trong bước hiện có: kiểm phủ định cho dấu hiệu chấm dứt vì thai sản và đặt cọc bảo đảm HĐLĐ; prompt yêu cầu phân biệt xuất trình/đối chiếu với giữ giấy tờ, không tự thêm ý “chỉ/duy nhất” cho thỏa thuận theo giai đoạn. Kết quả đo lưu cả lỗi còn lại; C026 chưa được xử lý đúng ở lượt đầu. Không đổi node/cạnh hay ngân sách retry.

Đồ thị supervisor trong `app/agents/workflow.py`. Giải thích: [`../ARCHITECTURE.md`](../ARCHITECTURE.md).

Sau khi có kết quả từng Điều, `_finalize` rà lại mọi `legal_citations` ở risk/finding và căn cứ, không chỉ các văn bản ở pre-pass. Snapshot ghi nguồn chưa xác minh và các điều khoản chịu ảnh hưởng; hết hiệu lực từng phần tra ngày ở tổ tiên của evidence path. Giao diện chỉ hiển thị một dòng nguồn luật sắp thay đổi và ngày tương ứng; không có tác vụ nền hay hộp thông báo.

Trước đồ thị, upload ảnh chạy `document/parser.py`: xử lý EXIF/nền trắng → OCR xám → thử thu ngang nếu scan ngang đọc kém → thử nhị phân nếu độ tin cậy thấp → chọn toàn bộ lượt đọc có điểm tốt hơn và giữ độ phủ. Chunk/extract nhận cả ĐIÊU do OCR và giữ các mục phụ lục thành đơn vị riêng; giấy bằng cấp đính kèm không tự trở thành Điều. Judge phụ lục đọc thêm Điều chính cùng chủ đề, trích dẫn phải có quote thuộc đúng khoản/path. Checklist chọn Điều 23 BLLĐ 2012 hoặc Điều 21 BLLĐ 2019 theo ngày ký, nguồn lịch sử được lấy theo cửa sổ hiệu lực. Node `extract` không chấp nhận năm bị cắt còn 3 chữ số; ngày LLM bổ sung phải có trong nguồn, tránh chọn hiệu lực luật theo ngày OCR sai. Các bước này không thêm node, retry hay checkpoint vào đồ thị; giới hạn tải file mặc định 20 MB vẫn được kiểm trước upload.

`judge_clause` gửi thêm bối cảnh công việc dưới thẻ dữ liệu hợp đồng. Với căn cứ được ghép toàn Điều, ngữ cảnh liệt kê path từng khoản và bước ground dùng chunk nguồn thật tương ứng, thay vì luôn trỏ khoản đầu tiên.

Trong cùng node, `evaluate_clause` ưu tiên Điều BLLĐ được dẫn rõ, giữ nguồn của các văn bản khác khi bổ sung topic anchor và tìm riêng văn bản bảo vệ dữ liệu cá nhân. Không cắt giữa toàn văn Điều hợp đồng hoặc nguồn luật đã chọn. `_judgement_feedback` yêu cầu `contract_quote` có trong dữ liệu gốc và đối chiếu `missing_content` với điều khoản/điều dẫn chiếu/bối cảnh; nhận xét sai phải sửa trong số lượt thử sẵn có, vẫn sai thì đi nhánh chưa kiểm hiện có. Grounding strict chỉ nhận nguồn có vị trí và trích đoạn nhất quán, đúng ngày đối chiếu; không có nguồn xác minh thì trả giới hạn kiểm chứng thay kết luận, hành động hoặc bản sửa chưa có căn cứ. Không đổi node/cạnh, API hoặc ngân sách retry.

Điều khoản sở hữu trí tuệ tìm riêng luật gốc và các luật sửa đổi bằng tên đầy đủ; nguồn ghép Điều từ truy hồi thông thường cũng giữ path từng khoản. Với quyền đơn phương chấm dứt, bổ sung nguồn Điều 35/36 và chặn nhận xét buộc liệt kê lại luật khi đã giới hạn trường hợp/trình tự theo pháp luật. Pre-pass chỉ đề xuất văn bản thay thế khớp tên văn bản chính; nếu quan hệ corpus trỏ sang luật khác đối tượng, giữ trạng thái cần xác minh thay vì khẳng định hết hiệu lực hoặc tự thay căn cứ.

Chốt kiểm tra cũng bác nhận xét chỉ yêu cầu chép lại thời hạn/thủ tục/mức luật (ví dụ Điều 29 về tạm chuyển công việc). Nhận xét thiếu nội dung phải có `contract_requirement_quote` trích nguyên văn nguồn yêu cầu ghi nội dung trong hợp đồng, được so lại với nguồn đã truy hồi. Thiếu nội dung bắt buộc thật vẫn giữ phân loại `thieu_noi_dung`; không đổi nhãn để tránh kiểm tra. Nguồn quyền tác giả lấy trực tiếp Điều 19/20/39 của Luật SHTT 50/2005/QH11 cùng nguồn sửa đổi; không áp số Điều này cho văn bản kế nhiệm.

Completeness đối chiếu giá trị định danh trên toàn văn gốc trước khi che PII, có trạng thái `can_xac_minh` nếu đầu vào chỉ còn token. Checklist ghi nguồn kiểm tra/tên trường được che, không sao chép thêm PII. `PiiVault` giữ token có sẵn tách khỏi token thực sự tạo từ giá trị gốc; các lời gọi LLM nhận manifest token đã tạo để phân biệt dữ liệu che với nội dung không có. Không đổi node/cạnh hoặc retry/checkpointer.

```mermaid
flowchart TD
    S([START]) --> SUP{"supervisor"}
    SUP -->|"plan extract"| EX["extract: parse_contract"]
    EX --> SUP
    SUP -->|"plan evaluate"| EV
    subgraph EV["evaluate subgraph"]
        DET["deterministic: red-flags, completeness, preamble"]
        DET -->|"Send every clause, including rule hits"| J["judge_clause: full evaluate_clause, parallel"]
        DET -->|"nothing to judge"| AGG["aggregate"]
        J --> AGG
    end
    EV --> SUP
    SUP -->|"plan review"| RV["review: human gate"]
    RV --> E([END])
    SUP -->|"plan end"| E
```

Quy tắc của `_supervisor_node` theo thứ tự: chưa extract → `extract`; extract lỗi tạm thời và còn ngân sách retry → `extract` lại; có điều khoản và chưa evaluate → `evaluate`; còn lại, `review_mode` → `review`, ngược lại → `end`.

## Evidence
`app/agents/workflow.py`: `_build_extract_subgraph`, `_build_evaluate_subgraph`, `_build_review_subgraph`, `_supervisor_node`, `_route_by_plan`, `_fan_out`, `_deterministic_node`, `_judge_clause_node`, `_aggregate_node`, `_review_node`; cạnh `add_edge` / `add_conditional_edges` ở dòng 220-308.

## Giả định chưa xác minh
- Nhánh "nothing to judge" của `_fan_out` (`Send("aggregate", state)`, dòng ~250) suy từ một dòng; chưa đọc đầy đủ điều kiện.
- Cơ chế dừng/tiếp tục trong `_review_node` chưa được đọc nên chỉ vẽ là "human gate".

## Đầu vào và đầu ra theo phiên bản

`extract_job_context` giữ cả phần “Bối cảnh”/“Điều kiện áp dụng”, gồm mức lương và điều kiện đối tượng đã nêu. Trong `evaluate_clause`, nguyên văn Điều dẫn truy xuất, bối cảnh chỉ bổ sung phạm vi; không lấy từ khóa của phần bối cảnh thay cho chủ đề Điều đang kiểm. Làm thêm khi mang thai ưu tiên nguồn bảo vệ đặc biệt trước nguồn làm thêm chung.

Khi có yêu cầu phân loại phát hiện (cấu hình, topic anchor hoặc rule hint), `_judge` kiểm tra cả nhãn `loai`, không chỉ `severity`. Thiếu/không nhất quán nhãn dùng lại đúng số lần thử sẵn có; vẫn lỗi thì `JudgeUnparsable` đi vào cơ chế chưa kiểm hiện có. Nhãn thiếu nội dung/góp ý có thể dùng `info`; không được giấu `vi_pham` dưới mức này. Đồ thị và giới hạn retry không đổi.

Luồng node/cạnh không đổi. Phân tích từ một đề xuất đã duyệt chạy trên văn bản và chunk/vector của bản ứng viên, không đọc nhầm bản hiện hành qua repository. Sau graph, use case mới công bố snapshot và chuyển con trỏ hiện hành bằng CAS. Phân tích lại cùng văn bản tạo report snapshot mới; checkpoint review giữ version ID từ lúc tạo draft và từ chối lưu nếu bản hợp đồng đã thay đổi. Bản gốc và báo cáo cũ không bị ghi đè.
