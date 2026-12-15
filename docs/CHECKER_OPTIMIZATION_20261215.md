# Tối ưu checker — 15/12/2026

## Thay đổi

Checker Vilao gửi `reasoning_effort=low` riêng cho lời gọi kiểm chứng. `get_chat_model` bind tùy chọn vào request, không sửa model cache hoặc mặc định của planner, sinh nháp và phân tích. Groq/Gemini giữ hành vi trước đó. [DeepSeek mô tả tham số này](https://api-docs.deepseek.com/guides/thinking_mode/) là điều khiển mức suy luận; hỗ trợ qua gateway phải được kiểm bằng request thật.

Không cắt nguồn, khoản/điểm, ngày đối chiếu, dữ kiện hợp đồng hoặc schema kiểm chứng. Giữ nguyên kiểm phạm vi, nguồn Lx, mã nhận định A/P, đối chiếu từng phần nguồn, điều kiện/ngoại lệ bản soạn và xử lý lỗi theo hướng không công bố nháp chưa đạt. Ngân sách đầu ra vẫn 32.768 token cho Vilao, 8.192 cho Groq; timeout checker Vilao vẫn 300 giây. Không đổi API, SSE, node/cạnh, checkpointer hoặc số lượt thử.

## Kiểm chứng

- 322 test liên quan đạt (300 test chính và 22 test chẩn đoán), gồm wire payload, toàn văn nguồn, schema/coverage, nguồn thiếu/trùng/bịa, phạm vi, câu chữ, JSON/SSE, retry, lịch sử, bảo mật log và transaction Postgres trên schema tạm. Có một cảnh báo deprecation của `crypt` từ dependency.
- `scripts/verify_checker_latency_live.py` gọi checker và model cấu hình thật bằng **quy tắc/hợp đồng giả lập mới**, không đọc checkpoint hoặc hợp đồng người dùng. Lưu số liệu và cờ kết quả, không lưu prompt/phản hồi thô hoặc thông tin đăng nhập.
- `outputs/checker-latency-20261215-a1/` bị ngắt bởi một lần restart container API từ bên ngoài; không coi là lượt hoàn tất.
- `outputs/checker-latency-20261215-a2/results.json`: 11/11 phép thử đạt: 3 đối chứng mặc định, 8 ở mức suy luận mới. Hai ca đúng được chấp nhận; sáu ca trái nguồn, sai mã nguồn, bịa mức tiền trong bản soạn, mất ngoại lệ, bỏ nhóm liên quan và lạc đề bị bác. Mọi ca đều có verdict JSON hoàn chỉnh, `finish_reason=stop`; không tính lỗi mạng/JSON thành bằng chứng bác đúng.

Các fixture nhỏ không cho cải thiện tốc độ đồng đều: bản review hợp lệ 12,82 → 16,01 giây; ca mất ngoại lệ 18,12 → 13,11 giây; coverage hợp lệ 4,62 → 3,41 giây. Không suy từ các ca này rằng mọi request sẽ nhanh hơn. Phải xem phép thử HTTP đầy đủ cho bước từng mất khoảng 6 phút.

## Luồng HTTP đầy đủ

Chạy `scripts/verify_report_chat_live.py` với tài khoản/DOCX giả lập mới trên container kiểm thử riêng, dùng cùng Postgres, embedding, cấu hình model và code thật. Không công bố thêm cổng ra host. Container riêng tránh các lần restart API chính làm hỏng phép đo. Kết quả lưu trong `outputs/report-chat-live-20261215-opt1/`.

Bước duyệt câu chữ hoàn tất trong **74,91 giây**, so với **357,05 giây** ở R5, giảm khoảng **79%** (4,8 lần). Log stage của request review xác nhận riêng checker chạy **40,22 giây**, nhận **45 phần nguồn**, trả JSON hoàn chỉnh với `in_scope=true`, `supported=true`, không có lỗi, không cần lượt sinh thứ hai. Toàn bộ truy hồi, planner và sinh bản đánh giá vẫn chạy. Không đánh đồng 357 giây của endpoint cũ với thời gian một lời gọi checker.

**21/21 kiểm tra HTTP thật đạt**, tổng **466,93 giây** (7 phút 47 giây), so với 765,33 giây trước đó. SSE đúng một `done`, không `error`; có đề xuất và nguồn được lưu. Chặn chat đồng thời và áp dụng chưa kiểm tra; kiểm tra câu chữ không đổi phiên bản; áp dụng tạo phiên bản/báo cáo mới, chỉ đổi Điều 2, giữ nguyên báo cáo cũ. Lặp operation ID không tạo trùng; bản cũ bị chặn. Bốn định dạng báo cáo và Word làm việc trước/sau đạt. Chat cuối trả lời đúng không còn khoản phạt, kèm nguồn Điều 2; lịch sử và trạng thái áp dụng đúng; tài khoản khác gọi báo cáo/SSE bị chặn 404. Đã đọc câu trả lời cuối và đối chiếu summary, không chỉ kiểm HTTP 200.

`checker_stages.json` lưu log chẩn đoán đã lọc riêng contract giả lập, không có prompt/raw response. Ca chat lương đầu lượt cần hai bản nháp vì lần đầu bị checker bác phạm vi; cơ chế từ chối và sửa vẫn hoạt động. Sau khi lưu bằng chứng, container kiểm thử riêng được dừng; dịch vụ chính giữ nguyên.

Đối chứng trước tối ưu: [lượt R5](LIVE_BACKEND_AUDIT_20261215.md) đạt 21/21 kiểm tra, bước kiểm tra câu chữ 357 giây, tổng 765 giây. Hai lượt khác thời điểm, không phải benchmark nhiều mẫu có kiểm soát tải.

## Chạy lại

```powershell
$auditId = "checker-" + [guid]::NewGuid().ToString("N")
docker compose -p contractlens exec -T api python -u -m scripts.verify_checker_latency_live --output /tmp/$auditId
```

Đây là tập kiểm soát hồi quy phần mềm nhỏ, không thay thế thẩm định pháp lý hoặc chứng minh độ chính xác không đổi trên mọi hợp đồng. Đợt này kiểm backend qua HTTP, chưa kiểm lại thao tác trình duyệt.
