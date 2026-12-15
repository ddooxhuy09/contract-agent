# Kiểm thử backend thật — báo cáo và chat — 15/12/2026

## Phạm vi

Gọi HTTP thật tới FastAPI trong stack ContractLens, dùng Postgres, embedding và model đang được cấu hình. Script tự tạo tài khoản và DOCX giả lập mới, có nhãn rõ không có giá trị giao kết. Không dùng hợp đồng của người dùng, không lưu mật khẩu, token hoặc đọc `.env`. Các unit test dùng mock được báo riêng với phép thử live.

Runner: `scripts/verify_report_chat_live.py`. Mỗi lượt phải có `--run-id` và thư mục `--output` mới. Runner có assert cho upload/phân tích, xuất báo cáo, chat JSON/SSE, khóa hội thoại, kiểm tra/áp dụng đề xuất, phiên bản cũ/mới, lặp operation ID, lịch sử và quyền sở hữu.

```powershell
$auditRunId = "audit-" + [guid]::NewGuid().ToString("N")
docker compose -p contractlens exec -T api python -u /app/scripts/verify_report_chat_live.py --run-id $auditRunId --output /tmp/$auditRunId
```

## Lỗi đã sửa

1. `/analyze` trả 502 với câu “thanh toán bằng chuyển khoản/tiền mặt”: regex không có nhóm bắt nhưng `_find_first_match` luôn đọc `group(1)`. Sửa regex để bắt đúng phương thức, không lấy lẫn câu phạt tiền phía sau. Hồi quy: `tests/unit/test_finance_extraction.py`.
2. Yêu cầu soạn Điều hoàn chỉnh, “bắt đầu bằng tiêu đề Điều 2”, bị nhận thành câu chữ đã được cung cấp để kiểm tra. Chỉ bỏ tín hiệu định dạng khỏi bước nhận diện intent, vẫn giữ nguyên câu hỏi gốc gửi vào luồng xử lý. Hồi quy gồm yêu cầu soạn mới và bản sửa thật có cùng tín hiệu định dạng: `tests/unit/test_qa_revision.py`.
3. Sau áp dụng, câu hỏi yêu cầu chỉ trả lời nguyên văn Điều hiện hành vẫn nhận thêm đánh giá pháp luật ngoài phạm vi, bị checker từ chối hai lần. `_focused_answer_note` ưu tiên phạm vi nội dung hợp đồng cho yêu cầu giới hạn rõ; câu hỏi pháp luật và soạn sửa vẫn giữ phạm vi riêng. Vẫn gọi checker, kiểm trích dẫn và giữ vòng sửa hiện có. Hồi quy: `tests/unit/test_qa_explanation_scope.py`.
4. Câu trả lời đúng nhưng mất nguồn Điều hợp đồng khi model trả `cited_clauses=["Điều 2"]`, vì bộ lọc chỉ nhận `"2"`. `_verified_contract_citations` bỏ tiền tố nhãn rồi vẫn đối chiếu chính xác với tập Điều đã truy hồi; không nhận Điều 99 hoặc chuỗi ghép nếu không có trong tập hợp lệ. Caller ghi log cũng dùng cùng phép xác minh. Hồi quy: `test_qa_memory.py` và luồng generate/checker trong `test_qa_explanation_scope.py`.

Không thay API/schema, node đồ thị, số lượt retry, điều kiện kiểm chứng nguồn hoặc bước duyệt trước áp dụng.

## Bằng chứng và kết quả

