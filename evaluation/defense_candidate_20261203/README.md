# Bộ test ứng viên để xem và kiểm định trước khi chạy hệ thống

Ngày soạn: 03/12/2026. **Bản ứng viên có nội dung, chưa phải benchmark đã được xác nhận.**

Mở [PREVIEW.md](PREVIEW.md) để xem đủ câu hỏi, dữ kiện, nhãn đề xuất và căn cứ từng ca.
Không chạy ContractLens để chọn ca, sửa nhãn hoặc loại câu máy trả lời sai ở giai đoạn này.

## Đã có trong gói

| Nhóm | Số tình huống | Nhãn đề xuất | Mục đích |
|---|---:|---|---|
| 12 chủ đề × 4 biến thể | 48 | 24 vi phạm, 24 hợp lệ | Ngưỡng số, điều kiện, phủ định, thỏa thuận có lợi hơn |
| Thiếu dữ kiện quyết định | 6 | Chưa đủ dữ kiện | Kiểm tra việc kết luận quá chắc hoặc bịa dữ kiện |
| Tổng | 54 | Chưa có nhãn gold cuối | 108 câu T1/T2, không phải 108 tình huống độc lập |

12 chủ đề: thời gian thử việc, lương thử việc, giờ làm bình thường, tiền lương làm thêm,
giấy tờ/đặt cọc, kỷ luật bằng tiền, phép năm, nghỉ việc/báo trước, kỳ trả lương,
thai sản, đào tạo, BHXH bắt buộc. Đây là phạm vi nội dung được công bố, không phải
toàn bộ pháp luật lao động.

Mỗi ca có dữ kiện quyết định, đoạn Điều 1, câu hỏi đánh giá Điều (T1), câu hỏi căn cứ (T2),
đáp án đề xuất, lý do và link văn bản chính thức. Mốc đánh giá cố định 15/01/2026;
không dùng chữ "luật hiện hành" mà thiếu ngày. Người duyệt phải kiểm lại sự đầy đủ
của phiên bản luật và điều kiện áp dụng, không chỉ xem Điều có tồn tại không.

