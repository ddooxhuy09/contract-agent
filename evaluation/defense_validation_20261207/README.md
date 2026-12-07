# Kiểm định bổ sung khóa trước khi sửa — 07/12/2026

**Cập nhật sau lượt v5:** theo yêu cầu sửa C026 và sáu câu luật chung chưa đạt, từ vòng v6 tập này được dùng để phát triển. Đề/gold và hash vẫn giữ nguyên, nhưng kết quả v6 không còn là kiểm định mới chưa dùng sửa. Các lần chạy chọn lọc được lưu riêng; lượt đầy đủ sinh mới một lần, không ghép câu đã đạt từ các phiên bản khác nhau.

24 câu nhận định pháp luật chung, hai câu cho mỗi trong 12 luật; 24 điều khoản hợp đồng lao động, 12 cặp Đúng/Sai. Mỗi tập có 12 Đúng và 12 Sai. Cặp hợp đồng giữ cùng bối cảnh, đổi một giới hạn hoặc nghĩa vụ. Đây là dữ liệu tổng hợp do AI soạn và đối chiếu nguồn, chưa được người hoặc chuyên gia duyệt.

`inputs.jsonl` chỉ chứa câu hỏi, văn bản trung tính và ngày đối chiếu; `gold.jsonl` tách nhãn, lý do, trích nguồn và căn cứ. `FROZEN.json` khóa hash trước khi sửa app; các bản nháp và phản hồi bị loại giữ trong `drafts/`. Không chọn dữ liệu theo kết quả hệ thống. Các Điều được chọn cho luật chung tránh Điều tham chiếu ALQAC đã dùng khi có đủ nguồn; cùng tác giả AI tham gia phát triển nên không gọi đây là test mù độc lập hoặc benchmark chuyên gia.

Nguồn chính thức và hash được ghi trong `SOURCE_REVIEW.json`. Bản trích Luật Tiếp cận thông tin lấy Điều 7–8 từ ảnh Công báo, AI chép và kiểm hình; chưa có người xác nhận. Một số nguồn hợp nhất được công bố sau ngày đối chiếu, bước kiểm nhãn yêu cầu loại nội dung có hiệu lực tương lai, vẫn cần chuyên gia rà soát. Câu hợp đồng do Codex soạn thành cặp ngắn và Qwen kiểm lại căn cứ; câu luật chung do GPT-OSS soạn và Qwen kiểm. Hai bước AI không thay cho hai chuyên gia độc lập.

Ngày đối chiếu cố định **15/01/2026**, không phải khẳng định luật hiện hành ngày chạy. Tập này không được nhập vào corpus pháp luật. Model trả lời không được cung cấp nhãn, rationale hoặc quote gold. Sau khi chạy tập mới, không dùng lỗi của nó để điều chỉnh bản đang đánh giá; nếu sửa tiếp phải ghi thành vòng phát triển khác.

Kiểm hash: `python -m evaluation.defense_validation check`. Inference và chấm dùng `evaluation.defense_round --dataset supplementary`; giữ nguyên mã, cấu hình và thư mục để resume phần chưa hoàn tất. Kết quả và giới hạn được xuất tại `outputs/defense_eval_20261207_v5/`.
