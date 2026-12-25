# ContractLens — AI rà soát hợp đồng lao động tiếng Việt

[Kết quả QA đủ 200 câu](outputs/qa200_final/README.md): **180/200 (90%)**, ALQAC **84/100**, lao động **96/100**. Cả 8 precision nguồn đều trên 80%, thấp nhất **83,33%**; BERTScore F1 còn **69,81% / 73,10%**. Tổng **3.950,58đ / 5.000đ**, gồm mọi request và gián đoạn công cụ. Giữ nguyên gold/model/tiêu chí. Mốc code được đo **09:21 ngày 24/12/2026 (giờ Việt Nam)**; 4 chỉnh sửa hiệu năng/log phát sinh sau đó được ghi riêng, không coi là đã đo lại. [Dataset, đầu ra 100 câu lao động và metrics trên HF](https://huggingface.co/datasets/jamus0702/contractlens-vietnamese-labor-qa).

Bản sửa QA đã nạp Docker: bộ 10 câu trên đúng PDF đạt **10/10 qua đủ hai checker và nguồn**, không cần lượt sửa; trung bình **23,775s**, p95/chậm nhất **45,068s**, 9/10 dưới30s. Đã ưu tiên chất lượng theo yêu cầu mới, không tuyên bố p95 dưới30s; model vẫn theo cấu hình. Sửa mất feedback giữa hai checker, phản hồi đủ mọi phần nguồn còn thiếu và bỏ coverage nén dễ bỏ mã. [Kết quả, kiểm thử và giới hạn](outputs/qa-quality-root-fix-20261222/REPORT.md).

Ca kỳ trả lương ở đợt đo trước đạt **10/10 lượt HTTP/SSE có kiểm chứng dưới 30s**, trung bình **15,113s**, p95 **20,695s**. Planner/sinh nháp dùng effort riêng theo cấu hình, model vẫn do người dùng chọn; checker phân biệt đề xuất câu chữ chưa áp dụng với hướng dẫn thực hiện thủ tục. Xem [báo cáo và giới hạn](outputs/qa-flow-fix-20261221/REPORT.md), [cấu hình QA](docs/QA_DIAGNOSTICS.md).

Đối chứng trước tối ưu planner/sinh nháp, 10 HTTP/SSE đúng câu hỏi kỳ trả lương: trung bình **25,99 giây**, p95 nearest rank **51,27 giây**, 9/10 lượt có đáp án qua kiểm chứng và 7/10 lượt vừa thành công vừa dưới 30 giây. Đợt đối chứng này chưa ổn định dưới 30 giây: có một lượt bị checker chặn và hai lượt chậm ở planner/generation. [Báo cáo 10 lượt và audit cleanup](outputs/qa-stability-10-20261221/REPORT.md).

QA `retrieve` chạy độc lập hai việc: lấy nguồn (hợp đồng → planner → luật → augmentation) và đọc memory, rồi đợi đủ trước `generate`. DB/embedding đồng bộ được chuyển sang worker bằng `asyncio.to_thread`, giữ ContextVar phiên bản/trace; lỗi hoặc hủy request hủy và đợi đóng các task còn lại. Các node/cạnh LangGraph không đổi. Thảo luận sửa hợp đồng kiểm thêm bảng từng khoản/điểm của nguồn đã viện dẫn cùng `proposal_claims`; không chấp nhận chỉ nhờ verdict tổng. Checker Vilao stream nội bộ để có timing token đầu nhưng vẫn ghép đủ JSON và kiểm xong trước SSE `done`. Nguồn, model cấu hình, retry, cap và quyền sở hữu được giữ. Audit và số đo HTTP thật: [QA dưới 30 giây](outputs/qa-http-under30-20261221/REPORT.md).

Checker QA Vilao dùng `VILAO_QA_CHECKER_REASONING_EFFORT=none` mặc định để giảm phần suy luận sinh thêm; không bỏ bước kiểm chứng. Có thể chọn `low` hoặc mức provider hỗ trợ; `provider_default` không gửi tham số effort khi model người dùng chọn cần cấu hình riêng. Model vẫn lấy từ cấu hình. Giữ toàn bộ nguồn, bản gốc/bản sửa, schema, coverage, điều kiện/ngoại lệ, cap 32.768 token, timeout và hai lượt sinh/sửa. Phân tích và các provider khác giữ chính sách riêng. Test: `test_qa_checker_options.py`, `test_qa_groq_payload.py`. Phép đo toàn pipeline QA và giới hạn: [báo cáo 21/12](outputs/qa-latency-20261221/REPORT.md).

Nháp thảo luận và checker cùng yêu cầu đọc đủ điều kiện bắt đầu, thời hạn thông báo và nhánh áp dụng của chính thủ tục mà answer đã hướng dẫn. Nháp phải làm việc này ngay lượt đầu để giảm vòng sửa; không thêm thủ tục ngoài phạm vi hoặc buộc chép thủ tục vào hợp đồng. Checker độc lập vẫn chạy với toàn bộ nguồn, không thay bằng tự xác nhận của nháp; output budget generation giữ nguyên.

Hỏi đáp sửa một phần Điều: câu hỏi cụ thể quyết định phạm vi dù có lời mở đầu thảo luận chung hoặc báo cáo đính kèm. Checker đọc đủ bản gốc/bản sửa, kiểm mọi thay đổi thực tế và không coi phần giữ nguyên ngoài phạm vi là đã hợp pháp. Khung verdict được nhắc theo đúng chế độ mỗi lượt; thiếu `contract_facts_supported` là lỗi schema checker, không tự suy thành mô tả hợp đồng sai. Frontend hiển thị thông điệp validation 422, giữ giới hạn đầu vào và không tự cắt trích đoạn. Hồi quy: `test_qa_partial_edit_checker.py`, `apiErrors.test.js`.

Trích xuất gap-fill Vilao dùng `VILAO_EXTRACTION_REASONING_EFFORT=none` và `VILAO_EXTRACTION_MAX_TOKENS=65536` mặc định; `provider_default`/`0` bỏ override tương ứng khi model do người dùng chọn có capability khác. Giữ nguyên prompt/nguyên văn, retry, parser và bộ lọc trường trích xuất. Lượt semantic review của judge chỉ trả các trường cần sửa và `verified_draft_fields` đã rà đầy đủ; danh sách cho phép chỉ gồm trường thực sự có trong nháp. Backend khôi phục kết quả đầy đủ và kiểm lại mọi validator.

Phân tích hợp đồng chạy tối đa bốn Điều cùng lúc trong mỗi lượt. Mỗi Điều tự truy hồi nguồn, đánh giá và sửa hoặc rà ngữ nghĩa theo điều kiện hiện có. Model lấy từ cấu hình.

Judge Vilao lấy effort/budget từ cấu hình cho cả lượt đánh giá và lượt rà/sửa: `VILAO_JUDGE_REASONING_EFFORT=none`, `VILAO_JUDGE_MAX_TOKENS=65536` mặc định. Giữ đủ nguồn, schema và mọi validator; không đổi model, số lượt, retry hoặc checkpointer. `none` tắt thinking sinh thêm, còn hai lượt phân tích/kiểm chứng vẫn chạy. Có thể chọn `low`/`high` khi cần; `provider_default` bỏ tham số effort và budget `0` bỏ giới hạn do ứng dụng gửi, phục vụ model có capability khác. Hai tùy chọn này chỉ áp dụng judge Vilao, không đổi QA/Groq/Gemini. Hồi quy: `test_judge_completion_options.py`, `test_llm_retry.py`, `test_risk_flagger.py`, `test_contract_semantic_review.py`.

Nhánh repair nhận đủ findings, phạm vi, tác động, hành động, câu sửa và khuyến nghị của nháp để rà độc lập theo nguồn. Nháp này chưa được xác minh: backend không tự khôi phục trường từ nó; kết quả LLM trả lại vẫn phải qua mọi validator. Hồi quy: `test_judge_verified_draft.py`.

Prompt judge dùng chung header cho các đoạn có cùng định danh, vai trò, hiệu lực và quan hệ nguồn; giữ mọi path và nguyên văn, không giới hạn độ dài nguồn. Mỗi finding vẫn chứa đủ câu trích và căn cứ riêng. Summary cấp ngoài được backend dựng sau kiểm chứng, nên bản nháp gửi rà không lặp các trường summary đó. Hai lượt và các lớp kiểm chứng vẫn chạy đầy đủ, model theo cấu hình. Hồi quy: `tests/unit/test_judge_prompt_compaction.py`.

Lượt rà ngữ nghĩa có thể xác nhận các trường đã kiểm và giữ nguyên qua `verified_draft_fields` để không chép lại toàn bộ findings/bản sửa. Backend khôi phục nguyên dữ liệu từ nháp đã qua kiểm, dựng đủ summary và chạy lại mọi validator. Không dùng tham chiếu cho nháp bị bác; mã sai, thiếu hoặc lặp tên bị từ chối. Nếu model đã trả giá trị đầy đủ, backend kiểm giá trị đó, không ghi đè bằng tham chiếu. Nhánh sửa sau lỗi cũng nhận hướng dẫn tránh chép lặp summary. Hồi quy: `test_judge_verified_draft.py`, `test_judge_prompt_compaction.py`.

Đo đúng PDF người dùng, lịch sử và giới hạn: [tối ưu dưới một phút](outputs/under-minute-pdf-20261220/REPORT.md). Mốc 85 giây và các lần thử trước được giữ tại [báo cáo 20/12 trước đó](outputs/quote-path-latency-20261220/REPORT.md) và [báo cáo 18/12](outputs/pdf-judge-latency-20261218/SECOND_PASS_REPORT.md); không dùng thời gian của lượt bị bác làm kết quả đạt chất lượng.


Payload checker QA chỉ gửi một lần các đoạn luật khớp nguyên văn duy nhất trong đúng nguồn: mã `text_ref` trỏ tới đoạn được đánh dấu ngay trong toàn văn, giữ đầy đủ ngữ cảnh và khoản/điểm. Phần không ánh xạ chắc chắn vẫn gửi nguyên văn riêng. Model tiếp tục lấy từ cấu hình; schema, kiểm nguồn/độ phủ/ngoại lệ và vòng sửa giữ nguyên. Hồi quy: `tests/unit/test_qa_checker_evidence.py`; cách đọc payload ở [QA_DIAGNOSTICS.md](docs/QA_DIAGNOSTICS.md).

Sinh nháp QA Vilao bind effort generation đã cấu hình riêng cho generation và nhận token nội bộ để đo thời điểm reasoning/JSON đầu tiên. `ainvoke` vẫn ghép đủ JSON và checker kiểm trước đáp án cuối; giữ prompt/nguồn, mặc định planner/analysis/provider khác. Streaming nội bộ không được coi là bảo đảm tăng tốc. Cấu phần checker, giới hạn và lý do chưa bỏ bước ngữ nghĩa: [QA_CHECKER_REVIEW_20261216.md](docs/QA_CHECKER_REVIEW_20261216.md). Phép đo cùng prompt và lượt đúng phiên: `outputs/draft-performance-20261216/`.

Rà toàn hợp đồng lấy chủ đề từ cả tiêu đề và thân từng Điều, để không bỏ căn cứ của nội dung nằm chung một Điều dài. Từng vế kết luận cần nguồn trực tiếp; một nguồn đúng cho vế trước không chứng minh các vế đi kèm. Hồi quy `tests/unit/test_qa_whole_contract.py`; đối chứng nháp/checker đúng phiên tại `outputs/qa-retry-root-cause-20261216/REPORT.md`.

Hiệu năng checker: payload bổ sung chỉ mục dòng–nguồn và nguồn–mã phần để giảm việc tìm mã, giữ nguyên toàn văn và kiểm chứng. Log chỉ thêm số token/kích thước reasoning; không giữ chuỗi suy luận. Đối chứng hai cặp cùng nháp giảm trung bình khoảng 10% nhưng provider biến động lớn, chưa bảo đảm thời gian chờ. Xem `docs/QA_DIAGNOSTICS.md` và `outputs/checker-performance-20261216/REPORT.md`.

[Bộ tự xây trên Hugging Face](https://huggingface.co/datasets/jamus0702/contractlens-vietnamese-labor-qa) gồm 48 câu Đúng/Sai, 43 trắc nghiệm A–D và 9 tự luận theo mốc 15/12/2026. Đề, nhãn, nguồn và rubric tách riêng. AI đã rà nhãn, chưa có chuyên gia duyệt. [Tài liệu khóa đề](evaluation/labor_qa_alqac_20261215/README.md) giữ nguyên trạng thái trước khi chạy.

Ngữ cảnh dùng chung lấy nguyên văn các mục công việc/loại và thời hạn hợp đồng theo tiêu đề ở mọi vị trí, không ưu tiên cố định Điều 1 rồi bỏ Điều sau. Judge không suy vượt trần tuần chỉ từ lịch theo tháng hoặc mặc định tháng có bốn tuần. Đối chứng đổi số/thứ tự Điều, thiếu dữ kiện và lịch tuần rõ được lưu trong snapshot `outputs/whole_contract_eval_20261214_r19/`.

Khung sửa nội bộ của judge dùng `comparison` dạng chuỗi với kết luận ở cấp ngoài cùng; parser vẫn bác kết luận lồng có nhãn mâu thuẫn, không tự chọn object con. Hồi quy và snapshot cuối được lưu riêng tại `outputs/whole_contract_eval_20261214_r18/`; không tái sử dụng ca từ các lượt chẩn đoán dở dang.

Judge kiểm riêng từng nghĩa vụ, giữ nguyên văn Điều hiện tại và các Điều liên quan để xác minh quote; bối cảnh trích xuất chỉ chọn phạm vi áp dụng. Khung JSON và lượt sửa giữ đầy đủ phát hiện, ngày đối chiếu, con số và dữ kiện gốc. Tóm tắt được dựng từ các phát hiện đã kiểm riêng; nhãn và mức độ của cảnh báo cần xác minh được giữ đúng.

Trích dẫn được căn chỉnh theo câu luật khớp duy nhất trong cùng Điều, cùng văn bản; quote ngắn chỉ hợp lệ nếu trọn đúng khoản/điểm. Nguồn được lọc theo ngày, gồm mốc bãi bỏ toàn bộ từ văn bản kế nhiệm khi cache trạng thái cũ. Không dùng nghĩa vụ nghỉ trái luật làm trần chi phí đào tạo chung. Khuyến nghị tước lương chỉ xử lý tiền lương đã làm; trách nhiệm bồi thường hoặc hoàn trả đào tạo được xét riêng, không giới hạn chung vào nghỉ trái luật.

Bộ kiểm phân biệt thiếu nội dung bắt buộc với lưu ý thiếu bối cảnh hoặc hồ sơ cần xác minh; không suy buổi tối thành ban đêm hay thời điểm huy động thành số giờ vô hạn. Bản sửa phải giữ đủ quyền lợi theo nguồn, ngoại lệ báo trước, trả giấy tờ ngay và nghĩa vụ đào tạo hợp pháp. Chỉ giữ bản sửa cuối sau loại góp ý info khi đoạn được góp ý không đổi nguyên văn và mọi bộ kiểm bản sửa vẫn qua; cảnh báo/vi phạm chưa kiểm chứng tiếp tục chặn bản sửa. Bộ kiểm khoản bảo đảm tách các vế nghĩa vụ để câu phủ định dài không bị nhận nhầm, đồng thời vẫn bắt nghĩa vụ đặt cọc ở vế sau.

Vilao dùng chỉ dẫn JSON hệ thống chống phản chiếu cấu hình cho mọi lời gọi JSON, không gửi `response_format`; schema nhiệm vụ do backend gửi trong payload và kiểm lại. Checker QA giữ cap 32.768 token/read timeout 300 giây, effort theo cấu hình và nhận stream nội bộ tới verdict hoàn chỉnh. Giữ model, endpoint, PII, API, node và số lượt thử. Hồi quy: `test_llm_retry.py`, `test_qa_groq_payload.py`, `test_qa_streaming.py`; lịch sử lỗi phản chiếu ở `outputs/qa_empty_answer_20261215/`.



Kiểm nguồn từng finding giữ tiêu đề/phạm vi của đúng Điều chứa khoản, kể cả chunk khoản không lặp tiêu đề; không lấy điều kiện từ Điều khác. Hồi quy tại `test_contract_semantic_review.py`; snapshot kiểm chứng tiếp theo ở `outputs/whole_contract_eval_20261214_r17/`.


Kiểm nguyên văn judge dùng cùng tập câu nguồn hợp đồng đã cung cấp (Điều hiện tại, Điều liên quan và dữ kiện công việc) ở cả tổng thể lẫn từng finding; vẫn bác câu ngoài nguồn. Truy hồi lương tối thiểu bổ sung toàn Điều mức tiền/hiệu lực theo ngày; không suy nhóm quyền lợi đặc thù khi chưa có dữ kiện áp dụng. Audit và snapshot kiểm thử tại `outputs/whole_contract_eval_20261214_r16/`.

Rà soát từng vấn đề: lượt sửa nhận đủ findings/reasons để không làm mất lỗi độc lập; không dùng nháp cũ làm kết luận. Lượt cuối chỉ giữ finding đã kiểm nguyên văn, nguồn và phạm vi, dựng lại kết luận rồi kiểm lại; phần chưa đủ để sửa toàn Điều bị ẩn và ghi giới hạn. Parser judge chỉ nhận một JSON kết luận hoàn chỉnh. Bộ kiểm bản sửa đối chiếu con số bị đổi và quyền lợi cộng thêm theo nguồn. Cảnh báo đào tạo chỉ yêu cầu đối chiếu Điều 62, điều kiện và hồ sơ thực tế; không dùng bồi thường nghỉ trái luật làm trần. Không suy thời điểm yêu cầu bất kỳ thành số lượng vô hạn. Không đổi API/node/retry. Test tại test_judge_json_parsing.py, test_contract_semantic_review.py, test_risk_flagger.py và test_labor_red_flags.py.



Kiểm chứng HĐLĐ dùng tối đa hai lần gọi: lượt thứ hai sửa các lỗi đã phát hiện hoặc rà soát ngữ nghĩa bản nháp đã qua kiểm câu trích, gồm nhận định, hậu quả, khuyến nghị và bản sửa. Lượt kiểm thất bại không quay lại dùng bản nháp chưa kiểm. Điều lương chính có phụ lục được cấp thêm nguồn thứ tự ưu tiên; nguồn chủ đề BLLĐ 2012 được ánh xạ riêng với số Điều dẫn trực tiếp. Hồi quy: `tests/unit/test_contract_semantic_review.py`.

Câu trích hợp đồng có thể được judge chọn bằng mã dòng nội bộ; backend lấy đúng nguyên văn dòng gốc, giữ cả lỗi OCR, rồi vẫn kiểm nguồn luật và nội dung nhận định. Bộ quét nhận cả “bản chính” của giấy tờ/văn bằng và “không thanh toán … giờ làm thêm”, tôn trọng câu phủ định; bổ sung kiểm điều kiện hoãn thanh toán khi chấm dứt đến khi bàn giao, không áp cho chi phí nhà thầu hoặc cam kết vẫn thanh toán đúng hạn. Các quy tắc chỉ bổ sung cho đánh giá sâu toàn Điều.

Kiểm chứng từng Điều giữ nguyên hai lần gọi: đọc chéo hồ sơ/phụ lục liên quan, giữ nguyên chữ OCR trong câu trích và kiểm quote thuộc đúng khoản luật. Nhãn nguồn chép kèm số hiệu chỉ được chuẩn hóa khi chứa đúng một path đã truy hồi; vẫn từ chối quote hoặc tên luật sai. HĐLĐ dùng loại phát hiện thống nhất để phân biệt vi phạm, thiếu nội dung và góp ý làm rõ, kể cả Điều không có topic anchor. Hồi quy: `tests/unit/test_whole_contract_reasoning.py`.

Stack: FastAPI · Postgres/pgvector (ltree) · Vilao (DeepSeek v4.1 Flash) / Groq / Gemini · BAAI/bge-m3 · React (Vite)

Bộ kiểm thử phân tích toàn hợp đồng: [`evaluation/whole_contract_20261214/README.md`](evaluation/whole_contract_20261214/README.md), 12 hợp đồng tổng hợp + 5 bản nguồn đã ẩn danh, 213 Điều/mục có nhãn tham chiếu AI và checklist toàn văn, file đối chứng đọc scan và công cụ chấm. Các lượt inference được lưu riêng trong `outputs/whole_contract_eval_20261214_r*/`; bộ đã dùng sửa lỗi nên là hồi quy, chưa có gold chuyên gia hoặc kiểm định độc lập. Giữ riêng kết quả ALQAC lịch sử.

Câu tiếp dạng “nhưng mà … thì sao?” giữ chủ đề từ chuỗi câu hỏi người dùng gần nhất, không lấy chủ đề từ câu trả lời AI trước đó. Ngữ cảnh này đi cùng lượt tìm nguồn, tạo câu trả lời và kiểm chứng. Câu hỏi làm rõ cũng phải qua checker phạm vi trước khi lưu; câu hỏi độc lập vẫn không kế thừa lịch sử. Hồi quy: `tests/unit/test_qa_leave_followup.py`.

QA chỉ dùng lịch sử/ký ức để giải quyết câu hỏi tiếp nối có tham chiếu rõ; câu hỏi độc lập được tìm luật theo chính nội dung lượt mới. Planner tên luật hiện có được dùng cả khi đang mở hợp đồng, không nhận số Điều do mô hình đoán. Trước khi lưu câu trả lời, một lượt LLM riêng đối chiếu nhận định và đề xuất với nguồn của lượt hiện tại; lỗi kiểm chứng hoặc thiếu căn cứ dùng vòng sửa có giới hạn, không lưu bản nháp chưa xác minh. Bước này tăng số lần gọi LLM và độ trễ; kiểm chứng bằng LLM vẫn có thể sai và không thay thế thẩm định pháp lý.

Mỗi lượt đều tra luật cho nội dung đang hỏi, kể cả câu hỏi chỉ về câu chữ hợp đồng. Báo cáo cũ không được tự đưa vào prompt: planner chỉ cho phép dùng khi câu hỏi thực sự nhắc tới báo cáo/mục thay đổi cần giải thích. Bộ kiểm chứng kiểm cả phạm vi: có căn cứ luật không có nghĩa được mở rộng sang vấn đề khác. Test JSON/SSE đọc lại lịch sử và checkpoint để xác nhận chỉ lưu bản trả lời đã sửa, không lưu bản nháp lạc đề.

Nguồn QA từ mọi đường truy hồi được ghép lại theo Điều thực sự tìm thấy (không đoán số Điều), giữ các đường dẫn khoản/điểm và bỏ phần tràn sang Điều kế tiếp. Cách nói đời thường được planner chuẩn hóa thành thuật ngữ pháp lý; câu hỏi chung trình bày các trường hợp có nguồn thay vì tự chọn một quan hệ/chủ thể. Không tự thêm mục khuyến nghị cho câu chỉ hỏi quy định.

Diễn đạt pháp lý của câu hỏi được dùng nhất quán khi tìm luật, trả lời và kiểm chứng, nhưng không được coi là dữ kiện mới hoặc nguồn luật. Câu hỏi giải thích pháp luật dùng prompt ngắn riêng, kể cả khi truy hồi được Điều hợp đồng liên quan; không tự chuyển sang soạn sửa chỉ vì có ngữ cảnh hợp đồng. Bộ kiểm chứng đọc ngược từng khoản/điểm của nguồn được viện dẫn để phát hiện nhóm quyền bị bỏ sót; nhận định gắn với mã dòng và mã phần nguồn thật, backend lấy nguyên văn từ kho thay vì tin bản luật do mô hình chép lại. Nếu vẫn không xác minh được trong hai lượt, hệ thống tiếp tục báo chưa xử lý được thay vì xuất bản nháp.

Payload thảo luận tách câu yêu cầu khỏi envelope `Trích đoạn đính kèm` do UI tạo; lịch sử hiển thị vẫn lưu nguyên tin gốc. Báo cáo đính kèm không tự thành bản sửa người dùng đã chọn. Kiểm đủ mọi trường hợp của nguồn áp dụng cho câu hỏi luật chung; bản soạn chỉ kiểm các nhận định/câu chữ được yêu cầu, không bắt chép toàn bộ thủ tục. Riêng checker Groq gửi `max_completion_tokens=8192` để dành đủ chỗ cho reasoning và JSON; caller khác giữ mặc định. Test `test_qa_groq_payload.py` kiểm request HTTP qua SDK bằng MockTransport và khóa giả.

Ca thảo luận sửa Điều được nêu rõ dùng prompt riêng, giữ nguyên văn Điều đó dù planner chọn thiếu. Trích dẫn phân biệt số Điều hợp đồng với số Điều luật; mọi proposal phải được kiểm riêng về căn cứ, dữ kiện và điều kiện/ngoại lệ. Checker bản soạn dùng JSON Schema trên Groq để bắt buộc từng P và mã nguồn hợp lệ; backend vẫn đối chiếu phần nguồn thuộc đúng văn bản. Bản thay toàn Điều không được bỏ khoản đánh số không liên quan hoặc tự đặt hòa giải thành điều kiện chung khi nguồn có ngoại lệ. Kiểm chứng Điều 5 bằng mô hình thật và nguồn công khai đã lưu/đọc lại checkpoint Postgres thử riêng, khớp cả answer và proposal; không sửa lịch sử thật.

Planner cũng chọn các Điều hợp đồng trực tiếp quy định vấn đề đang hỏi trước khi tạo câu trả lời; trùng sự kiện hoặc từ khóa không đủ để chọn. Khi planner lỗi, hệ thống vẫn tra luật bằng câu hỏi gốc và không tự dùng mọi Điều ứng viên. Kiểm chứng theo mã dòng của bản nháp; các phần trích dẫn có dấu rút gọn phải xuất hiện đúng thứ tự trong cùng nguồn, tránh bác câu đúng chỉ vì mô hình diễn đạt lại nhận định. Việc chọn nguồn và đánh giá phạm vi vẫn phụ thuộc mô hình.

Chat hiển thị kết luận nổi bật, đề mục, danh sách, trích dẫn hợp đồng và nhấn đậm nội dung quan trọng; hỗ trợ cả câu trả lời cũ và câu trả lời qua SSE. Markdown chỉ hỗ trợ các định dạng này cùng code và liên kết HTTP(S), không render HTML. Prompt phân biệt dẫn chứng hợp đồng, căn cứ pháp luật và khuyến nghị; mã nguồn [L1]… được backend đổi thành link đối chiếu bằng cùng hàm deep link của báo cáo phân tích (kết hợp DOM anchor và text fragment để tô phạm vi trích dẫn trên trình duyệt hỗ trợ). Nguồn thiếu URL không tạo link. Kiểm tra trình bày: `cd frontend` rồi `npm test`.

Kiểm tra bản sửa hiển thị kết luận trước, tách điểm cần chỉnh, dữ kiện cần xác minh và lưu ý thực hiện; mở từng nhận xét để đọc đủ điều kiện và nguồn. Có thể soạn yêu cầu sửa tiếp kèm bản nháp/nhận xét hoặc tự chỉnh, vẫn giữ nhận xét cũ để đối chiếu. Áp dụng là lựa chọn riêng, không tự thực hiện sau kiểm tra. Lượt kiểm tra có sẵn Điều và câu chữ bỏ lời gọi planner dư, giữ truy hồi nguồn, checker và số lượt thử. Thời gian chờ được hiển thị; model/checker vẫn có thể mất hơn một phút.

Audit giao diện 15/12/2026: cải thiện danh sách hợp đồng trên điện thoại, hiện lỗi làm mới cùng dữ liệu cũ, thêm trạng thái trống Lucian và chọn chế độ bằng bàn phím. Xem [phạm vi và kết quả kiểm tra](docs/UI_AUDIT_20261215.md).

Đợt audit báo cáo/chat bổ sung nút sao chép có thông báo lỗi, giữ nháp khi tạo hội thoại đầu tiên, mở nguồn trích dẫn không cần dữ liệu đồ thị và cải thiện bảng soạn sửa/ô nhập trên màn hẹp. Chi tiết cùng giới hạn kiểm thử nằm trong báo cáo audit trên.

Kiểm thử backend thật cho báo cáo, chat JSON/SSE và áp dụng đề xuất: dùng runner `scripts/verify_report_chat_live.py` trên tài khoản/DOCX giả lập riêng. Lượt xác nhận đạt 21/21 kiểm tra live; 182 test hồi quy đạt. Lỗi parser, nhận diện yêu cầu soạn mới, phạm vi chat sau áp dụng và nhãn nguồn Điều hợp đồng, cùng bằng chứng từng lượt, được ghi tại [LIVE_BACKEND_AUDIT_20261215.md](docs/LIVE_BACKEND_AUDIT_20261215.md).

Tối ưu tiếp checker: bind mức suy luận riêng cho lời gọi Vilao, giữ đầy đủ nguồn và điều kiện kiểm chứng. Duyệt câu chữ giảm từ 357 xuống 75 giây trong lượt đo; 322 test hồi quy, 11 ca model thật và 21/21 kiểm tra HTTP/SSE/áp dụng đạt. Số đo, bằng chứng và giới hạn tại [CHECKER_OPTIMIZATION_20261215.md](docs/CHECKER_OPTIMIZATION_20261215.md).

Chat trả lời trực tiếp ở đầu rồi diễn giải bằng các đoạn văn ngắn, chỉ liệt kê khi cần phân biệt trường hợp. `/chat/stream` chỉ phát tiến trình qua `step` trong lúc sinh và kiểm chứng; client chỉ hiện câu trả lời khi nhận `done` với kết quả cuối và trích dẫn. Không phát sự kiện `answer` hoặc hiển thị bản nháp. Hết hai lượt sinh mà chưa đạt kiểm chứng thì chỉ phát `error`, không phát `done` trước lỗi. Bản nháp bị loại không vào lịch sử/bộ nhớ; thông báo thất bại vẫn được giữ trong checkpoint/history theo luồng cũ. Bộ kiểm chứng, node/cạnh, số lượt retry và che/khôi phục PII giữ nguyên. Hồi quy: `tests/unit/test_qa_self_correct.py`.

Với câu hỏi chỉ giải thích, mô hình bỏ `proposals` hoặc trả `null` được chuẩn hóa thành `[]`; không yêu cầu soạn lại chỉ vì thiếu danh sách rỗng. Bản nháp lỗi định dạng đề xuất vẫn được giữ làm ngữ cảnh sửa, cùng các bước kiểm chứng nguồn và giới hạn thử hiện có. Hồi quy: `test_qa_explanation_scope.py`.

Sinh câu trả lời trực tiếp phải phân biệt nguồn có sẵn với nguồn thực sự viện dẫn: `cited_legal_sources` chỉ ghi nguồn dùng trong `answer`; không diễn giải nguồn ngoài phạm vi chỉ vì truy hồi được. Trước khi trả lời, đọc đủ các nhóm quyền, nghĩa vụ, điều kiện và ngoại lệ liên quan; nếu dùng định nghĩa thì giữ đủ tiêu chí và hệ quả. Không suy hành vi bị cấm chỉ vì không được liệt kê trong danh sách quyền. Bộ kiểm tra và hai lượt sinh giữ nguyên; không tự xóa nguồn sau khi sinh để vượt kiểm chứng. Hồi quy: `test_qa_explanation_scope.py`.

Khi `answer` rỗng/chỉ dấu câu, nháp vẫn bị loại trước checker nhưng được giữ nội bộ để lượt sửa nhận đúng JSON đã bị từ chối. Giữ nguyên bộ kiểm chứng, transport Vilao và tối đa hai lượt sinh; nháp lỗi không vào lịch sử/bộ nhớ hay được phát qua SSE. Test: `test_qa_citation_drafting.py`, `test_qa_self_correct.py`. Đối chứng transport chưa tái hiện lỗi; phép thử phục hồi giả lập nháp `answer="..."`, rồi gọi Vilao và checker thật với 4 nguồn/41 phần nguồn đã thành công ở lượt hai, không ghi lịch sử. Bằng chứng: `outputs/qa_empty_answer_20261215/`.

Yêu cầu “tôi muốn sửa ... cụ thể hơn” chưa có câu chữ mới đi vào luồng soạn đề xuất; chỉ kiểm bản sửa khi người dùng cung cấp câu chữ hoặc yêu cầu đánh giá bản mới/bản đã gợi ý. Với yêu cầu soạn chế độ bảo hiểm, nguồn chi tiết về mức đóng và căn cứ lương được bổ sung khi đã tìm thấy nghĩa vụ tham gia bảo hiểm theo Điều 168 Bộ luật Lao động; không tự áp dụng nguồn này cho bảo hiểm thương mại.

“Cụ thể hơn” được giữ như yêu cầu soạn chi tiết thay vì bị ép thành dẫn chiếu chung. Nhãn số Điều do mô hình trả như `Điều 3` được chuẩn hóa về `3`; thẻ đề xuất vẫn phải qua kiểm định toàn văn và đúng số Điều trước khi áp dụng.

Kiểm tra câu chữ bảo hiểm không nhận chữ “ghi” nằm trong “thất nghiệp” là ý định ghi nội dung hợp đồng. Trích dẫn diễn giải không lấy số Điều của nhận định phía sau cùng dòng để xét nguồn ở phía trước; nguồn thực sự không khớp vẫn bị chặn và bộ kiểm chứng nội dung giữ nguyên.

Các cách nói “dùng phép”, “trừ phép”, “sử dụng phép” được nhận diện để bổ sung nguồn nghỉ hằng năm; không chỉ tra thai sản khi câu hỏi có “vợ bầu”. Planner, prompt trả lời và checker giữ riêng giai đoạn mang thai với sinh con. Câu hỏi “có cần/phải” ưu tiên câu trả lời trực tiếp có điều kiện trước phần giải thích, tránh kể các trường hợp không liên quan.

Báo cáo đặt **Nội dung hợp đồng** ngay dưới **Hồ sơ hợp đồng**, có số lượng và số thứ tự cho các nhóm Nghiêm trọng, Cần chú ý, Thông tin đối chiếu và Góp ý. Nhận xét mở sẵn, đóng độc lập; mục **Nội dung bổ sung** tách bắt buộc và góp ý bổ sung không bắt buộc, đặt nội dung cạnh nguồn đối chiếu. Các mục đã có và không áp dụng được trình bày riêng, có nguồn luật theo từng mục; khi mở báo cáo cũ, hệ thống bổ sung nguồn từ corpus theo ngày đối chiếu đã lưu, không chạy lại AI hay ghi đè snapshot. Nhãn nguồn đọc từ điểm → khoản → Điều → số văn bản. Nút trao đổi mở hộp chọn phiên, mặc định tạo phiên mới; câu hỏi mang đúng mục báo cáo và phiên bản đã chọn, đính kèm chỉ gắn với phiên đích.

Phạm vi: hợp đồng lao động. Đây không phải tư vấn pháp lý; xem [`docs/PHAM_VI.md`](docs/PHAM_VI.md).

Bản tích hợp ngày 28/11/2026: xem [ghi chú bàn giao cho team](docs/MAIN_HANDOFF_20261128.md) để biết phần đã đưa vào main, phần WIP giữ local và giới hạn che PII.

## Giới hạn

ContractLens dùng cổng 5173, dành cổng 5174 cho Healthcare. Khi cần truy cập API qua loopback, dùng `docker compose -p contractlens -f docker-compose.yml -f docker-compose.local-access.yml up -d --no-deps api frontend` rồi mở `http://127.0.0.1:5173/`.

Cảnh báo hiệu lực hiển thị một dòng trong báo cáo: tên nguồn luật/Điều trích dẫn, ngày thay đổi hiệu lực, số ngày còn lại và link nguồn nếu có. Kiểm tra khi phân tích, không có chuông, polling hay tác vụ nền. Chỉ hiện khi có thay đổi đã xác minh trong vòng một năm và trong thời hạn hợp đồng. Test SQL phần trích dẫn: `RUN_LEGAL_ALERT_DB_TESTS=1 python -m pytest tests/integration/test_legal_alert_monitor.py -q` (bảng tạm, rollback).

Kiểm tra nội dung bắt buộc chạy trực tiếp trên toàn văn gốc trước khi gửi LLM. Các trường định danh được kiểm tra giá trị, không chỉ nhãn: có giá trị gốc / chỉ còn token che cần xác minh / thực sự không có giá trị. Checklist lưu nguồn kiểm tra và tên trường được che, không lưu thêm giá trị PII. Mỗi lời gọi LLM nhận danh sách token thực sự do vault tạo; token có sẵn không được nhận là bằng chứng có dữ liệu gốc hoặc bị thay nhầm bằng dữ liệu người khác.

Kiểm tra bản sửa ngay trong chat: `Tôi muốn sửa Điều 4 thành: "…nội dung mới…". Có đúng luật không?`. Chat tìm luật theo bản đề xuất, dùng hợp đồng gốc làm bối cảnh, tách đánh giá/trích bản mới/căn cứ và link/gợi ý câu chữ. Có thể hỏi tiếp về bản vừa gửi; bản đề xuất mới thay bản trước. Khi hỏi “bản mới”, “bản đó” hoặc câu chữ vừa gợi ý, chat lấy riêng bản trích trong mục “Gợi ý câu chữ” của lượt trả lời ngay trước để đánh giá lại theo luật truy hồi; không yêu cầu gửi lại. Nội dung mới người dùng cung cấp luôn được ưu tiên; Nếu có nhiều bản gợi ý, chỉ chọn khi có đúng một bản ghi rõ Điều đang hỏi; trường hợp còn mơ hồ hoặc đổi sang Điều khác thì hỏi làm rõ. Chưa có câu chữ thì hỏi làm rõ; thiếu luật thì nêu giới hạn căn cứ. Khi đề xuất giữ nội dung cũ, chat truy hồi thêm căn cứ theo điều khoản gốc đang thay thế; không khuyên giữ nội dung bị cấm chỉ vì bố cục hay “cân bằng hợp đồng”. Câu trả lời tự nó chỉ lưu hội thoại. Muốn sửa hợp đồng, chọn đề xuất, chỉnh câu chữ nếu cần, kiểm tra lại rồi xác nhận tạo phiên bản; không ghi đè bản gốc. Test: `tests/unit/test_qa_revision.py`.

Chat tự highlight tham chiếu Điều/khoản trong nội dung và tách danh sách điều khoản cũ thành từng khối. Nguồn pháp luật dùng chung thẻ `CiteBlock` với phần phân tích, hiển thị số nguồn dạng `[n]` trong câu trả lời, danh sách nguồn riêng cuối bài; bấm tên điều luật mở đúng vị trí, mở “Trích đoạn” để xem nội dung. Nguồn được LLM viện dẫn có thêm trích đoạn từ dữ liệu truy hồi và link đối chiếu đã xác thực; không tự bổ sung nguồn cho lịch sử cũ nếu lịch sử không lưu dẫn chứng.

- WIP local: QA rà toàn hợp đồng gửi đủ các Điều và căn cứ theo chủ đề đã truy xuất, không tự cắt phần cuối theo các ngưỡng 16.000/1.200 ký tự hay 14 Điều luật. Nếu không lấy được toàn bộ các Điều, hệ thống không thay bằng top-k để kết luận. Ngữ cảnh dài vẫn chịu giới hạn của nhà cung cấp LLM và có thể báo không trả lời được; chi phí/độ chính xác sau thay đổi này chưa được đo trên bộ hợp đồng mới. Lượt LLM kiểm chứng bản nháp được khôi phục ngày 08/12/2026 với nguyên tắc không xuất bản khi chưa xác minh; các điểm QA lịch sử không mô tả mã WIP hiện tại.

- Đã chạy full 369 câu QA và 117 hợp đồng (18/11/2026): test QA correctness 76,4%, đúng đủ 68,8%; F1 tại 93 Điều test có nhãn sau toàn workflow là 71,2%, với báo nhầm cao. Xem [báo cáo full và nguyên nhân lỗi](docs/bo_test_hoi_dong/KET_QUA_FULL_QA_WORKFLOW.md). Kết quả tự động trên dữ liệu tổng hợp, không phải xác nhận pháp lý. [Báo cáo v1](docs/bo_test_hoi_dong/KET_QUA_BO_TEST_V1.md) là mốc lịch sử theo cách chấm cũ; F1 0,86 ở đó đo trên Điều đã chỉ sẵn. Chưa có gold đầy đủ mọi rủi ro để công bố F1 toàn hợp đồng.
- Điều khoản mà mô hình không đánh giá được (lỗi, hết quota, JSON hỏng) được báo là "chưa kiểm" trong `analysis.coverage`, không phải "ổn".
- Một nhà cung cấp LLM mỗi lần chạy, chọn bằng `LLM_PROVIDER`: mặc định `vilao` (model `chib/deepseek-v4.1-flash`), tuỳ chọn `groq` (model `openai/gpt-oss-120b`, cấu hình đã dùng để đánh giá) hoặc `gemini`. Vilao gọi `POST https://api.vilao.ai/v1/chat/completions`, lấy key từ `VILAO_API_KEY`; có thể đổi model bằng `VILAO_MODEL`. Tham số `provider` của API giữ nguyên giá trị công khai `standard` và alias cũ. Điểm đánh giá Groq bên dưới không đại diện cho model Vilao mới.
- Không hỗ trợ `.doc` (chuyển sang `.docx`). Giới hạn tải lên mặc định 20 MB (`MAX_UPLOAD_MB`; cấu hình hiện có vẫn được ưu tiên).
- Khi tải mới, mở hợp đồng cần phân tích hoặc phân tích lại, giao diện có **Tạm dừng / Tiếp tục / Hủy phân tích**. Tạm dừng giữ phần đã làm và chặn bước kế tiếp; bước trích xuất/đánh giá Điều đang chạy sẽ hoàn tất trước. Hủy không lưu báo cáo dở dang, giữ tệp tải lên và báo cáo cũ. Giữ trang mở để tiếp tục; đóng/tải lại trang hoặc ngắt kết nối sẽ yêu cầu hủy để tránh lượt tạm dừng bị treo. Trạng thái điều khiển chỉ nằm trong một tiến trình API, không khôi phục sau khởi động lại máy chủ và chưa hỗ trợ nhiều worker.
- API điều khiển: truyền UUID `process_id` tùy chọn khi gọi `POST /api/v1/analyze`; gửi cùng `contract_id`, `process_id` và `action` (`pause`, `continue`, `cancel`) tới `POST /api/v1/analyze/control`. Mọi lệnh kiểm tra JWT/quyền sở hữu. Lượt bị hủy trả HTTP 409 với `code=analysis_cancelled`; lệnh đến sau khi lượt đã kết thúc trả 404. `/analyze` cũ vẫn hoạt động khi không truyền `process_id`.
- Bước duyệt thủ công (`review_mode`, `POST /analyze/resume`) chỉ có ở API, giao diện chưa dùng; tách biệt với tiếp tục một lượt đang tạm dừng. API không nhận ngày hiệu lực (`as_of`); ngày áp dụng luật lấy từ ngày ký trong hợp đồng.
- Hiệu lực luật: văn bản có trạng thái "hết hiệu lực một phần" mặc định bị loại khỏi truy xuất; chỉ Bộ luật Lao động 2019, Nghị định 145/2020 và Luật An toàn vệ sinh lao động 2015 đã được bật lại (xem [`docs/kiem_tra_hieu_luc.md`](docs/kiem_tra_hieu_luc.md)).
- Mật khẩu và cổng mặc định trong `docker-compose.yml` (`contractlens`, 5433/7688/8010) chỉ dành cho môi trường phát triển; không đưa lên production. Giới hạn đăng nhập sai chỉ có tác dụng trong một tiến trình.

## Chạy bằng Docker

Nếu upload báo `uploaded_contracts_user_id_fkey` sau khi reset/đổi database, hãy đăng xuất rồi đăng nhập lại (đăng ký lại nếu tài khoản chưa có trong database mới). JWT cũ có thể còn hạn nhưng trỏ tới tài khoản không còn tồn tại. Backend kiểm tra tài khoản ở mỗi request cần xác thực và trả `401` cho trường hợp này; frontend xóa phiên cũ và trở về màn hình đăng nhập.

WIP local có màn hình **Đồ thị pháp luật** sau đăng nhập: tìm văn bản, xem quan hệ và toàn văn; thẻ trích dẫn trong báo cáo mở văn bản tương ứng trên đồ thị. Bốn API chỉ đọc dưới `/api/v1/legal-graph` đi qua `BrowseLegalGraph` và port `LegalGraphRepository`, nối tại `AppContainer`; không đổi schema DB. Xem [luồng API](docs/diagrams/api-request-lifecycle.md).


PDF scan: mỗi trang không có lớp chữ được render ở 300 DPI và OCR; PDF trộn trang chữ/scan giữ nguyên thứ tự. Trang không đọc được sẽ từ chối cả tệp để tránh phân tích thiếu nội dung.

OCR ảnh và PDF scan chạy local bằng Tesseract với bộ tiếng Việt (`vie`), không gửi ảnh tới LLM. Sau khi cập nhật từ bản OCR Gemini, cần rebuild API bằng `docker compose up -d --build --no-deps api` để cài `pytesseract`, `tesseract-ocr` và `tesseract-ocr-vie`. Chạy Python trực tiếp trên máy cần cài Tesseract cùng dữ liệu `vie` và đưa executable vào PATH.

OCR xoay theo EXIF, ghép nền trắng cho ảnh trong suốt và giữ thứ tự dòng. Khi lượt đọc đầu có từ độ tin cậy thấp, hệ thống thử thêm ảnh nhị phân và chỉ chọn nếu điểm OCR cao hơn, số từ và độ dài còn ít nhất 90% lượt đầu; không sửa đoán số tiền, tỷ lệ hay tên bên. Điểm OCR chỉ dùng chọn lượt đọc, không phải tỷ lệ chính xác. Ảnh quá nhỏ vẫn có thể sai chữ/số: nên tải PDF có lớp chữ, DOCX hoặc ảnh rõ hơn. Ngày bị cắt dở không được dùng để chọn hiệu lực luật; ngày do LLM bổ sung phải xuất hiện trong nguồn. Sau khi cập nhật code cần restart API và tải lại ảnh để OCR lại; báo cáo đã lưu không tự thay đổi.

Nhận diện chủ đề để bổ sung nguồn luật dùng chung `retrieval_matches`: bỏ khác biệt dấu tiếng Việt và `d/đ` khi so từ khóa, áp dụng cho mọi nhóm chủ đề của `topic_articles` trong phân tích/chat và các truy hồi chuyên biệt về lương, chấm dứt, ban đêm, dữ liệu cá nhân, sở hữu trí tuệ. Ví dụ OCR đọc “chấm đứt” vẫn kích hoạt nguồn chấm dứt. Văn bản lưu, query truy hồi, dữ kiện, câu trích và bộ kiểm nguồn vẫn dùng nguyên văn; không sửa đoán số, tên, ngày hay kết luận vi phạm theo bản bỏ dấu. Cơ chế này chịu lỗi dấu, không phục hồi chữ bị mất hoặc mọi lỗi OCR. Hồi quy: `test_qa_evidence.py`, `test_risk_flagger.py`, `test_whole_contract_reasoning.py`.

Khi cập nhật `.env` cũ để chuyển sang Vilao: đặt `LLM_PROVIDER=vilao`, điền `VILAO_API_KEY` và tùy chọn `VILAO_MODEL=chib/deepseek-v4.1-flash`, rồi tạo lại container API bằng `docker compose up -d --no-deps --force-recreate api` (chạy Python trực tiếp thì restart tiến trình). Với Groq, dùng `GROQ_API_KEY` (không khai báo đồng thời alias cũ `GROG_KEY`). Bỏ `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`, `NEO4J_BOLT_PORT`, `MAX_CHUNK_SIZE` và `CHUNK_OVERLAP`. Chunking hiện dùng `EMBEDDING_MAX_SEQ_LENGTH`. `DATABASE_URL` cho công cụ chạy trên máy phải khớp `POSTGRES_PORT` và `POSTGRES_*`; trong container API, Compose tự dùng host `postgres` với cổng nội bộ 5432. Giữ `LANGCHAIN_TRACING_V2=false` với hợp đồng thật.

Cần [Docker Desktop](https://www.docker.com/products/docker-desktop/). Không cần cài Python/Node trên máy.

```powershell
# 1) Cấu hình
copy .env.example .env
# Điền VILAO_API_KEY và JWT_SECRET; giữ LLM_PROVIDER=vilao (không để JWT_SECRET mặc định)

# 2) Build & chạy toàn bộ stack
docker compose up --build -d
```

Mở:

| Service  | URL |
|----------|-----|
| Frontend | http://localhost:5173 |
| API      | http://localhost:8010/health |

Lần đầu API sẽ tải model embedding (`BAAI/bge-m3`) — có thể mất vài phút.

### Nạp database từ dump (tuỳ chọn)

Đặt file dump ở root repo rồi chạy script tương ứng.

**Windows (PowerShell):**

```powershell
# Postgres (contractlens_backup.dump)
docker compose up -d postgres
powershell -File scripts\restore_db.ps1

docker compose up -d
```

**macOS / Linux:**

```bash
docker compose up -d postgres
sh scripts/restore_db.sh
docker compose up -d
```

### Lệnh thường dùng

```bash
docker compose up --build -d    # build lại & chạy
docker compose logs -f api      # xem log API
docker compose down             # dừng stack
```

## Yêu cầu và phát triển cục bộ

- Docker Desktop (cách chạy chính, xem trên). Image API dùng Python 3.12, image frontend dùng Node 22; máy dev hiện kiểm thử với Python 3.11.
- Chạy backend ngoài Docker (cần Postgres đang chạy, ví dụ `docker compose up -d postgres`):

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
# Windows: giữ --reload. Không có nó uvicorn dùng ProactorEventLoop và psycopg async (checkpoint LangGraph) báo lỗi, /chat trả 503.
cd frontend && npm install && npm run dev      # lint: npm run lint, build: npm run build
```

### Docker: Vite báo thiếu khóa cấu hình Tailwind

Sau khi đổi `frontend/tailwind.config.js`, nếu Vite báo `fontSize.body does not exist` dù file trong container đã có khóa đó, tiến trình dev có thể vẫn giữ cấu hình cũ. Chạy `docker compose restart frontend` rồi tải lại trang để nạp lại Tailwind/PostCSS. Kiểm tra cả frontend Docker đang chạy ở cổng 5173; build trên máy host thành công chưa chứng minh tiến trình dev trong container đã nhận cấu hình mới.

### Windows: build báo `EPERM ... unlink frontend/dist/...`

Nếu `Get-Acl` cho thấy asset cũ thuộc tài khoản khác (ví dụ `CodexSandboxOffline`) và tài khoản đang build thiếu quyền xóa, đây là lỗi ACL của artifact cục bộ. Chuyển `dist` cũ sang bản lưu tạm rồi tạo lại với quyền Modify kế thừa cho tài khoản hiện tại. Chạy PowerShell từ root repo:

```powershell
$ErrorActionPreference = 'Stop'
$buildOutput = (Resolve-Path -LiteralPath '.\frontend\dist').Path
$buildBackup = Join-Path (Get-Location).Path ('outputs\windows-build-acl-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Path $buildBackup | Out-Null
Move-Item -LiteralPath $buildOutput -Destination (Join-Path $buildBackup 'dist')
New-Item -ItemType Directory -Path $buildOutput | Out-Null
$buildUser = [Security.Principal.WindowsIdentity]::GetCurrent().Name
icacls $buildOutput /grant "${buildUser}:(OI)(CI)M"
if ($LASTEXITCODE -ne 0) { throw 'Khong thiet lap duoc quyen cho dist' }
npm --prefix frontend run build
```

Quyền này chỉ áp dụng cho `frontend/dist`, kể cả artifact được tạo ở các lần build sau. Giữ lệnh build mặc định để Vite dọn asset cũ; không commit bản lưu tạm trong `outputs/`. Nếu Windows báo file đang được sử dụng bởi tiến trình khác, cần đóng tiến trình giữ file trước; cách sửa ACL chỉ xử lý trường hợp thiếu quyền.

### Biến môi trường (chỉ tên; mẫu ở `.env.example`, mặc định ở `app/core/settings.py`)

| Nhóm | Biến |
|---|---|
| Bắt buộc | `VILAO_API_KEY` (hoặc `GROQ_API_KEY` khi `LLM_PROVIDER=groq`, `GEMINI_API_KEY` khi `LLM_PROVIDER=gemini`), `JWT_SECRET` (khác giá trị mặc định, nếu không app không khởi động) |
| Luật đỏ | `RED_FLAG_NEGATION_CHECK` (mặc định `false`; `true` = bước quét bỏ qua câu phủ định, xem `docs/NHAT_KY_THAY_DOI.md`) |
| Judge | `JUDGE_FINDING_TYPES`, `RED_FLAG_LLM_VERIFY` (mặc định `false`; lần lượt bật phân loại cho các hợp đồng khác và cho phép judge bác bỏ cờ quy tắc có kiểm chứng). HĐLĐ luôn được phân loại; mọi Điều đều được đánh giá sâu dù có cờ quy tắc. |
| LLM | `LLM_PROVIDER` (`vilao` mặc định, `groq`, `gemini`), `VILAO_MODEL` (mặc định `chib/deepseek-v4.1-flash`), `GROQ_MODEL` (mặc định `openai/gpt-oss-120b`) |
| LLM dự phòng (Gemini) | `GEMINI_API_KEY_1`, `GEMINI_API_KEY_2`, `GEMINI_API_KEY_3`: key bổ sung. Khi key đang dùng hết quota theo ngày, client chuyển sang key kế tiếp (`app/agents/llm_client.py`). Quota theo phút vẫn chờ rồi thử lại trên cùng key. |
| LLM / embedding | `GEMINI_MODEL`, `EMBEDDING_MODEL`, `EMBEDDING_DIM`, `EMBEDDING_DEVICE`, `EMBEDDING_TRUST_REMOTE_CODE`, `EMBEDDING_NORMALIZE`, `EMBEDDING_MAX_SEQ_LENGTH`, `HF_TOKEN` |
| Database | `DATABASE_URL`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_PORT` |
| Auth / API | `JWT_ALGORITHM`, `JWT_EXPIRE_MINUTES`, `CORS_ORIGINS`, `UPLOAD_DIR`, `MAX_UPLOAD_MB`, `LOGIN_MAX_FAILURES`, `LOGIN_WINDOW_SECONDS`, `API_PORT`, `FRONTEND_PORT`, `VITE_API_BASE_URL` |
| Retrieval | `TOP_K_RETRIEVAL`, `SIMILARITY_THRESHOLD`, `RAG_LABOR_SCOPE` (chunk hợp đồng cắt theo `EMBEDDING_MAX_SEQ_LENGTH`) |
| Tùy chọn | `LANGCHAIN_API_KEY`, `LANGCHAIN_PROJECT`, `COMPOSE_PROJECT_NAME`, `DEV_RELOAD` |

### Test

Judge gọi client với `json_mode=True` (dùng cấu hình JSON có sẵn của provider), kể cả khi sửa câu trả lời hoặc đổi key. Chỉ chuẩn hóa hoa/thường và khoảng trắng của nhãn enum; nhãn lạ vẫn bị loại. Log verdict bị loại ghi nguyên nhân định dạng/nhãn, không thêm nội dung hợp đồng. Test: `tests/unit/test_llm_retry.py`, `tests/unit/test_risk_flagger.py`.

Vilao dùng httpx/LangChain có sẵn và model theo cấu hình. JSON Schema transport của Groq không gửi sang Vilao; bộ kiểm nguồn/điều kiện vẫn ở backend. Chính sách checker hiện tại và test MockTransport được mô tả ở đầu README; không áp dụng cấu hình lịch sử trong báo cáo benchmark cũ vào runtime hiện tại.

Phân tích từng Điều ưu tiên các Điều BLLĐ được dẫn rõ, giữ nguồn truy hồi của các văn bản khác khi bổ sung nguồn theo chủ đề và tra riêng Luật Bảo vệ dữ liệu cá nhân, Luật Sở hữu trí tuệ cùng luật sửa đổi trong corpus bằng tên văn bản đầy đủ. Với điều khoản hỗn hợp, truy vấn sở hữu trí tuệ lấy riêng đoạn thỏa thuận liên quan; nguồn ghép toàn Điều giữ path từng khoản để trích đúng vị trí. Ngữ cảnh giữ toàn văn điều khoản và các nguồn đã chọn, không cắt giữa đoạn luật. Nhận xét phải có câu hợp đồng trích nguyên văn; nội dung bị cho là thiếu được đối chiếu lại với điều khoản, điều dẫn chiếu và bối cảnh đã cung cấp trong số lượt thử hiện có. Không buộc liệt kê lại căn cứ chấm dứt khi điều khoản đã giới hạn theo trường hợp/trình tự pháp luật quy định. Không xác minh được nguồn luật thì chỉ trả giới hạn kiểm chứng, bỏ kết luận/khuyến nghị/bản sửa chưa có căn cứ; không coi thiếu trích dẫn luật là lỗi hợp đồng. Đây là chốt kiểm chứng trích dẫn và câu chữ, không bảo đảm mọi suy luận pháp lý đều đúng. Báo cáo cũ cần phân tích lại để nhận kết quả mới.

Đề xuất thay văn bản ở phần căn cứ phải khớp tên văn bản chính, ngoài điều kiện quan hệ thay thế/ngày hiệu lực. Nếu corpus ghi hết hiệu lực nhưng quan hệ thay thế trỏ sang văn bản khác đối tượng (ví dụ Luật BHXH → Luật Việc làm), báo mâu thuẫn dữ liệu cần xác minh, không tự thay hoặc khẳng định hết hiệu lực toàn bộ. Không sửa trạng thái/quan hệ corpus trong thao tác rà soát hợp đồng.

Nhận xét thiếu nội dung còn phải có `contract_requirement_quote` trích nguyên văn nguồn yêu cầu ghi nội dung trong hợp đồng; backend so lại với luật đã truy hồi, không nhận một nghĩa vụ khi thực hiện làm bằng chứng phải chép vào hợp đồng. Chốt này áp dụng qua các nhãn phân loại. Quyền tác giả bổ sung nguồn trực tiếp Điều 19/20/39 của Luật Sở hữu trí tuệ 50/2005/QH11, cùng nguồn sửa đổi theo ngày đối chiếu; không áp chỉ số Điều này cho luật khác.

Bộ lọc phạm vi còn phân biệt quan hệ viên chức/công chức với HĐLĐ thông thường theo đối tượng và chế độ hợp đồng, không dựa vào số hiệu riêng. Tên cơ quan công lập hoặc từ khóa trong mô tả công việc không tự mở phạm vi này. Nguồn bị loại không được đưa lại qua recovery; đường truy hồi dự phòng và grounding dùng cùng bộ lọc. Mô hình viện dẫn số hiệu ngoài tập nguồn đã đối chiếu sẽ chỉ nhận thông báo chưa đủ căn cứ, không giữ kết luận cụ thể dựa vào nguồn đó. Chủ đề loại/thời hạn HĐLĐ lấy thêm Điều 20 BLLĐ làm căn cứ trực tiếp.

Verdict kiểm chứng quy tắc được kiểm tra tính nhất quán ngay trong vòng đọc kết quả LLM: nếu thiếu/mâu thuẫn nhãn, lần thử thứ hai yêu cầu sửa nhãn và kết luận chung cho nhiều vấn đề. Vẫn tối đa hai lần gọi; nếu cả hai không hợp lệ thì giữ cảnh báo gốc, không tự diễn giải thành bác bỏ. Log `Rule verdict accepted` ghi nhãn và số lần thử, không ghi nội dung hợp đồng.

Khi bật `RED_FLAG_LLM_VERIFY`, verdict thiếu nhãn phân loại hoặc mâu thuẫn không được dùng để bác bỏ cảnh báo quy tắc. Chỉ kết quả `severity=ok` với `loai=khong_co` nhất quán mới bác bỏ; góp ý hoặc thiếu thông tin không tự hạ cảnh báo. Các nhãn ngoài tập phân loại hợp lệ cũng không được chuyển ngầm thành góp ý. Test: `tests/unit/test_rule_llm_verify.py`, `tests/unit/test_risk_flagger.py`.

Phân tích toàn hợp đồng không dùng regex làm điều kiện bỏ qua Điều: LLM đọc mọi quyền/nghĩa vụ và đối chiếu tất cả chủ đề luật trong Điều, không phụ thuộc cách xuống dòng. Cờ quy tắc được ghép cùng kết luận sâu, giữ phát hiện bổ sung và căn cứ riêng. Nếu judge lỗi, Điều vẫn nằm trong danh sách chưa kiểm dù đã có cờ quy tắc; tỷ lệ kiểm không chứng nhận đã phát hiện hết lỗi. `RED_FLAG_LLM_VERIFY` chỉ điều khiển việc bác bỏ cờ, không tắt đánh giá sâu. API Docker mặc định không reload: sau khi đổi code backend, chạy `docker compose -f docker-compose.yml -f docker-compose.local-access.yml restart api`.

Điều ghi mức lương công việc/cơ bản được truy hồi thêm chủ đề mức lương tối thiểu tại ngày đối chiếu, dù không viết chữ “tối thiểu”; mức tiền và văn bản áp dụng vẫn lấy từ corpus, không ghi cứng trong bộ phát hiện. Lượt judge sửa đầu ra phải trả một JSON duy nhất chứa cả phần so sánh và kết luận, giữ nguyên bộ kiểm căn cứ và số lần thử.

Checklist kiểm sự hiện diện riêng với tính hợp pháp: đã ghi kỳ trả lương không có nghĩa kỳ đó đúng luật. Các nhãn ngày sinh/kỳ lương/trang thiết bị được nhận theo cấu trúc thông tin; cách xưng hô hoặc chức danh văn phòng chỉ tạo yêu cầu xác minh giới tính/nhu cầu bảo hộ, không tự kết luận thiếu hoặc không áp dụng. Đánh giá sâu lưu `reasons` và từng `findings` kèm câu hợp đồng/căn cứ riêng; mọi mức và điều kiện cần sửa phải xuất hiện trong nhận định. Bộ kiểm áp dụng cả cho từng phát hiện, không chỉ kết luận chung. Khuyến nghị và toàn văn sửa được rà lại theo đủ các khoản luật liên quan, kể cả khoản cộng thêm khi làm thêm ban đêm. Truy hồi tên luật bỏ phần số hiệu chèn trong tiêu đề, giữ loại văn bản và ngày; bước ghép toàn Điều cũng dùng cùng ngày đối chiếu, không lọc lịch sử bằng trạng thái hôm nay.

Kiểm tra phần căn cứ phân biệt văn bản cùng số hiệu bằng tên, loại và ngày ban hành; trường hợp còn mơ hồ sẽ không tự chọn theo trạng thái hiệu lực. Checklist Điều 21 tách nội dung chưa có khỏi nội dung đã đề cập nhưng loại trừ quyền lợi (cảnh báo tính hợp pháp riêng), kiểm tra từng loại bảo hiểm và nhận diện khoản hỗ trợ cộng vào lương. Test hồi quy: `tests/unit/test_preamble_citations.py`, `tests/unit/test_labor_completeness.py`; test SQL trùng số hiệu: `tests/integration/test_preamble_resolution.py`.

```bash
python -m pytest tests -q --ignore=tests/integration   # unit + fixture QA, không cần dịch vụ ngoài
python -m pytest tests/integration -q                  # cần stack đang chạy
```

Để chạy cả 4 test SQL dẫn chiếu, đặt `RUN_LEGAL_REF_DB_TESTS=1` và `DATABASE_URL` trỏ tới DB test riêng có extension `vector` và `ltree`. Trên Windows, test API nạp `sentence_transformers` ở main thread trước `TestClient` để tránh lỗi native `pyarrow` khi khởi động trong thread. Có thể đặt `USE_TF=0`, `USE_FLAX=0` khi môi trường Python có TensorFlow/Flax nhưng dự án chỉ dùng PyTorch; `HF_HUB_OFFLINE=1` ngăn tải model trong smoke test (không kiểm chứng embedding nếu model chưa có trong cache).

Test unit không cần Postgres/Gemini (hiện 227 passed, 1 skipped khi có thư mục `data/` và `evaluation_results/`; clone mới không có hai thư mục này sẽ fail 17 test đọc dữ liệu, xem `docs/test_baseline.txt`).

## Đánh giá

Vòng v9 ngày 07/12/2026 chỉ chạy DS48 một lần: [nguồn chính thống và đối chiếu](outputs/defense_eval_20261207_v9/REPORT.md). Nhãn máy khớp gold Đúng, nhưng vẫn chưa đủ căn cứ xác nhận quy tắc ngày nghỉ cho hạn thực tế; không coi khớp nhãn là đã thẩm định pháp lý hoàn toàn. Đã kiểm Phụ lục IX Báo cáo 5159/BC-VPCP năm 2023 và các điều liên quan của cơ chế một cửa; không lấy nội dung kiến nghị làm quy định. QA chặn việc hỏi người dùng giải thích luật, vẫn cho phép hỏi dữ kiện hồ sơ/giấy hẹn còn thiếu. Đề/nhãn giữ nguyên.

Vòng chọn lọc v8 ngày 07/12/2026: [C028 và thẩm định DS48](outputs/defense_eval_20261207_v8/index.html). C028 đạt rubric **3/3 lượt cùng phiên bản**, Điều 2 giữ góp ý `info/gop_y` sau kiểm nguyên văn, không chứng nhận toàn hợp đồng. DS48 giữ gold Đúng và cờ mơ hồ về hạn ngày nghỉ; lượt cuối chưa kết luận, không tính đạt. Lưu cả mô hình thô và kết quả sau bộ kiểm, toàn bộ lượt thất bại; chỉ hai ID, không chạy toàn bộ hay sửa đề/nhãn.

Vòng hồi quy chọn lọc v7 ngày 07/12/2026: [đối chiếu 7 ca và giới hạn còn lại](outputs/defense_eval_20261207_v7/index.html). Khôi phục TN10, TN29, C020, VG091, VG101; C028 chặn được suy diễn loại trừ nhưng còn chưa kết luận. DS48 tính được ngày nghỉ cuối kỳ nên khác gold gốc, giữ nguyên nhãn và đánh dấu cần thẩm định. Không chạy toàn bộ, không suy ra điểm toàn tập mới. Mọi lần thử và snapshot được lưu; đề/nhãn giữ nguyên SHA-256.

Vòng sửa tiết kiệm v6 ngày 07/12/2026: [kết quả và nguồn từng ca](outputs/defense_eval_20261207_v6/index.html). C026 và sáu câu luật chung mục tiêu đều đạt. QA chạy một lượt: ALQAC **87/100**, QA hợp đồng **45/48**; tập bổ sung luật chung **22/24**, QA hợp đồng **24/24**. Phân tích sau tiếp tục là **47/48** và **23/24**, **tổng hợp qua nhiều phiên bản**, không phải lượt đầy đủ mới cùng snapshot: giữ ca đã đạt, chỉ sửa ca chưa kiểm và chạy phần còn thiếu để tiết kiệm. Tập bổ sung từ v6 là tập phát triển. Không chấm lại căn cứ hàng loạt; chín câu tự luận giữ bộ chấm ngữ nghĩa cũ. Mọi hồi quy và lỗi chưa đạt được giữ, không đổi gold.

Lượt cải thiện ngày 07/12/2026: [báo cáo đối chứng, ba lượt và kiểm định bổ sung](outputs/defense_eval_20261207_v5/index.html). Lượt đầu trên cùng đề/gold đạt **ALQAC 88/100**, **QA hợp đồng 46/48**, **phân tích 47/48**, so với v4 lần lượt 75/100, 39/48, 44/48. C026 vẫn là lỗi phân tích; mọi hồi quy/lỗi còn lại được giữ trong báo cáo. Ba lượt hợp đồng dùng để đo dao động trên cùng 48 câu, không tính thành 144 mẫu độc lập. Tập mới 24 nhận định luật chung và 24 điều khoản khóa trước sửa, nhãn AI đối chiếu nguồn, chưa có chuyên gia duyệt; báo riêng, không cộng vào ALQAC. Điểm lấy snapshot v4 cộng sửa có kiểm soát, không trộn WIP khác hoặc đổi model.

Lượt sửa hồi quy phân tích ngày 06/12/2026: [so sánh ba lượt và biểu đồ](outputs/defense_eval_20261206_v4/comparison.html). So với v2, ALQAC **74 → 75/100**, QA hợp đồng **37 → 39/48**, phân tích **39 → 44/48**. Cả bốn ca C010, C021, C041, C048 đã đúng lại; một hồi quy mới C026 và mọi lỗi còn lại được giữ công khai. Đề, nhãn, corpus và cách chấm giữ nguyên từ v2; kết quả lấy snapshot kiểm soát bốn tệp, không gồm WIP QA khác.

Lượt cải thiện ALQAC ngày 06/12/2026: [phân tích 54 câu lỗi và so sánh trước–sau](outputs/defense_eval_20261206_v2/comparison.html), giữ nguyên đề/nhãn, có ghi riêng phần sửa trích nhãn và nguồn corpus bổ sung. Theo cùng cách chấm: ALQAC **52 → 74/100**, QA hợp đồng **36 → 37/48**, phân tích **41 → 39/48**; các ca hồi quy được giữ trong báo cáo. Đây là phát triển trên test đã xem, không phải một test giữ kín mới.

Đợt chạy ngày 06/12/2026: **ALQAC 2024 private test 100 câu** và **48 điều khoản hợp đồng lao động Đúng/Sai** (24 cặp, chạy QA và phân tích). [Báo cáo tổng quan](outputs/defense_eval_20261206/index.html) có đầu ra từng câu, CSV, biểu đồ và rà soát hiệu lực riêng tại 15/01/2026. Gold ALQAC giữ nguyên; nhãn hợp đồng và hiệu lực được AI kiểm nguồn, chưa có chuyên gia xác nhận. [Cách chạy và giới hạn](evaluation/contract_binary_48/README.md).

Bộ ứng viên đang chuẩn bị để duyệt trước khi chạy hệ thống: [`54 tình huống / 108 câu`](evaluation/defense_candidate_20261203/PREVIEW.md). Đây là bản nháp cho đánh giá Điều và QA căn cứ, chưa được người duyệt nhãn, chưa đóng băng và chưa đo ContractLens; xem [phạm vi và tiêu chí kiểm định](evaluation/defense_candidate_20261203/README.md).

Kết quả mới nhất: [`CAI_THIEN_V4_KET_QUA.md`](docs/bo_test_hoi_dong/CAI_THIEN_V4_KET_QUA.md). V4 thêm một lượt model kiểm chứng căn cứ, bổ sung bối cảnh hợp đồng và giảm nguồn lệch phạm vi; so với v3 trên 40 ca regression và 16 ca validation chưa dùng sửa v4. Đây là đánh giá QA câu hỏi chỉ rõ Điều, không thay điểm toàn test v1 hoặc workflow phân tích.

Vòng cải tiến có nghiên cứu v3: [`NGHIEN_CUU_V3_KET_QUA.md`](docs/bo_test_hoi_dong/NGHIEN_CUU_V3_KET_QUA.md), phương pháp và nguồn sơ cấp ở [`RESEARCH_NOTES.md`](evaluation/contract_eval_v2/RESEARCH_NOTES.md). QA bổ sung truy xuất Điều luật chính xác theo chủ đề, ghép căn cứ trong đúng Điều và phân biệt nguồn hợp đồng với nguồn luật. So sánh thật với bản v2 trên dev, 32 ca regression từ test v1 và 8 ca giả lập mới đối chiếu nguồn Chính phủ; không sửa nhãn/rubric hoặc coi các nhóm này là benchmark pháp lý độc lập.

Thí nghiệm cải thiện QA sau v1 ở [`evaluation/contract_eval_v2/`](evaluation/contract_eval_v2/README.md): 80 câu dev từ 16 ca gốc, có đổi cách hỏi và số Điều; so sánh tìm luật chỉ từ câu hỏi với tìm luật có nội dung Điều hợp đồng. Đây là phép đo phát triển có đối chứng, không phải test giữ kín mới. Kết quả và giới hạn: [`CAI_THIEN_V2_KET_QUA_VA_BANG_CHUNG.md`](docs/bo_test_hoi_dong/CAI_THIEN_V2_KET_QUA_VA_BANG_CHUNG.md).

Kết quả đánh giá thực nghiệm nằm ở [`docs/CHUONG_DANH_GIA_THUC_NGHIEM.md`](docs/CHUONG_DANH_GIA_THUC_NGHIEM.md) (chương 5), tóm tắt hai bộ test để trình bày ở [`docs/bo_test_hoi_dong/`](docs/bo_test_hoi_dong/), số liệu thô và báo cáo ở [`evaluation_results/`](evaluation_results/). Cấu hình được đánh giá: truy xuất **vector-only**, judge **Groq `openai/gpt-oss-120b`** (nhiệt độ 0), `RED_FLAG_NEGATION_CHECK` **tắt** (mặc định). Riêng kiểm tra phạt tiền/khấu trừ lương nay luôn xét phủ định theo từng câu để không báo ngược câu cấm trong bản sửa; số liệu đánh giá cũ không đại diện chính xác cho thay đổi này. Các bộ ca đã đóng băng (tag `injection-frozen`, `injection-v2-frozen`, `legalqa-split-frozen`) không được sửa. Checklist buổi demo: [`docs/DEMO_CHECKLIST.md`](docs/DEMO_CHECKLIST.md).

## Tài liệu

| Cần gì | Đọc |
|---|---|
| Quy tắc cho coding agent | [`AGENTS.md`](AGENTS.md) |
| Hiểu hệ thống | [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) |
| Tìm nơi cần sửa | [`docs/CODEBASE_MAP.md`](docs/CODEBASE_MAP.md) |
| Quy ước code | [`docs/CODING_STANDARDS.md`](docs/CODING_STANDARDS.md) |
| Nợ kỹ thuật, thay đổi đã làm | [`docs/REFACTOR_PLAN.md`](docs/REFACTOR_PLAN.md) |
| Phạm vi, hiệu lực luật, nhật ký thay đổi | [`docs/PHAM_VI.md`](docs/PHAM_VI.md), [`docs/kiem_tra_hieu_luc.md`](docs/kiem_tra_hieu_luc.md), [`docs/NHAT_KY_THAY_DOI.md`](docs/NHAT_KY_THAY_DOI.md) |
| Gold set và đánh giá | [`evaluation/README.md`](evaluation/README.md), [`evaluation/gold/`](evaluation/gold/) |
| Sơ đồ (Mermaid) | [`docs/diagrams/`](docs/diagrams/) |
| Tài liệu thiết kế khác | [`docs/README.md`](docs/README.md) |

## Pipeline pháp điển (crawl → extract → DB)

Mỗi văn bản là **một folder** (đặt dưới `data/crawl_data/…`, không để rải ở root repo) với:

| File | Bắt buộc | Vai trò |
|------|----------|---------|
| `thuoc_tinh.json` | có | metadata VB |
| `van_ban.md` | có | toàn văn |
| `muc_luc.json` | có | cây Phần→…→Điểm → hierarchy + chunk path |
| `luoc_do.json` | không | quan hệ doc↔doc → `legal_document_relations` |
| `clause_amendments.json` | không | sửa đổi Điều/Khoản/Điểm → `legal_path_relations` |

Hierarchy, embeddings và `legal_path_relations` dùng chung root **`sanitize(doc_id)`** (`96122.P1.C13…`). Các cạnh cũ dùng số hiệu được chuẩn hóa bằng đợt rebuild bên dưới.

### Extract vs ingest (khi nào chạy gì)

**Extract** = parse folder trong RAM (chưa ghi DB). **Ingest** = embed + upsert Postgres. Cả hai chạy khi gọi `ingest_legal_corpus` (trừ `--dry-run` chỉ extract).

```
crawl → folder JSON/MD
         │
         ▼
load_document_folder (EXTRACT)
  muc_luc          → legal_nodes (parts…points paths)
  van_ban          → chunks; tiêu đề "Hiệu lực thi hành" → chunk_type=effectivity
  body citations   → path_relations (dan_chieu, cùng VB)
  luoc_do          → relations doc↔doc
  thuoc_tinh       → metadata + eff_from/eff_to/status_flag
         │
         ▼
IngestLegalDocument.execute (GHI DB) — thứ tự:
  1. legal_documents
  2. hierarchy (legal_parts … legal_points) — inherit HL từ doc nếu thiếu
  3. embed → legal_embeddings (path, chunk_type, is_effective khởi tạo)
  4. legal_document_relations (luoc_do + stub doc nếu thiếu)
  5. legal_path_relations (dẫn chiếu nội bộ vừa extract)

clause_amendments — lệnh riêng: scripts.ingest_clause_amendments
  → cũng ghi legal_path_relations (sửa đổi/bãi bỏ, ref_type khác dan_chieu)
```

| Cờ / lệnh | Việc |
|-----------|------|
| `--dry-run` | Chỉ extract + in số chunk/relations; không DB, không checkpoint |
| ingest thật | Extract rồi ghi DB như trên |
| `ingest_clause_amendments` | Extract `clause_amendments.json` → `legal_path_relations` |

**`chunk_type=effectivity`** chỉ là nhãn nội dung (Điều “Hiệu lực thi hành”). **Còn/hết hiệu lực pháp lý** = `status_flag` / `eff_*` trên hierarchy (+ cache `legal_embeddings.is_effective`), không gắn vì title.

Index (HNSW, GiST ltree, btree status…) nằm trong `schema.sql` — mỗi INSERT/UPDATE tự cập nhật; ingest **không** rebuild index.

### Trigger Postgres (ngầm trong transaction)

Không có worker/cron trong Docker (`pg_cron` cũng không cài). Trigger fire khi INSERT/UPDATE:

| Trigger | Khi | Việc |
|---------|-----|------|
| sync `eff_flag` ↔ `status_flag` | đổi một trong hai | đồng bộ cặp cột; **sau đó** `eff_from`/`eff_to` thắng nhãn crawl |
| dates → status | đổi `eff_from` / `eff_to` | so `CURRENT_DATE` → chưa HL / còn HL / hết HL |
| cascade doc | doc chuyển còn HL | đánh hết HL doc bị thay thế/bãi bỏ (qua quan hệ) |
| cascade hierarchy | node `status_flag=2` | hết HL lan xuống con (Điều→Khoản→Điểm) |
| sync embeddings | đổi status/path hierarchy | cập nhật `legal_embeddings.is_effective` |

**Hạn chế:** ngày trôi qua mà không có UPDATE thì trigger **không chạy** → `status_flag` có thể lệch (vd `eff_to` đã qua vẫn còn `status_flag=1`). Quét lại theo lịch (tay hoặc cron ngoài):

```sql
SELECT * FROM refresh_status_flags();        -- cấp văn bản
SELECT refresh_hierarchy_status_flags();     -- cấp Điều/Khoản/Điểm + is_effective
```

Query-time GraphRAG / citation vẫn so `as_of` với `eff_to` — không tin riêng nhãn “Còn hiệu lực”.

Schema rỗng để dựng DB mới / gửi đối tác: `schemas/empty/` (`contractlens_postgres.sql`).

### 1) Crawl VBPL

```powershell
$env:PYTHONPATH = "D:\contract-agent"   # root repo

python -m scripts.crawl_vbpl.crawl_all
python -m scripts.crawl_vbpl.crawl_all --doc-type "Bộ luật"
python -m scripts.crawl_vbpl.crawl_all --limit 5
```

Output: `data/crawl_data/documents/…`  
(Module lẻ trong `scripts/crawl_vbpl/`: `fetch_list`, `fetch_van_ban`, `fetch_thuoc_tinh`, `fetch_luoc_do`, `convert`.)

Bổ sung `muc_luc.json` (+ `clause_amendments.json` nếu có) vào từng folder trước khi ingest.

### 2) Schema DB

DB mới: apply `schema.sql` (hoặc `schemas/empty/contractlens_postgres.sql`).  
Docker Postgres đã mount `schema.sql` vào init.

### 3) Ingest corpus → Postgres

Extract (assemble) rồi ghi DB như mục **Extract vs ingest** ở trên.

```powershell
$env:PYTHONPATH = "D:\contract-agent"

python -m scripts.ingest_legal_corpus "data\crawl_data\documents" --dry-run --limit 3
python -m scripts.ingest_legal_corpus "data\crawl_data\documents"
python -m scripts.ingest_legal_corpus "data\crawl_data\documents\…\SomeDoc--96122" --force

# Fixture nhỏ không cần dump
python -m scripts.ingest_legal_sample
```

Code: `assemble.py` (extract) → `legal_ingest.py` (ghi DB).

### 4) Ingest clause amendments → `legal_path_relations`

```powershell
python -m scripts.ingest_clause_amendments "data\crawl_data\documents" --dry-run
python -m scripts.ingest_clause_amendments "data\crawl_data\documents"
```

### 4b) Hoàn tất dẫn chiếu và audit trên corpus đã nạp

Không crawl, gọi LLM hoặc embed lại. Chạy sau mỗi batch ingest (và sau `ingest_clause_amendments`) để nối cả văn bản đích được nạp sau nguồn:

```powershell
python -m scripts.rebuild_internal_refs --scope all --dry-run
python -m scripts.rebuild_internal_refs --scope all
python -m scripts.rebuild_internal_refs --scope all --audit-only
# Chạy lại dry-run: citations_added/citations_removed/legacy_edges_repaired phải bằng 0.
python -m scripts.rebuild_internal_refs --scope all --dry-run
```

Mặc định `--scope internal`; `cross` xử lý dẫn chiếu chéo và chuẩn hóa cạnh sửa đổi cũ; `all` xử lý cả hai. `--limit N` giới hạn số root; `--after-root ROOT` tiếp tục theo thứ tự root sau lượt đã hoàn tất. Nếu lượt trước có `failed_roots`, chạy lại từ đầu hoặc từ root trước lỗi đầu tiên; đừng chỉ lấy `last_root` vì sẽ bỏ qua lỗi.

Bộ phân giải chuẩn hóa khoảng trắng quanh số hiệu/dấu gạch Unicode, nhận số hiệu không có từ “số”, và giữ phạm vi của danh sách “Luật … tại:”. Tên luật chỉ được nối khi metadata cho một đích duy nhất (hoặc có năm cụ thể để phân biệt); số hiệu trùng được lọc bằng loại văn bản nêu rõ trong nguồn, không chọn theo số chunk hay bản mới nhất. Cụm chung như “một số điều của” không phải vị trí điều khoản và được lọc khỏi báo cáo thiếu link. Metadata mâu thuẫn với loại văn bản nguồn được báo `document_metadata_mismatch`.

Báo cáo `findings.csv` loại trùng trong từng văn bản; `remaining_documents.csv` tổng hợp theo nguyên nhân và định danh, kèm số lần xuất hiện, số văn bản nguồn và một vị trí mẫu. Đây là danh sách chưa phân giải, không phải khẳng định mọi mục đều thiếu corpus.

Mỗi lượt ghi sao lưu toàn bảng liên kết vào CSV riêng trước khi sửa; giữ nguyên embeddings, quan hệ cấp văn bản và loại sửa đổi/bãi bỏ. Ghi theo transaction từng văn bản; chạy lại không thêm cạnh trùng. `--report-dir` chọn thư mục mới cho `relations_before.csv`, `findings.csv` và `summary.json`; mặc định nằm trong thư mục tạm `contractlens-legal-refs/<UTC timestamp>` (Docker: `/tmp/contractlens-legal-refs/`). Sao chép backup ra máy host trước khi xóa container.

Chỉ nối số hiệu đầy đủ hoặc ID VBPL xác định duy nhất, đúng vị trí Điều/Khoản/Điểm và có chunk đích hoặc chunk con. Thiếu Khoản/Điểm không tự lùi lên cha. Số hiệu trùng, tên luật không đủ định danh và thiếu nội dung được liệt kê trong `findings.csv`, không tự chọn phiên bản mới nhất. Audit kiểm tra đường dẫn truy xuất được, không thay thế duyệt ngữ nghĩa thủ công.

GraphRAG dùng dẫn chiếu một chiều trong/khác văn bản và cạnh `sua_doi`/`bai_bo` hai chiều, một bước; tối đa 6 chunk mỗi nhóm trước giới hạn tổng. Metadata giữ chiều cạnh gốc; không suy ra hiệu lực từ cạnh. Mã `loai_*` chưa rõ nghĩa chỉ được giữ và audit.

### 5) Bộ test hỏi đáp từ `data/dataset.csv`

Sinh fixture QA offline và danh sách văn bản pháp luật chưa có trong local corpus:

```powershell
python -m scripts.build_qa_benchmark
python -m pytest tests/evaluation -q
```

Các file được sinh:

- `tests/fixtures/legal_qa.jsonl`: 3.298 mẫu, giữ `context` làm căn cứ tham chiếu và thêm Điều/số hiệu văn bản.
- `evaluation_results/reports/missing_legal_documents.csv`: văn bản nguồn trong dataset chưa có metadata corpus tương ứng.
- `evaluation_results/reports/qa_coverage.md`: thống kê độ bao phủ và các khoảng trống pháp lý quan trọng cho ContractLens.
- `tests/fixtures/contract_qa_cases.json`: các câu hỏi trọng tâm trên hợp đồng lao động mẫu.

Nhóm test này không gọi Gemini hoặc PostgreSQL. Trạng thái `missing_from_local_corpus` chỉ phản ánh file corpus trong repository; nếu database dùng dump riêng thì cần kiểm tra bổ sung trên database.

### 6) Test unit liên quan

```powershell
python -m pytest tests/unit/test_legal_corpus_parser.py tests/unit/test_clause_amendments.py tests/unit/test_effectivity_internal_refs.py tests/unit/test_legal_ingest_unit.py -q
```

## Cấu trúc thư mục

| Thư mục | Chứa gì |
|---|---|
| `app/` | Backend (FastAPI, agents, retrieval, ingest) |
| `frontend/` | Giao diện React |
| `scripts/` | Crawl, ingest, backfill, restore DB, audit |
| `tests/` | Test tự động (unit, integration, QA fixture, chấm điểm benchmark) |
| `evaluation/` | Code benchmark và **đề bài** (`benchmark/v04/`). Bắt đầu từ `evaluation/README.md` |
| `evaluation_results/` | **Kết quả** benchmark: `reports/` (tổng hợp) và `runs/` (từng lần chạy) |
| `docs/` | Tài liệu thiết kế, slide, prompt. Xem `docs/README.md` |
| `data/` | Dữ liệu cục bộ, không đưa lên git (dataset.csv, corpus mẫu, hợp đồng demo, upload) |
| `schema.sql` | Schema Postgres mà docker-compose và app nạp trực tiếp |
| `schemas/empty/` | Bản sao schema rỗng để bàn giao |

## Thảo luận, sửa hợp đồng và phiên bản

Trong báo cáo, chọn **Thảo luận / sửa mục này** để chuyển đúng mục và phiên bản sang chat. Có thể tiếp tục cuộc trò chuyện hiện tại hoặc tạo mới với góc nhìn trung lập, bảo vệ bên A hoặc bên B. Góc nhìn gắn với cuộc trò chuyện; bộ chọn bên dùng cho cuộc trò chuyện mới. Graph trong câu trả lời chỉ dùng nguồn đã xác minh; nguồn ghép toàn Điều được dựng ở cấp Điều, tối đa 12 nguồn. Các quan hệ mở rộng phục vụ tra cứu, không phải nguồn đã được AI trích.

QA giữ nguyên các nguồn luật đã chọn, gồm điều kiện và ngoại lệ; không cắt giữa Điều để giới hạn ký tự. Mã nguồn ghép/khác cách viết được đối chiếu từng Điều; trích dẫn không khớp phải sửa lại trước khi lưu. Với nguồn ghi rõ sửa đổi/bổ sung toàn Điều, mã nguồn được đối chiếu cả Điều được sửa, giữ liên kết tới văn bản sửa đổi; việc chỉ nhắc tới Điều khác không đủ để xác minh. Câu trả lời rỗng hoặc chỉ dấu câu bị yêu cầu sửa trước khi gọi bộ kiểm chứng. Khi yêu cầu bản soạn chỉ dẫn chiếu luật, câu chữ tránh liệt kê lại thủ tục, không chứa mã nguồn chat và không lặp toàn văn trong phần giải thích. Kiểm tra này dùng lại giới hạn thử hiện có, không bảo đảm mọi nhận định pháp lý đều đúng.

Chẩn đoán QA/phân tích: dòng `DIAG {…}` có `trace_id`, contract/thread/version, `stage`, `parent_stage`, trạng thái, thời gian và mã lỗi. QA tách truy hồi hợp đồng/luật/bổ sung nguồn/memory, planner, sinh nháp, checker, vòng sửa và kết quả JSON/SSE; phân tích tách extract, quy tắc, judge từng Điều và độ phủ. `contract_citations` ghi số nguồn trước/sau xác minh để phân biệt model bỏ khai báo với backend loại nguồn. `checker_rejected` phân biệt JSON/schema, scope, coverage, nguồn và điều kiện bản soạn. HTTP 200 hay `finish_reason=stop` chưa chứng minh bản nháp đạt; xem `draft_rejected`, `request_exhausted` và `response_ready` trong cùng trace.

Câu hỏi chọn Điều cần sửa/ưu tiên sửa (ví dụ “Điều khoản nào cần ưu tiên sửa?”) dùng luồng đọc toàn bộ các Điều của phiên bản đang thảo luận, không để planner chọn rỗng các chunk rồi hỏi gửi lại hợp đồng. Câu nêu rõ số Điều hoặc chủ đề riêng vẫn giữ phạm vi hẹp. QA nêu Điều cụ thể, lý do và hướng xử lý có nguồn; không tự áp dụng bản sửa. Hồi quy: `tests/unit/test_qa_whole_contract.py` (intent, planner rỗng, đủ Điều, JSON/SSE).

Sửa nguyên nhân hai ca QA hết lượt: câu hỏi danh mục không bị nhận thành yêu cầu chép thủ tục; planner nhận câu hỏi gốc, giữ keyword mở rộng riêng cho tìm kiếm. Feedback sửa giữ issue cụ thể của checker. Trả lời liệt kê giữ đúng danh mục được hỏi và kiểm phép đếm; gắn link không tự đổi mã nguồn vì số Điều dẫn chiếu. Mã không khớp phải qua lượt sửa hiện có. Đối chiếu các nháp cũ/mới và giới hạn: [báo cáo root cause](outputs/qa-checker-root-cause-20261215/REPORT.md).

Log model chỉ ghi metadata, không ghi prompt, câu trả lời, body lỗi, tool args, feedback hoặc token. Cách xem log và bảng mã lỗi: [QA_DIAGNOSTICS.md](docs/QA_DIAGNOSTICS.md). Probe nhanh bằng tài khoản/DOCX giả lập mới: `docker exec contractlens-api-1 python -u /app/scripts/diagnose_qa_live.py --run-id <id-moi> --output /tmp/<id-moi>`; không thay thế kiểm thử toàn bộ vòng áp dụng. Hồi quy: `tests/unit/test_qa_diagnostics.py`.

Tra mức đóng bảo hiểm: `qa_evidence.augment_insurance_evidence` bổ sung đúng Điều quy định mức đóng và căn cứ tiền lương từ bản hợp nhất BHXH 19/VBHN-VPQH ngày 12/02/2026 (hoặc Luật 41/2024 đúng thời điểm), Nghị định 188/2025, 374/2025, 58/2020 và phần sửa đổi tại Nghị định 158/2025. Định danh văn bản kiểm bằng số hiệu, loại, tên, ngày ban hành và hiệu lực; tỷ lệ không được ghi cứng vào câu trả lời. Câu nối tiếp dùng chủ đề người dùng gần nhất. Hồi quy: `tests/unit/test_qa_insurance_rates.py`. Corpus local đã bổ sung toàn văn BHXH từ Công báo, nguồn và artifact chuẩn bị tại `outputs/insurance_retrieval_20261208/`; bản hợp nhất chỉ được dùng từ 01/07/2026 khi các sửa đổi trong bản đó đã có hiệu lực.

Khi đã có nguồn thực đóng, câu hỏi mức đóng thông thường không kèm lại Điều chỉ nêu trần BHYT/BHTN; câu hỏi trần/tối đa vẫn giữ chúng. Lượt sửa trích dẫn/kiểm chứng nhận cả bản nháp bị từ chối trong state nội bộ `_rejected_draft`, tách khỏi history/memory và xóa khi bắt đầu câu mới; không tăng số lượt thử. Checker chỉ ghi lỗi cần sửa trong `issues`, không biến lời lưu ý đã đáp ứng hoặc việc không chép nguyên văn danh mục chủ thể thành lỗi.

Chọn các đề xuất, sửa toàn văn Điều nếu cần, bấm **Xem và kiểm tra**, đọc kết quả/rủi ro còn lại rồi **Xác nhận áp dụng và tạo phiên bản**. Hỗ trợ thay một Điều hoặc bổ sung Điều có số chưa dùng sau một Điều xác định. Không tự xóa, đánh lại số hay sửa tham chiếu chéo. Nếu số Điều trùng hoặc vị trí không rõ, thao tác bị từ chối. Kiểm tra pháp lý chưa đủ dữ kiện/căn cứ thì phải thảo luận tiếp.

Mỗi lần áp dụng chạy lại toàn hợp đồng và tạo báo cáo mới. Khi lỗi, bản hiện hành giữ nguyên; bấm thử lại dùng cùng mã thao tác. Hai bản sửa đồng thời được kiểm tra phiên bản khi công bố; không tự ghép thay đổi. Khi tiến trình chết, khóa cuộc trò chuyện/thao tác hết hạn sau 30 phút; mã lần thử ngăn tiến trình cũ công bố hoặc nhả khóa của lần thử mới. Không giữ transaction khi gọi LLM. Bản ứng viên thất bại được giữ nội bộ và không xuất hiện trong danh sách báo cáo.

Bộ chọn **Phiên bản báo cáo** cho xem, so sánh văn bản/rủi ro và mở cuộc thảo luận nguồn. Xem bản cũ không đổi bản hiện hành. Lịch sử chat ghi phiên bản từng câu trả lời và mốc áp dụng. Chat cũ giữ nguyên thread theo `contract_id`; chat mới có thread riêng. Khi đổi phiên bản, prompt và bộ nhớ không coi kết luận bản cũ là dữ kiện bản mới.

Xuất **Hợp đồng đã chốt** (`kind=working`) lấy văn bản của phiên bản đang xem và ghép sẵn gợi ý sửa của AI trong báo cáo, không cần duyệt; không có gợi ý thì giữ nguyên văn bản. **Bản đề xuất chưa duyệt** (`kind=revised`) vẫn giữ chức năng xem thử ghép mọi gợi ý cũ. Cả hai hỗ trợ DOCX/HTML in PDF; bố cục file gốc không được bảo toàn hoàn toàn.

Trong **Xuất tài liệu**, chọn một trong ba loại tài liệu để mở thẳng bản xem trước. Trong khung xem, nút **Xuất tài liệu** gộp các lựa chọn **In / Lưu PDF**, **Word (.docx)** và **Markdown/JSON** (riêng báo cáo). Nội dung lấy theo báo cáo đang chọn.

Schema bổ sung được nạp khi khởi động API từ `schema.sql` (mirror tại `schemas/empty/contractlens_postgres.sql`): `contract_versions`, `contract_reports`, `contract_version_chunks`, `contract_conversations`, `contract_proposals`, `contract_applications` và view `contract_revision_chunks`. Migration chạy lại được; tạo bản đầu từ văn bản/báo cáo đang lưu và giữ checkpoint cũ. Không phục hồi được báo cáo đã bị ghi đè trước nâng cấp. Chạy migration/khởi động thành công trước khi dùng UI mới; không chỉ reload frontend.

Test thêm: `python -m pytest tests/unit/test_contract_collaboration.py -q`; test repository/migration thật: `python -m pytest tests/integration/test_contract_collaboration.py -q` với `DATABASE_URL` đúng DB local và quyền tạo schema tạm. Test integration này tạo schema riêng rồi xóa schema đó, không sửa hợp đồng hiện có.

## API chính

- `POST /api/v1/auth/register` · `auth/login`
- `POST /api/v1/upload` · `analyze` · `analyze/resume`
- `POST /api/v1/chat` · `chat/stream` (SSE) · `chat/{contract_id}/rewind`
- `GET /api/v1/contracts` · `models` · `chat/{contract_id}/history` · `chat/{contract_id}/states`
- `GET /api/v1/contracts/{id}/versions` · `contracts/{id}/reports/{report_id}`
- `GET|POST /api/v1/contracts/{id}/conversations` (POST: `perspective=neutral|party_a|party_b`)
- `POST /api/v1/contracts/{id}/proposals/review` (`conversation_id`, `edits[{proposal_id,revised_text}]`, `provider`)
- `POST /api/v1/contracts/{id}/proposals/apply` (`conversation_id`, `version_id`, `proposal_ids`, `operation_id`, `provider`)

Chat JSON/SSE thêm tùy chọn `conversation_id`, `version_id`, `report_context={report_id,item_id}`. History/states/rewind nhận query `conversation_id`. Đầu ra chat/history bổ sung `legal_sources`, `proposals`, `message_id`, `version_id`, `report_context`; history có `transitions`. Các sự kiện SSE `step`/`done`/`error` và các trường cũ được giữ. Export `/contracts/{id}/report` nhận `report_id` để chọn snapshot; `kind=report|working|revised`. Lỗi phiên bản/đang xử lý trả 409, dữ liệu sửa không hợp lệ trả 400, ID ngoài hợp đồng/người dùng trả 404.
- `GET /api/v1/contracts/{contract_id}/report?format=json|md|docx|html&kind=report|revised`
- `GET /health`

### Hiển thị và xuất báo cáo

Mẫu báo cáo Word/PDF dùng Times New Roman cỡ 13 cho cả nội dung và bảng, giãn dòng 1,3; A4, lề trái 3 cm, phải/trên/dưới 2 cm. Nội dung căn đều hai bên; tiêu đề căn riêng, không dùng gạch đầu dòng hoặc đường kẻ trang trí. Giữ nguyên số hiệu văn bản và dấu gạch có ý nghĩa trong nội dung pháp luật.

Mục lục có liên kết và số trang trong bản xem trước/PDF. `frontend/src/lib/reportPagination.js` chờ font sẵn sàng rồi dàn thành từng trang A4 cố định, đo nội dung, tách đoạn dài và lặp tiêu đề bảng; số trang mục lục lấy từ trang thực tế chứa tiêu đề. Khung xem trước và đường in cũ dùng cùng hàm, chỉ cho in sau khi dàn xong. Hàng bảng lớn hơn một trang được báo lỗi và giữ bản gốc để tải Word, không cắt mất nội dung. Word dùng bookmark và trường `PAGEREF`, yêu cầu cập nhật trường khi mở để xác định số trang theo cách dàn trang của Word. Tóm tắt đếm phát hiện chi tiết theo mức độ và số trích đoạn được lưu; một trích đoạn có thể có nhiều phát hiện, không suy số lỗi độc lập. Nhóm nhận xét cũ chưa có `findings` được nêu riêng; checklist thiếu/chưa đủ/cần xác minh được thống kê riêng, không cộng với phát hiện chi tiết.

Vòng sửa ba ca còn lại lưu tại [`outputs/remaining_regressions_20261207_v2/`](outputs/remaining_regressions_20261207_v2/): lần sửa suy luận yêu cầu đối chiếu câu nghĩa vụ với câu luật trước khi kết luận và đưa schema JSON đầy đủ kiểu danh sách. Giữ nguyên validator, budget retry, đề/gold; không coi điểm chạy chọn lọc là một lượt đầy đủ. DS48 có ghi chú riêng về khác biệt giữa ngày sự kiện 2024 và nguồn quy tắc ban hành năm 2025.

Sửa hồi quy 07/12/2026: bộ trích bối cảnh chỉ lấy tên doanh nghiệp trong phần định danh trước các Điều, tránh mang hành vi ở Điều khác sang điều đang xét. Kiểm tra đầu ra phân biệt hành vi không được pháp luật cho phép với việc hợp đồng thiếu trích dẫn; điểm trong danh sách nội dung bắt buộc được đọc cùng đúng khoản cha. Vòng sửa suy luận tái đọc nguyên văn và nguồn, không tăng số lần thử hoặc sửa nhãn. QA kiểm suy diễn cam kết giai đoạn, câu hỏi yêu cầu người dùng giải thích luật và lập luận hạn chót từ việc nguồn không nhắc ngày nghỉ. Hồ sơ chạy chọn lọc, giữ nguyên đề/gold và mọi lần thử: [`outputs/fix_final_regressions_20261207/`](outputs/fix_final_regressions_20261207/).

App/web và báo cáo dùng ngày `dd/mm/yyyy`; thời điểm có giờ được đổi sang giờ Việt Nam (UTC+7), còn ngày ký/ngày hiệu lực chỉ có ngày thì giữ nguyên ngày. Dữ liệu API/JSON vẫn giữ định dạng ISO để xử lý; liên kết nguồn không đổi.

Bản Word và bản in/PDF dùng loại hợp đồng làm tiêu đề khi có, kèm tên tài liệu; không in mã hợp đồng hoặc thống kê sử dụng AI. Báo cáo đi theo thứ tự: tóm tắt điều hành → toàn bộ kế hoạch xử lý → hồ sơ đối chiếu từng phát hiện → bảng nội dung bắt buộc → danh mục căn cứ → câu chữ đề xuất chưa duyệt → phạm vi và giới hạn. Mã `V01`, `V01.01` nối nhóm điều khoản/phát hiện với nguồn `N01`; danh mục nguồn gom theo văn bản và tình trạng đối chiếu, mỗi nguồn có Điều/khoản/điểm, nơi sử dụng và một liên kết tra cứu. Nguồn chỉ có ở phát hiện vẫn được giữ; nguồn cấp nhóm không tự gán cho phát hiện thiếu căn cứ riêng. Bản sửa chỉ xuất một lần, chia rõ khoản/điểm; bảng lặp tiêu đề khi sang trang. Màn hình kết quả hiển thị bản sửa sạch trước, có nút xem thay đổi khi cần. Tên file tải xuống dùng tên hợp đồng; JSON vẫn có dữ liệu kỹ thuật để đánh giá.

Để xử lý tiếp đúng các văn bản nguồn có dòng chưa phân giải mà giữ nguyên văn bản ngoài danh sách, dùng `--findings-file <findings.csv>` cùng `scripts.rebuild_internal_refs` (hỗ trợ cả `--dry-run` và `--audit-only`). Bộ lọc lấy root từ `source_path`; không nạp văn bản hoặc embed lại.

### Nạp tự động danh sách thiếu nội dung, không dùng LLM

`python -m scripts.fill_missing_legal_content <need_content.csv> --output <thư-mục-riêng>` mặc định chỉ lập kế hoạch từ metadata/DB; không tải mạng, khởi tạo embedder hoặc ghi DB. Script gộp số hiệu trùng hoa/thường, ưu tiên định danh được dẫn nhiều nhất; metadata mơ hồ được giữ lại để rà soát.

```powershell
python -m scripts.fill_missing_legal_content tmp/legal-refs-20261203-v3/need_content.csv --output tmp/fill-content
# Kiểm tra crawler và nội dung trước, không tạo embedding hay ghi DB:
python -m scripts.fill_missing_legal_content tmp/legal-refs-20261203-v3/need_content.csv --output tmp/fill-content --download-only --limit 1
# Nạp văn bản đã xác định chắc; mặc định nghỉ 3 giây giữa các request:
python -m scripts.fill_missing_legal_content tmp/legal-refs-20261203-v3/need_content.csv --output tmp/fill-content --apply --limit 10
```

Chạy lại cùng lệnh để tiếp tục; `--limit` giới hạn số văn bản sẵn sàng được thử trong lượt, gồm cả lượt lỗi. DB là căn cứ bỏ qua văn bản đã có chunk (kể cả khi checkpoint cũ hoặc mất). Cache đã đủ file và đúng ID/số hiệu được tái dùng, không tải lại. Lỗi không chặn các văn bản tiếp theo; `results.json`/`summary.json` ghi trạng thái và loại lỗi, checkpoint được ghi sau commit. Lỗi nguồn/session crawler cần sửa trước khi chạy batch lớn; không tự đoán lại văn bản hoặc dùng LLM làm phương án dự phòng.

`--apply` dùng `HuggingFaceEmbedder` local và `IngestLegalDocument`, transaction từng văn bản; kiểm tra lại DB dưới row lock trước khi embed để tránh ghi đè nội dung vừa được nạp bởi lượt khác. Tạo chunk/mục lục bằng parser hiện có. Không khởi tạo chat model, không gọi API LLM; vẫn tốn CPU/RAM/thời gian tạo embedding. Không tự thay schema hoặc crawl ngoài danh sách. Văn bản đã có nội dung không bị thay thế.

Sau khi hoàn tất batch nạp, chạy `scripts.rebuild_internal_refs --scope all --dry-run`, rồi ghi thật và audit theo hướng dẫn ở trên để nối cả nguồn trước đây chưa phân giải. Không chỉ lọc theo danh sách nội bộ cũ vì một đích mới có thể phục vụ nhiều văn bản khác.

Docker: script/cache mặc định ví dụ `/tmp/fill-missing-content-run` chỉ nằm trong container; dùng `docker cp` sao lưu cache/checkpoint ra host trước khi xóa container. Có thể dùng lại cache bằng cách chép vào container rồi chạy cùng `--output`.

Prerequisite cho lượt tải thật: Python cần có dependency crawler `beautifulsoup4`/`requests` và biến môi trường local `VBPL_COOKIE` chứa phiên vbpl.vn hợp lệ. Crawler hiện có yêu cầu cookie này; script không tự lấy cookie và không ghi giá trị cookie ra báo cáo. Đặt cookie trong môi trường local, không đưa vào chat/commit. Container API hiện có thể thiếu `beautifulsoup4`; ưu tiên Python host đã có môi trường crawler. Nếu thiếu dependency hoặc cookie, báo cáo ghi mã lỗi và đánh dấu các mục tiếp theo `blocked_setup` thay vì thử cả batch. Nếu cookie hết hạn hoặc source action thay đổi, lượt tải báo lỗi để sửa crawler; không gọi LLM thay thế.


### Ảnh trong thảo luận và xóa dữ liệu

Chat nhận nhiều ảnh PNG/JPEG qua trường `images` (mỗi phần tử có `name`, `data_url`), tối đa 4 ảnh, 2 MB/ảnh và 12 triệu điểm ảnh/ảnh. `GET /api/v1/chat/image-limits` trả giới hạn cho client. Ảnh được OCR bằng Tesseract tiếng Việt local; toàn bộ chữ của từng ảnh được đưa vào phần tài liệu tham khảo và che PII trước khi gửi model. Không gửi ảnh gốc tới model. Preview được lưu trong checkpoint, trả lại trong `ChatHistoryItem.images`. Ảnh không đọc được hoặc tổng chữ vượt 40.000 ký tự bị từ chối; không bỏ qua ảnh lỗi.

Hỏi chọn giá trị như “sửa lương thành bao nhiêu” giữ nguyên Điều hợp đồng để đối chiếu dữ kiện, nhưng không ghép mọi chủ đề của Điều đó vào truy vấn luật hoặc phạm vi trả lời. Khi cần mức lương, nguồn bổ sung gồm quy tắc tiền lương và bảng mức/hiệu lực của nghị định được kho xác minh theo ngày áp dụng; không lấy số tiền từ nhận xét báo cáo cũ. Bộ kiểm chứng và hai lượt sinh giữ nguyên. Hồi quy JSON/SSE, lịch sử và báo cáo đính kèm: `tests/unit/test_qa_salary_scope.py`.

Frontend chặn gửi đồng thời bằng khóa đồng bộ, bảo vệ callback SSE theo request và hủy request khi rời hợp đồng. Có thể soạn chữ/chọn ảnh khi đang phản hồi; gửi, chuyển và xóa hội thoại được khóa đến khi hoàn tất. Chưa có nút Stop: checkpoint hiện chưa lưu an toàn bản trả lời dừng giữa chừng qua bước kiểm chứng. Có thể chỉnh câu hỏi cũ và gửi lại thành lượt mới.

Sự kiện cuối của chat chỉ được phát sau khi generator LangGraph đã kết thúc, đề xuất đã lưu và khóa hội thoại đã nhả. Client kết thúc ngay tại `done`, bỏ frame đến sau và không chờ EOF hoặc hủy transport; danh sách hội thoại làm mới nền, lỗi làm mới chỉ hiện thông báo. Hồi quy: `tests/unit/test_contract_collaboration.py`, `frontend/src/lib/chatLifecycle.test.js`.

Rà toàn hợp đồng yêu cầu khai báo cả Điều được nhận xét không cần ưu tiên sửa/chưa đủ căn cứ trong `cited_clauses`, không chỉ Điều có đề xuất sửa. Không tự ghép số Điều luật vào nguồn hợp đồng. Đối chứng đúng phiên người dùng và giới hạn kiểm thử: `outputs/current-session-flow-20261215/REPORT.md`.

`DELETE /api/v1/contracts/{id}` kiểm tra sở hữu trong transaction, chặn hội thoại/thao tác áp dụng đang chạy, xóa bản ghi hợp đồng và các quan hệ cascade đã có (chunks, phiên bản, báo cáo, hội thoại, đề xuất, thao tác áp dụng); sau commit dọn file tải lên. Lỗi dọn file được log để xử lý tiếp. Checkpoint/bộ nhớ LangGraph có thể còn lưu vật lý nhưng không truy cập được qua API khi hợp đồng đã xóa.

`DELETE /api/v1/contracts/{id}/conversations/{conversation_id}` kiểm tra sở hữu, khóa hàng và chặn khi đang xử lý, sau đó đánh dấu `deleted_at`. Giữ checkpoint, đề xuất và nguồn gốc các phiên bản/báo cáo đã tạo; hội thoại bị ẩn và không thể dùng lại qua API. Cột `contract_conversations.deleted_at` được bổ sung bằng `ADD COLUMN IF NOT EXISTS` khi khởi động; không thay đổi/xóa dữ liệu cũ. Giao diện yêu cầu xác nhận cho cả hai thao tác xóa, hiển thị lỗi/thành công và cập nhật danh sách.

QA chọn cả bản hợp nhất đã có trong kho khi tên luật và ngày áp dụng phù hợp; bản toàn văn chứa sửa đổi chưa đến ngày áp dụng không được dùng cho câu hỏi lịch sử. Tìm kiếm độc lập vẫn giữ nguồn thuộc chế độ pháp luật khác. Bộ nạp corpus giữ phần mở đầu không đánh số của Điều trong các khoản/điểm con; corpus cũ cần nạp lại nguồn để phục hồi chữ đã bị mất. Nguồn bổ sung về mức đóng bảo hiểm chỉ phục vụ câu hỏi mức đóng, không tự chèn vào câu hỏi quyền hưởng chỉ vì có chữ “đã đóng”.

Chỉ lược nguồn sửa đổi trùng khi lời mở đầu bản hợp nhất liệt kê đúng số hiệu và tiêu đề Điều được truy hồi chỉ rõ luật đang sửa. Giữ nguồn nếu câu hỏi nêu đích danh văn bản đó, nguồn thuộc chế độ khác hoặc chưa xác minh quan hệ hợp nhất; không cắt ngắn Điều để giảm ngữ cảnh.

Vilao dùng hướng dẫn JSON thống nhất cho gọi đồng bộ, bất đồng bộ và streaming để tránh gateway trả lại object cấu hình định dạng. Kiểm chứng vẫn yêu cầu đúng mã nguồn, đủ từng phần nguồn liên quan, điều kiện và ngoại lệ; phản hồi rỗng hoặc object cấu hình vẫn bị từ chối. Không thay ngân sách retry hoặc API. Hồi quy: `test_qa_source_completeness.py`, `test_qa_insurance_rates.py`, `test_llm_retry.py`, `test_qa_groq_payload.py`, `test_qa_streaming.py`.


Kiểm chứng QA Vilao dùng ngân sách riêng 32.768 token và read timeout 300 giây do suy luận và JSON cùng chia ngân sách đầu ra; các lượt sinh khác giữ mặc định. Điều kiện nguồn/coverage và hai lượt sinh/sửa giữ nguyên. Bổ sung căn cứ lao động có thể dựa vào định danh nguồn đã truy hồi còn hiệu lực khi câu hỏi dùng ngôn ngữ tự nhiên; nghỉ việc riêng không kích hoạt căn cứ chấm dứt.


Hồi quy QA lao động 16/12/2026: câu BHYT nhiều hợp đồng lấy đủ Điều13 từ bản hợp nhất40/VBHN-VPQH đúng ngày16/03/2026 khi khả dụng theo ngày hỏi; không nhầm với truy hồi tỷ lệ đóng. Câu chấm dứt hỏi bàn giao bổ sung Điều5 về trách nhiệm thực hiện thỏa thuận hợp pháp. Prompt giữ dữ kiện/ngoại lệ đã xác định và kiểm điều kiện ở lời dẫn trước danh sách điểm; không đổi validator hoặc rubric. Test: `test_qa_insurance_rates.py`, `test_qa_source_completeness.py`.


QA coverage 16/12: `_retrieve_node` giữ toàn bộ phần nguồn và tách thêm lời dẫn kết thúc dấu hai chấm trước danh sách a/b thành mã `.lead`, được schema/validator kiểm độc lập. Không bỏ lời dẫn khỏi các phần cũ hoặc nới điều kiện kiểm. Test `test_source_list_lead_is_an_independent_required_coverage_item` dùng nguồn giả lập. Hồi quy có chọn lọc8+2+1+1 nằm trong `outputs/labor_qa_alqac_20261216_targeted_summary.md`; không đo lại toàn100.


QA lời dẫn nguồn: `_generate_node` nhận lại nguyên văn các phần `.lead` đã có trong `_legal_provisions` ở cuối prompt cho câu hỏi luật trực tiếp, yêu cầu phân biệt điều kiện đã rõ/chưa rõ/không áp dụng. Không thêm điều kiện hoặc đáp án từ benchmark, không đổi checker. Hồi quy synthetic lead/no-lead trong `test_qa_source_completeness.py`; lượt riêng DeepSeek/Vilao không gọi Groq: `outputs/labor_qa_alqac_20261216_targeted05_vilao_only/REPORT.md` (3/4 ý, chưa đạt toàn rubric).


QA điều kiện còn thiếu: hướng dẫn generator nêu mục Cần xác minh và thời điểm theo nguồn khi dữ kiện chưa rõ; checker không cộng việc chép quy tắc chung rồi bỏ điều kiện áp dụng. Giữ validation/coverage/citation và2 lượt. Kiểm riêng DeepSeek/Vilao không Groq tại `outputs/labor_qa_alqac_20261216_targeted06_vilao_only/REPORT.md`: chưa đạt do lần1 bỏ điều kiện, lần2 lỗi citation; không chấm bản nháp thay đầu ra cuối.

### Xem hợp đồng và ảnh

Nút **Xem hợp đồng** trên thanh đầu màn hình phân tích/thảo luận mở file gốc đã tải lên trong khung bên phải. PDF và ảnh xem trực tiếp. Với DOCX, khung đọc hiển thị văn bản, bảng và ảnh nhúng từ tệp gốc. Bố cục và đánh số tự động có thể khác Word. Ảnh liên kết ngoài không được tải. Mặc định chọn bản upload gốc; các phiên bản đã sửa hiển thị toàn văn và được ghi rõ là nội dung đã sửa, không đổi báo cáo đang xem. Bấm ảnh đính kèm để xem lớn, dùng mũi tên chuyển ảnh; đóng bằng nút đóng hoặc Escape. Kéo mép trái để đổi độ rộng khung trên desktop; có thể dùng phím mũi tên khi chọn thanh kéo. Trên màn hình hẹp, khung xem dùng trọn vùng làm việc.

Lượt kiểm chứng bổ sung 11 câu được duyệt cap 5.000đ dùng checklist suy từ câu hỏi cho generator/checker, bổ sung tìm văn bản hướng dẫn khi hỏi thẩm quyền/cưỡng chế/thuật ngữ. Mã chấm và gold giữ nguyên; không thêm đáp án mẫu. Hồ sơ tại outputs/qa_failed11_20261222/.

Lượt 11 câu còn lỗi đã hoàn thành: **1/11 khớp gold/rubric, 10 chưa đạt**, 41 request, 507.592 token, chi phí quy đổi **217,61đ / 5.000đ**. Không coi đây là bản đã sửa dứt điểm. [Báo cáo phân biệt lỗi hệ thống và nghi vấn bộ chuẩn](outputs/qa_failed11_20261222/README.md).