Nguồn đã đọc: [BLLĐ hợp nhất 125/VBHN-VPQH](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)
và [Luật BHXH 41/2024/QH15](https://xaydungchinhsach.chinhphu.vn/toan-van-luat-so-41-2024-qh15-bao-hiem-xa-hoi-119240723163650489.htm).
125/VBHN-VPQH là bản hợp nhất để đọc; căn cứ định danh trong đáp án vẫn ghi BLLĐ 45/2019/QH14.
Đọc nguồn chính thức không thay thế việc người có chuyên môn xác nhận cách áp dụng.

## Quy trình duyệt bộ test

1. **Duyệt ẩn nhãn:** người gán nhận `BLIND_REVIEW.csv`, hướng dẫn và nguồn luật;
   không nhận PREVIEW, source.json, candidate_gold hoặc REVIEW.csv trước khi gán xong.
   Điền nhãn `violation`, `compliant` hoặc `insufficient_facts`, căn cứ đã mở, dữ kiện
   quyết định và lập luận mạnh nhất cho kết luận ngược lại. Nếu chưa chắc thì ghi rõ,
   không tự coi AI đề xuất là đúng.
2. **Phản biện và chốt:** sau khi khóa bản gán độc lập, đối chiếu `REVIEW.csv` với
   nhãn đề xuất. Kiểm số hiệu, Điều/Khoản/Điểm, ngày, ngoại lệ, dữ kiện và cách hỏi.
   Ca tranh chấp được giữ nguyên trong hồ sơ và đưa sang nhóm chưa chốt, không âm thầm
   sửa để làm đẹp bộ test. Không dùng kappa giữa các lần AI làm chứng nhận pháp lý.
3. **Kiểm nguồn và chất lượng:** mọi ca chính có lý do kiểm được, có nhãn cuối và
   không thiếu dữ kiện quyết định. Nhóm thiếu dữ kiện được chấm riêng. Đánh giá lại
   độ cân bằng và cỡ mẫu sau phân xử; không ép tỷ lệ cân bằng bằng cách đổi nhãn.
4. **Chia tập và đóng băng sau duyệt:** định trước cách dùng dev/test theo nguồn
   hợp đồng hoặc họ tình huống; các biến thể liên quan không được tách ngẫu nhiên
   theo câu T1/T2. Không gọi bộ này độc lập với tác giả sửa code: tác giả đã biết
   lỗi cũ. Sau khi xem kết quả để sửa hệ thống, phần đó chỉ còn là regression.

`gold_label` của toàn bộ gói đang là `null`. Chưa có người duyệt thì không được chạy
scorer rồi gọi nhãn đề xuất là gold đã xác nhận. Không tự điền tên người duyệt.
Nếu chỉ có một người gán không chuyên luật, ghi đúng hạn chế này; không tuyên bố
đồng thuận giữa hai người hoặc chuyên gia xác nhận.

## Điều kiện để gọi là bộ đánh giá đầy đủ của đồ án

Gói này mới là thành phần **đánh giá Điều và QA căn cứ**. Các phần sau chưa được dựng
hoặc gán nhãn trong gói; không cộng chúng vào số mẫu đã hoàn thành:

| Phần còn cần | Điều kiện nghiệm thu trước chạy |
|---|---|
| Toàn hợp đồng tổng hợp | Nhiều nền có cấu trúc khác nhau; có nền sạch, một lỗi, nhiều lỗi. Gán nhãn mọi Điều và cả nội dung bắt buộc còn thiếu, không lấy nhãn Điều bơm làm nhãn cả hợp đồng |
| 1–4 hợp đồng thật | Có quyền sử dụng, ẩn danh, rà mọi Điều trước khi xem đầu ra; báo riêng dưới dạng nghiên cứu tình huống |
| OCR/đọc file | Có bản người đọc đối chiếu, cấu trúc Điều chuẩn độc lập với parser; lỗi OCR/tách Điều là lỗi hệ thống, không loại mẫu |
| Hỏi đáp không có căn cứ đủ | Quy định rõ khi nào được kết luận, khi nào phải hỏi thêm; không ép thành nhãn hợp lệ |
| Bộ truy xuất bên ngoài | Giữ riêng phép đo retrieval, công bố coverage và ngày snapshot DB; không dùng thay điểm QA hoặc rà hợp đồng |

Không tạo câu hỏi T3 cho 54 đoạn đơn lẻ rồi gọi đó là đánh giá toàn hợp đồng.
Không lấy output của chunker làm nguồn duy nhất cho gold vì sẽ che lỗi mất hoặc gộp Điều.
Không thêm case id, nhãn hoặc số Điều gold vào input cho hệ thống.

Trước lượt chạy cuối, cần đóng băng dữ liệu đã phân xử, cách chấm và hệ thống.
So sánh `rule_only` và `full` cho phát hiện trên cùng dữ liệu có gold phù hợp.
QA chấm riêng kết luận, căn cứ hỗ trợ kết luận, nguồn hợp đồng và khả năng nhận ra thiếu dữ kiện.
Trên 48 ca đủ dữ kiện, trả lời lảng tránh vẫn là lỗi; không bỏ các câu đó khỏi mẫu số.
Trên 6 ca thiếu dữ kiện, chỉ nói "chưa rõ" chưa đủ: phải nêu đúng dữ kiện quyết định.
Các câu T1/T2 cùng tình huống và các biến thể cùng họ không được coi là quan sát độc lập.

## File và kiểm tra offline

| File | Vai trò |
|---|---|
| `source.json` | Nội dung soạn, nguồn và nhãn đề xuất; không phải input inference |
| `PREVIEW.md` | Bản dễ đọc để xem và phân xử nhãn |
| `inputs_no_gold.jsonl` | 108 câu, không chứa trường nhãn/căn cứ gold/nhóm ca |
| `candidate_gold.jsonl` | Đáp án đề xuất tách riêng; `gold_label=null` |
| `BLIND_REVIEW.csv` | Phiếu gán nhãn ẩn đáp án, 54 tình huống |
| `REVIEW.csv` | Phiếu đối chiếu và phân xử, có nhãn đề xuất |
| `DRAFT_MANIFEST.json` | Thống kê và hash bản nháp; không phải mốc đóng băng |

Tạo lại bản xem trước, chỉ khi chưa có ghi chép người duyệt:

```powershell
python evaluation/defense_candidate_20261203/build_preview.py
```

Script chỉ dùng thư viện chuẩn, có assert cho số mẫu, cân bằng từng chủ đề, ID,
tách nhãn khỏi input và trạng thái gold. Script dừng trước khi ghi nếu phát hiện
ghi chép người duyệt ở một trong hai CSV. Nó không import ứng dụng, gọi LLM,
truy cập DB, đọc dữ liệu riêng hoặc thay đổi các bộ đã đóng băng.

Kiểm tra cấu trúc không chứng minh nhãn đúng pháp lý. Không có dự đoán, điểm số
hay cam kết bộ này sẽ làm hệ thống đạt điểm cao hơn.