- `outputs/report-chat-live-20261215-r1/`: tái hiện 502 trước bản sửa parser. Upload/index thành công, phân tích thất bại; chưa chạy áp dụng.
- `outputs/report-chat-live-20261215-r2/`: sau sửa parser, phân tích 3/3 Điều, không còn Điều chưa kiểm; xuất JSON/Markdown/DOCX/HTML và chat JSON thành công. SSE phát tiến độ, chặn request đồng thời bằng HTTP 409, rồi phát `error` vì checker hai lần hết đầu ra ở 16.000 token suy luận, không có JSON. Luồng dừng trước áp dụng. Không coi lượt này là thành công.
- `outputs/report-chat-live-20261215-r3/`: sau sửa intent, phân tích 3/3 Điều và xuất đủ bốn định dạng; chat JSON thành công. SSE nhận đúng một `done`, không có `error`, lưu một đề xuất và 4 nguồn; request đồng thời và áp dụng chưa kiểm tra đều bị chặn bằng HTTP 409. Kiểm tra câu chữ rồi áp dụng thật tạo báo cáo/phiên bản mới, giữ nguyên báo cáo cũ; lặp operation ID không tạo trùng; phiên bản cũ bị chặn; DOCX trước/sau khớp nguyên văn. Chat sau áp dụng đọc đúng phiên bản nhưng bị checker từ chối do thêm nhận xét luật ngoài phạm vi. Lượt này thất bại ở bước chat cuối, chưa chạy kiểm lịch sử/quyền sở hữu.
- `outputs/report-chat-live-20261215-r4/`: sửa phạm vi chat đã có hiệu lực. SSE, kiểm tra, áp dụng, phiên bản/báo cáo, chống trùng và Word đều đạt; chat cuối trả lời đúng Điều 2 mới và lưu được tin nhắn. Lượt chạy vẫn thất bại vì nguồn `"Điều 2"` bị bộ lọc loại, nên chưa đạt kiểm tra `source_clauses`. Không tính lượt này là thành công toàn bộ.
- `outputs/report-chat-live-20261215-r5/`: **21/21 kiểm tra live đạt**, `summary.json` có `status=passed`. Phân tích đủ 3/3 Điều, không có Điều chưa kiểm; xuất JSON/Markdown/DOCX/HTML trước và sau áp dụng. SSE có tiến độ, đúng một `done`, không có `error`, lưu một đề xuất với 2 nguồn. Chặn chat đồng thời và áp dụng chưa kiểm tra bằng 409. Kiểm tra câu chữ chưa đổi phiên bản; áp dụng tạo phiên bản/báo cáo mới, đúng câu chữ đã biên tập, chỉ đổi Điều 2. Báo cáo cũ giữ nguyên; lặp operation ID trả cùng kết quả, không tạo trùng; phiên bản cũ bị chặn. DOCX làm việc trước/sau khớp nguyên văn. Chat cuối xác nhận không còn khoản phạt, trả nguồn Điều 2 và lưu tin nhắn trên phiên bản mới. Lịch sử có 3 cặp hỏi/đáp, đúng một chuyển phiên bản, đề xuất gốc được đánh dấu đã áp dụng. Tài khoản khác đọc báo cáo hoặc gọi SSE đều nhận 404.

Đối chiếu thêm không gọi model ở `r5/extra_checks.json`: mã phân tích/phiên bản/báo cáo đồng nhất; phần ngoài Điều 2 giữ nguyên; câu trả lời lương và câu trả lời sau áp dụng đúng nội dung/nguồn; JSON bằng chứng không lưu khóa thông tin đăng nhập. Đã đọc trực tiếp câu trả lời cuối, không chỉ kiểm HTTP 200.

Lượt R5 mất khoảng 12 phút 45 giây: phân tích ban đầu 123 giây, chat JSON 29 giây, soạn qua SSE 111 giây, kiểm tra câu chữ 357 giây, áp dụng và phân tích lại 80 giây, chat sau áp dụng 31 giây. Đây là độ trễ quan sát của lượt thử này, không phải cam kết thời gian phản hồi. Bước kiểm chứng model vẫn chậm; không tăng retry hoặc bỏ checker để rút ngắn.

182 test hồi quy liên quan đã passed sau các bản sửa, gồm parser, câu hỏi/bản sửa, phạm vi trả lời, nhãn nguồn, JSON/SSE, lịch sử, payload checker và transaction collaboration trên schema Postgres tạm. Một cảnh báo deprecation của `crypt` từ dependency; không thêm dependency. Không coi các test dùng mock này là bằng chứng model thật đã hoàn tất luồng live.

## Giới hạn công cụ

Trình duyệt tự động không khởi tạo được do lỗi Windows sandbox `CreateProcessWithLogonW failed: 1920`; đợt này kiểm backend trực tiếp qua HTTP, chưa thao tác lại UI với backend thật. HTML xuất báo cáo được kiểm qua API, chưa kiểm hộp thoại in PDF của trình duyệt.

Phép chẩn đoán replay checkpoint và lưu prompt/phản hồi thô đã bị duyệt tự động chặn do lo ngại dữ liệu hợp đồng gửi ra model; phép đó không chạy. Tiếp tục bằng tài khoản/DOCX giả lập mới qua API bình thường, giữ nguyên bộ kiểm chứng.
