# QA workflow (LangGraph)

Đồ thị hỏi đáp trong `app/agents/qa_agent.py`.

Trong `generate`, nhận diện câu hỏi về nghĩa vụ ghi hợp đồng dùng đúng ranh giới từ; nội dung bảo hiểm thất nghiệp trong bản cần kiểm không tự kích hoạt giới hạn cho câu hỏi “có cần ghi”. Bộ kiểm mã nguồn không dùng Điều của nhận định sau để bác trích dẫn diễn giải trước đó trên cùng dòng; mã đứng trước nhãn Điều vẫn được đối chiếu. Không thay node/cạnh, retry hay bộ kiểm chứng nhận định.

Trong `retrieve`, ý định muốn sửa nhưng chưa có câu chữ và chưa yêu cầu đánh giá bản sửa đi vào `generate` với ngữ cảnh soạn mới; không đưa nguyên câu yêu cầu làm “Nội dung đề xuất cần kiểm tra”. Yêu cầu soạn chế độ bảo hiểm được bổ sung nguồn chi tiết về đóng/căn cứ lương khi đã có Điều 168 BLLĐ. Không thêm node/cạnh, không nới kiểm số liệu hoặc ngân sách thử lại.

Trong `generate`, SSE `answer` phát snapshot phần diễn giải đang sinh từ JSON thông qua custom stream của LangGraph; Vilao đọc token bằng HTTP streaming. Client hiện nhãn đang kiểm chứng. Khi kiểm chứng thất bại, phát snapshot rỗng để xóa nháp trước lượt sửa; `done` thay bằng bản cuối đã kiểm chứng. Chỉ bản cuối vào checkpoint messages/history/memory; các node/cạnh và giới hạn thử lại giữ nguyên. Prompt đặt câu trả lời trực tiếp trước phần giải thích; không ép kết luận chắc chắn khi thiếu nguồn. Test: `test_qa_streaming.py`, `test_qa_self_correct.py`.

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

Các nguồn đã chọn giữ nguyên toàn văn thay vì cắt ở 6.000 ký tự. `generate` chuẩn hóa mã nguồn ghép/có khoảng trắng, đối chiếu với cụm Điều gần mã và chỉ sửa mã sai khi có một nguồn cùng văn bản khớp duy nhất. Trường hợp không xác định được đi qua retry hiện có trước khi ghi lịch sử. Bản soạn lẫn mã nguồn chat, lặp toàn văn trong phần giải thích hoặc liệt kê ngoài yêu cầu chỉ dẫn chiếu cũng dùng cùng retry; các lỗi được gộp để sửa một lần.

Đề xuất giữ trong metadata được đưa vào bản sao history gửi LLM đúng phiên bản; không thêm vào câu trả lời hiển thị. Khi hỏi “bản sửa đó”, truy hồi lấy câu chữ của thẻ đúng Điều, không lấy nhận định cũ làm kết luận. Nhánh soạn chỉ dẫn chiếu dùng prompt ngắn và vẫn đi qua các bộ kiểm tra/retry ở node `generate` hiện có.

Nhánh rà toàn hợp đồng nhận các câu hỏi tổng quát tự nhiên như “hợp đồng của tôi sai cái gì sửa như nào?”. Hệ thống lấy đủ các Điều của phiên bản, thay vì để AI trả lời toàn hợp đồng từ một số chunk gần nghĩa; câu hỏi chỉ rõ Điều hoặc chủ đề riêng vẫn dùng nhánh truy hồi hẹp. Log trích dẫn bị loại có kèm danh sách Điều đã truy hồi và phạm vi, không kèm nội dung hợp đồng.

Hồi quy sau lượt chốt: cùng cạnh retry `generate` kiểm tra kết luận Sai có tự thêm tính loại trừ vào cam kết giai đoạn hay không, hỏi quy tắc tính hạn thay vì hỏi dữ kiện, và khẳng định hạn chót chỉ từ việc nguồn không nhắc ngày nghỉ (cả khi lý do đứng sau kết luận). Không tự đổi nhãn; thiếu căn cứ vẫn nêu giới hạn hoặc kết thúc theo `finalize` hiện có. Không thêm node, cạnh hay lượt retry.
