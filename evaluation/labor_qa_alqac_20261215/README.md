# 100 câu lao động–bảo hiểm theo định dạng ALQAC

**Bộ tự xây, không phải dữ liệu ALQAC chính thức.** Mốc đối chiếu: **15/12/2026**. Gồm 48 Đúng/Sai (24 Đúng, 24 Sai), 43 trắc nghiệm A–D và 9 tự luận, phân bố theo 10 chủ đề đã thống nhất. Nhãn do AI kiểm nguồn chính thức; chưa được chuyên gia duyệt. Chưa chạy inference, chưa có điểm hệ thống trên bộ này.

Đọc [toàn bộ đề](PREVIEW.md), [đáp án và nguồn](ANSWER_KEY.md). Đề là các tình huống độc lập, không cần tải hợp đồng hay đọc “Điều 2”. Không tuyên bố đại diện thống kê mọi vấn đề người đi làm: chủ đề được chọn theo nhu cầu thường gặp và chất liệu hợp đồng, chưa có khảo sát người dùng.

## Dữ liệu và nguồn

- `private_test.json` / `private_test_GOLD.json`: cùng cấu trúc trường với bản ALQAC cục bộ. Đề có `question_id`, `question_type`, `text`, thêm `choices` cho trắc nghiệm; gold thêm `answer`, `relevant_articles`.
- `inputs.jsonl`: chỉ có câu hỏi, phương án, loại câu, ID và ngày cho runner. Không có đáp án, lý do hay nguồn chuẩn. `gold.jsonl`, `review.jsonl`, `rubrics.jsonl` chỉ dùng chuẩn bị/chấm sau inference.
- `review.jsonl`: chủ đề, lý do đáp án, toàn đoạn nguồn theo Điều, URL chính thức, phiên bản và lịch sử từng câu. Trích đoạn đã bỏ một số header trang; PDF gốc và bản text nguyên được giữ để đối chiếu, không coi metadata hiệu lực của corpus sản phẩm là đáp án chuẩn.
- `sources/`: ba bản hợp nhất năm 2026 của BLLĐ, BHXH, BHYT và Luật Việc làm 2025 có hiệu lực năm 2026; URL/hash trong manifest. `SOURCE_REVIEW.json` ghi rà thời điểm áp dụng, gồm những sửa đổi đã ban hành nhưng chưa có hiệu lực tại mốc đề.
- `REUSE_REVIEW.json`: rà đủ 48 câu cũ và 24 câu bổ sung; bộ mới có **35 câu kế thừa tình huống, 65 câu soạn mới**. Kế thừa tình huống không đồng nghĩa chép nguyên câu hoặc đáp án cũ. Một câu mới có thể truy về nhiều nguồn. Các câu còn lại không được chọn chủ yếu vì là biến thể cặp/trùng chủ đề; BHYT/BHTN và các dạng câu còn thiếu được soạn mới.
- Tình huống của bộ 17 hợp đồng cũng được chuyển thành ví dụ tổng hợp, không sao chép danh tính/tài liệu thật vào đề. Nhãn và bộ đề này không được nạp vào corpus sản phẩm.

## Kiểm tra, khóa dữ liệu

```powershell
python -m evaluation.labor_qa_alqac_20261215.benchmark check
python -m pytest tests/evaluation/test_labor_qa_alqac.py tests/evaluation/test_dual_benchmark.py tests/evaluation/test_dual_report.py -q
```

`FROZEN.json` khóa đề, gold, rubric, mã chuyển đổi/chấm, nguồn và tài liệu. Không build đè bộ đã khóa; thay câu/đáp án phải tạo phiên bản mới. `LEGACY_HASHES.json` giúp xác nhận các file đề/gold cũ không đổi. Bộ này chưa dùng để sửa sản phẩm, nhưng tác giả AI đã xem dữ liệu và tham gia phát triển; phần tái sử dụng đã dùng debug trước đó. Không gọi là test mù hay holdout độc lập.

## Chạy QA và chấm bằng luồng hiện có

Chỉ thêm lựa chọn `--dataset labor` cho `evaluation.defense_round`, chỉ dùng `--stage general_qa`. Đây là tên luồng QA không đính kèm hợp đồng; câu hỏi vẫn chỉ thuộc lao động–bảo hiểm. Không chạy lại ALQAC hoặc phân tích toàn hợp đồng. Default `original` giữ nguyên.

Trong worker đánh giá cô lập, dùng cùng cấu hình/harness ALQAC hiện có: `CONTRACTLENS_EVAL_ISOLATED=1`; guard hiện yêu cầu provider Groq. Không tự đổi provider/model hoặc bỏ guard. Mỗi câu thread mới, bộ nhớ dài hạn tắt; model trả lời chỉ nhận `inputs.jsonl`, không nhận nguồn/rubric gold. Bộ chấm Qwen riêng dùng cấu hình hiện có; mọi điểm AI là tạm thời.

```powershell
python -m evaluation.defense_round lock --dataset labor --stage general_qa --out outputs/labor_qa_alqac_20261215_run01
python -m evaluation.defense_round generate --dataset labor --stage general_qa --out outputs/labor_qa_alqac_20261215_run01
python -m evaluation.defense_round judge --dataset labor --stage general_qa --out outputs/labor_qa_alqac_20261215_run01
python -m evaluation.labor_qa_alqac_20261215.benchmark score --out outputs/labor_qa_alqac_20261215_run01
```

Các lệnh inference ở trên chỉ là hướng dẫn, **chưa thực hiện trong đợt chuẩn bị này**. Resume cùng snapshot/cấu hình chỉ chạy ID chưa có; giữ lỗi, không chạy lại để chọn đáp án tốt. Đổi mã/model phải dùng lượt mới. Không dùng `dual_report` cũ để chấm bộ mới vì báo cáo đó giả định bộ hợp đồng 48 câu.

Đúng/Sai và trắc nghiệm chấm kết luận rõ, không lấy chữ trong lập luận phụ làm đáp án. Tái dùng bộ trích nhãn hiện có; nhãn trích bằng model phải kèm đoạn chứng minh từ đầu ra thật. Tự luận chấm theo đủ các ý bắt buộc trong rubric khóa trước, chấp nhận diễn đạt tương đương, không chấm bằng từ khóa. Căn cứ đúng và hỗ trợ bởi context thực được báo riêng. Không trả lời, lỗi và chưa kết luận vẫn nằm trong mẫu số; báo điểm theo loại câu/chủ đề và số câu chưa chấm. Chưa có điểm cho đến khi có đầu ra thật.
