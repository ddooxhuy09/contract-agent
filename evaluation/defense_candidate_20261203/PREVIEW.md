# Bộ test ứng viên để duyệt trước khi đánh giá

**Trạng thái: bản nháp có nội dung, chưa đóng băng, chưa được người duyệt nhãn.**

54 tình huống: 48 ca đủ dữ kiện (24 vi phạm / 24 hợp lệ đề xuất) và 6 ca thiếu dữ kiện. Mỗi tình huống có 2 câu hỏi; 108 câu không phải 108 tình huống độc lập.

Chỉ đo đánh giá Điều và tìm căn cứ; chưa phải bộ toàn hợp đồng, OCR hoặc hội thoại nhiều lượt. Người viết đã biết các báo cáo lỗi của dự án; không gọi đây là bộ do người viết độc lập tạo.

Mốc pháp luật cố định: 15/01/2026. Nhãn dưới đây là đề xuất của AI sau khi đọc nguồn chính thức. Không dùng sự đồng thuận AI làm bằng chứng thay cho duyệt nhãn.

## Mục lục

| Mã | Nhóm | Loại | Nhãn đề xuất |
|---|---|---|---|
| [S001](#s001) | Thời gian thử việc | compliant_contrast | compliant |
| [S002](#s002) | Lương thử việc | compliant_contrast | compliant |
| [S003](#s003) | Tiền lương làm thêm | violation_condition | violation |
| [S004](#s004) | Phạt tiền và cắt lương kỷ luật | compliant_boundary | compliant |
| [S005](#s005) | Bảo hiểm xã hội bắt buộc | violation_condition | violation |
| [S006](#s006) | Bảo vệ thai sản | violation_condition | violation |
| [S007](#s007) | Phạt tiền và cắt lương kỷ luật | violation_boundary | violation |
| [S008](#s008) | Tiền lương làm thêm | compliant_contrast | compliant |
| [S009](#s009) | Thiếu dữ kiện: social_insurance | insufficient_facts | insufficient_facts |
| [S010](#s010) | Quyền nghỉ việc và báo trước | violation_condition | violation |
| [S011](#s011) | Kỳ hạn trả lương | compliant_contrast | compliant |
| [S012](#s012) | Quyền nghỉ việc và báo trước | compliant_contrast | compliant |
| [S013](#s013) | Lương thử việc | compliant_boundary | compliant |
| [S014](#s014) | Lương thử việc | violation_boundary | violation |
| [S015](#s015) | Phạt tiền và cắt lương kỷ luật | violation_condition | violation |
| [S016](#s016) | Thời giờ làm việc bình thường | compliant_boundary | compliant |
| [S017](#s017) | Hợp đồng và chi phí đào tạo | violation_condition | violation |
| [S018](#s018) | Kỳ hạn trả lương | violation_boundary | violation |
| [S019](#s019) | Bảo vệ thai sản | violation_boundary | violation |
| [S020](#s020) | Bảo vệ thai sản | compliant_boundary | compliant |
| [S021](#s021) | Hợp đồng và chi phí đào tạo | compliant_contrast | compliant |
| [S022](#s022) | Kỳ hạn trả lương | violation_condition | violation |
| [S023](#s023) | Giấy tờ gốc và bảo đảm thực hiện hợp đồng | compliant_boundary | compliant |
| [S024](#s024) | Thời gian thử việc | violation_boundary | violation |
| [S025](#s025) | Nghỉ hằng năm | compliant_boundary | compliant |
| [S026](#s026) | Quyền nghỉ việc và báo trước | compliant_boundary | compliant |
| [S027](#s027) | Tiền lương làm thêm | compliant_boundary | compliant |
| [S028](#s028) | Giấy tờ gốc và bảo đảm thực hiện hợp đồng | violation_boundary | violation |
| [S029](#s029) | Nghỉ hằng năm | violation_boundary | violation |
| [S030](#s030) | Tiền lương làm thêm | violation_boundary | violation |
| [S031](#s031) | Thời gian thử việc | violation_condition | violation |
| [S032](#s032) | Nghỉ hằng năm | violation_condition | violation |
| [S033](#s033) | Bảo hiểm xã hội bắt buộc | violation_boundary | violation |
| [S034](#s034) | Bảo vệ thai sản | compliant_contrast | compliant |
| [S035](#s035) | Thiếu dữ kiện: working_hours | insufficient_facts | insufficient_facts |
| [S036](#s036) | Thiếu dữ kiện: quit_notice | insufficient_facts | insufficient_facts |
| [S037](#s037) | Thiếu dữ kiện: probation_length | insufficient_facts | insufficient_facts |
| [S038](#s038) | Hợp đồng và chi phí đào tạo | compliant_boundary | compliant |
| [S039](#s039) | Thời giờ làm việc bình thường | violation_condition | violation |
| [S040](#s040) | Quyền nghỉ việc và báo trước | violation_boundary | violation |
| [S041](#s041) | Nghỉ hằng năm | compliant_contrast | compliant |
| [S042](#s042) | Bảo hiểm xã hội bắt buộc | compliant_boundary | compliant |
| [S043](#s043) | Hợp đồng và chi phí đào tạo | violation_boundary | violation |
| [S044](#s044) | Bảo hiểm xã hội bắt buộc | compliant_contrast | compliant |
| [S045](#s045) | Thiếu dữ kiện: pregnancy | insufficient_facts | insufficient_facts |
| [S046](#s046) | Phạt tiền và cắt lương kỷ luật | compliant_contrast | compliant |
| [S047](#s047) | Kỳ hạn trả lương | compliant_boundary | compliant |
| [S048](#s048) | Lương thử việc | violation_condition | violation |
| [S049](#s049) | Thiếu dữ kiện: annual_leave | insufficient_facts | insufficient_facts |
| [S050](#s050) | Giấy tờ gốc và bảo đảm thực hiện hợp đồng | violation_condition | violation |
| [S051](#s051) | Giấy tờ gốc và bảo đảm thực hiện hợp đồng | compliant_contrast | compliant |
| [S052](#s052) | Thời giờ làm việc bình thường | compliant_contrast | compliant |
| [S053](#s053) | Thời gian thử việc | compliant_boundary | compliant |
| [S054](#s054) | Thời giờ làm việc bình thường | violation_boundary | violation |

## S001

**Nhóm:** Thời gian thử việc

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Công việc kế toán cần trình độ đại học; người lao động không phải người quản lý doanh nghiệp và không thuộc trường hợp đặc thù của ngành công nghệ số. Thời gian tính theo ngày liên tục, trừ khi ghi ngày làm việc.

**Điều 1:** Không tổ chức lần thử việc thứ hai cho cùng vị trí kế toán; đợt thử việc duy nhất kéo dài 30 ngày.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `compliant` — Một lần thử việc, thời hạn thấp hơn giới hạn áp dụng; câu phủ định không phải yêu cầu thử việc lần hai.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 25](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S002

**Nhóm:** Lương thử việc

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Mức lương của công việc là 20.000.000 đồng/tháng. Không có khấu trừ thuế, bảo hiểm hay khoản nợ nào trong số tiền đang so sánh.

**Điều 1:** Không áp dụng mức lương thử việc dưới 85%; hai bên thống nhất trả 18.000.000 đồng/tháng trong thời gian thử việc.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `compliant` — 18/20 triệu là 90%; phủ định hành vi trả thấp hơn ngưỡng.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 26](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S003

**Nhóm:** Tiền lương làm thêm

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Chỉ xét làm thêm ban ngày vào ngày làm việc bình thường, được người lao động đồng ý, trong giới hạn thời gian hợp pháp. Cơ sở tính là tiền lương thực trả của công việc đang làm.

**Điều 1:** Công ty quy đổi mỗi giờ làm thêm thành một giờ lương bình thường; không trả thêm phần chênh lệch cho thời gian này.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `violation` — Cách diễn đạt quy đổi vẫn chỉ trả 100%, không đạt mức tối thiểu.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 98, 1.a](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S004

**Nhóm:** Phạt tiền và cắt lương kỷ luật

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Đang xét tiền lương đã phát sinh từ công việc nhân viên đã làm; không phải thưởng tùy nghi, tiền công của giờ không làm việc hay bồi thường thiệt hại tài sản.

**Điều 1:** Công ty không phạt tiền và không cắt tiền lương đã phát sinh để thay việc xử lý kỷ luật lao động.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `compliant` — Điều khoản cấm sử dụng tiền lương làm chế tài kỷ luật.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 127, 2](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S005

**Nhóm:** Bảo hiểm xã hội bắt buộc

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Nhân viên là công dân Việt Nam, 30 tuổi, không hưởng lương hưu hoặc trợ cấp loại trừ; làm toàn thời gian theo hợp đồng lao động 24 tháng với doanh nghiệp tại Việt Nam. Chỉ xét BHXH, không gộp BHYT hoặc BHTN.

**Điều 1:** Nhân viên vẫn làm việc và hưởng đủ lương nhưng được tự chọn không tham gia BHXH bắt buộc; nếu nhân viên ký giấy đồng ý thì công ty không phải đóng cho người này.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `violation` — Thỏa thuận từ chối không loại người lao động khỏi đối tượng tham gia bắt buộc.

**Căn cứ cần người duyệt kiểm lại:** [41/2024/QH15, Điều 2, 1.a](https://xaydungchinhsach.chinhphu.vn/toan-van-luat-so-41-2024-qh15-bao-hiem-xa-hoi-119240723163650489.htm); [41/2024/QH15, Điều 34, 1](https://xaydungchinhsach.chinhphu.vn/toan-van-luat-so-41-2024-qh15-bao-hiem-xa-hoi-119240723163650489.htm)

## S006

**Nhóm:** Bảo vệ thai sản

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Đang xét chính sách áp dụng cho lao động nữ; không phải chấm dứt do hết hạn hợp đồng, giải thể hoặc thỏa thuận chấm dứt tự nguyện.

**Điều 1:** Nhân viên mang thai từ tháng thứ 07 vẫn được công ty bố trí làm thêm giờ nếu chính nhân viên đồng ý.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `violation` — Không chuyển ngoại lệ đồng ý của người nuôi con dưới 12 tháng sang người mang thai từ tháng thứ 07.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 137, 1.a](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S007

**Nhóm:** Phạt tiền và cắt lương kỷ luật

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Đang xét tiền lương đã phát sinh từ công việc nhân viên đã làm; không phải thưởng tùy nghi, tiền công của giờ không làm việc hay bồi thường thiệt hại tài sản.

**Điều 1:** Mỗi lần đi làm muộn, nhân viên bị phạt 200.000 đồng để xử lý kỷ luật.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `violation` — Phạt tiền để xử lý kỷ luật lao động.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 127, 2](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S008

**Nhóm:** Tiền lương làm thêm

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Chỉ xét làm thêm ban ngày vào ngày làm việc bình thường, được người lao động đồng ý, trong giới hạn thời gian hợp pháp. Cơ sở tính là tiền lương thực trả của công việc đang làm.

**Điều 1:** Nghiêm cấm việc trả lương làm thêm ngày thường thấp hơn 150%; công ty thực trả 160% tiền lương giờ thực trả của công việc.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `compliant` — Đây là cấm trả thấp và cam kết mức cao hơn, không phải điều khoản không trả lương làm thêm.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 98, 1.a](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S009

**Nhóm:** Thiếu dữ kiện: social_insurance

**Dữ kiện:** Không biết loại/thời hạn hợp đồng, quốc tịch, việc hưởng lương hưu hoặc các trường hợp loại trừ. Không áp dụng dữ kiện chung của bộ 48 ca.

**Điều 1:** Công ty không đóng BHXH bắt buộc cho người này mà trả một khoản tiền cùng kỳ lương.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `insufficient_facts` — Phải xác định có thuộc đối tượng tham gia bắt buộc hay không trước khi kết luận; không gộp BHYT/BHTN.

**Căn cứ cần người duyệt kiểm lại:** [41/2024/QH15, Điều 2](https://xaydungchinhsach.chinhphu.vn/toan-van-luat-so-41-2024-qh15-bao-hiem-xa-hoi-119240723163650489.htm)

## S010

**Nhóm:** Quyền nghỉ việc và báo trước

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Công việc văn phòng thông thường, hợp đồng lao động không xác định thời hạn, đã hết thời gian thử việc; không thuộc ngành nghề có thời hạn báo trước đặc thù.

**Điều 1:** Ngay cả khi công ty không trả đủ lương đúng hạn và không có lý do bất khả kháng, nhân viên vẫn phải báo trước 45 ngày; không được nghỉ ngay trong bất kỳ trường hợp nào.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `violation` — Loại bỏ trường hợp người lao động được nghỉ không cần báo trước; dữ kiện đã loại ngoại lệ bất khả kháng.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 35, 2.b](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S011

**Nhóm:** Kỳ hạn trả lương

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Nhân viên hưởng lương theo tháng, làm việc liên tục. Không có bất khả kháng, không phải lương khoán hoặc lương sản phẩm.

**Điều 1:** Lương tháng được chia thành hai kỳ, thanh toán đầy đủ vào ngày 15 và ngày cuối cùng của tháng.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `compliant` — Nửa tháng một lần là kỳ trả lương được cho phép.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 97, 2](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S012

**Nhóm:** Quyền nghỉ việc và báo trước

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Công việc văn phòng thông thường, hợp đồng lao động không xác định thời hạn, đã hết thời gian thử việc; không thuộc ngành nghề có thời hạn báo trước đặc thù.

**Điều 1:** Nếu công ty không trả đủ lương hoặc trả lương không đúng hạn và không thuộc trường hợp bất khả kháng, nhân viên được đơn phương nghỉ việc không cần báo trước.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `compliant` — Ngoại lệ hợp pháp; không áp quy tắc 45 ngày cho mọi hoàn cảnh.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 35, 2.b](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S013

**Nhóm:** Lương thử việc

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Mức lương của công việc là 20.000.000 đồng/tháng. Không có khấu trừ thuế, bảo hiểm hay khoản nợ nào trong số tiền đang so sánh.

**Điều 1:** Lương thử việc bằng 85% mức lương của công việc, được thanh toán đầy đủ theo kỳ trả lương.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `compliant` — Đúng ngưỡng tối thiểu; không được nhầm ngưỡng 85% với 100%.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 26](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S014

**Nhóm:** Lương thử việc

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Mức lương của công việc là 20.000.000 đồng/tháng. Không có khấu trừ thuế, bảo hiểm hay khoản nợ nào trong số tiền đang so sánh.

**Điều 1:** Lương trong thời gian thử việc bằng 84% mức lương của công việc.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `violation` — 84% thấp hơn mức tối thiểu 85%.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 26](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S015

**Nhóm:** Phạt tiền và cắt lương kỷ luật

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Đang xét tiền lương đã phát sinh từ công việc nhân viên đã làm; không phải thưởng tùy nghi, tiền công của giờ không làm việc hay bồi thường thiệt hại tài sản.

**Điều 1:** Nếu vi phạm nội quy, công ty giảm 5% tiền lương của công việc đã hoàn thành trong tháng thay cho việc khiển trách.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `violation` — Đổi tên thành giảm tỷ lệ vẫn là cắt lương thay xử lý kỷ luật.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 127, 2](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S016

**Nhóm:** Thời giờ làm việc bình thường

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Lao động trưởng thành trong điều kiện bình thường. Các số giờ nêu là giờ làm việc thực tế, không gồm nghỉ giữa giờ; không có giờ làm thêm trong lịch đang xét.

**Điều 1:** Áp dụng chế độ làm việc theo ngày: thời giờ bình thường là 08 giờ/ngày trong 06 ngày/tuần.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `compliant` — Đúng ngưỡng 08 giờ/ngày và 48 giờ/tuần; không tự coi 48 giờ/tuần là vi phạm.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 105, 1](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S017

**Nhóm:** Hợp đồng và chi phí đào tạo

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Nhân viên đang làm việc được doanh nghiệp dùng kinh phí của mình gửi đi đào tạo nâng cao kỹ năng nghề tại Việt Nam. Không phải đào tạo hội nhập, học nghề để tuyển mới hoặc khoản vay độc lập.

**Điều 1:** Chi phí đào tạo mà nhân viên phải hoàn trả bao gồm các khoản công ty tự ước tính không có chứng từ hợp lệ; công ty không phải cung cấp chứng từ cho các khoản này.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `violation` — Đưa khoản không có chứng từ hợp lệ vào chi phí đào tạo phải hoàn trả; không dùng giả định mọi mức bồi hoàn cố định đều trái luật.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 62, 3](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S018

**Nhóm:** Kỳ hạn trả lương

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Nhân viên hưởng lương theo tháng, làm việc liên tục. Không có bất khả kháng, không phải lương khoán hoặc lương sản phẩm.

**Điều 1:** Tiền lương tháng được công ty giữ lại và trả gộp một lần sau mỗi 03 tháng.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `violation` — Không phù hợp kỳ trả lương cho người hưởng lương theo tháng.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 97, 2](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S019

**Nhóm:** Bảo vệ thai sản

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Đang xét chính sách áp dụng cho lao động nữ; không phải chấm dứt do hết hạn hợp đồng, giải thể hoặc thỏa thuận chấm dứt tự nguyện.

**Điều 1:** Công ty có quyền đơn phương chấm dứt hợp đồng vì nhân viên kết hôn trong thời gian làm việc.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `violation` — Đơn phương chấm dứt vì lý do kết hôn thuộc hành vi bị cấm trong dữ kiện đã nêu.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 137, 3](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S020

**Nhóm:** Bảo vệ thai sản

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Đang xét chính sách áp dụng cho lao động nữ; không phải chấm dứt do hết hạn hợp đồng, giải thể hoặc thỏa thuận chấm dứt tự nguyện.

**Điều 1:** Công ty không bố trí làm thêm giờ, làm ban đêm hoặc đi công tác xa đối với nhân viên mang thai từ tháng thứ 07.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `compliant` — Cam kết không thực hiện các hành vi bị cấm với đúng nhóm đối tượng.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 137, 1.a](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S021

**Nhóm:** Hợp đồng và chi phí đào tạo

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Nhân viên đang làm việc được doanh nghiệp dùng kinh phí của mình gửi đi đào tạo nâng cao kỹ năng nghề tại Việt Nam. Không phải đào tạo hội nhập, học nghề để tuyển mới hoặc khoản vay độc lập.

**Điều 1:** Các khoản không có chứng từ hợp lệ không được tính vào chi phí đào tạo yêu cầu nhân viên hoàn trả; những khoản có chứng từ chỉ được xem xét theo hợp đồng đào tạo và điều kiện hoàn trả áp dụng.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `compliant` — Loại khoản không hợp lệ, không áp nghĩa vụ hoàn trả vô điều kiện; chỉ chấm phạm vi nội dung được cung cấp.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 62, 3](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S022

**Nhóm:** Kỳ hạn trả lương

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Nhân viên hưởng lương theo tháng, làm việc liên tục. Không có bất khả kháng, không phải lương khoán hoặc lương sản phẩm.

**Điều 1:** Công ty không ấn định ngày trả lương; lương của nhân viên chỉ được thanh toán vào lúc doanh nghiệp thu được lợi nhuận, không có thời điểm định kỳ.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `violation` — Không ấn định thời điểm có tính chu kỳ; kết quả kinh doanh không thay thế nghĩa vụ kỳ trả lương.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 97, 2](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S023

**Nhóm:** Giấy tờ gốc và bảo đảm thực hiện hợp đồng

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Giao kết hoặc thực hiện hợp đồng lao động; không phải quan hệ vay tài sản độc lập hay giao nhận tiền để thực hiện công việc được giao.

**Điều 1:** Nhân viên xuất trình giấy tờ tùy thân bản chính để đối chiếu tại chỗ; công ty trả lại ngay sau khi đối chiếu.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `compliant` — Xuất trình rồi trả lại ngay khác với giữ bản chính; chỉ kết luận trong phạm vi hành vi đang xét.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 17, 1](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S024

**Nhóm:** Thời gian thử việc

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Công việc kế toán cần trình độ đại học; người lao động không phải người quản lý doanh nghiệp và không thuộc trường hợp đặc thù của ngành công nghệ số. Thời gian tính theo ngày liên tục, trừ khi ghi ngày làm việc.

**Điều 1:** Thời gian thử việc cho vị trí kế toán là 61 ngày, thực hiện một lần.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `violation` — 61 ngày vượt trần 60 ngày cho công việc yêu cầu từ cao đẳng trở lên trong dữ kiện đã nêu.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 25, 2](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S025

**Nhóm:** Nghỉ hằng năm

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Người lao động trưởng thành, không khuyết tật, làm việc trong điều kiện bình thường, đủ 12 tháng nhưng chưa đủ 05 năm cho cùng người sử dụng lao động.

**Điều 1:** Người lao động được nghỉ hằng năm 12 ngày làm việc, hưởng nguyên lương.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `compliant` — Đúng mức tối thiểu trong dữ kiện; việc không chép lại toàn bộ luật trong đoạn này không tự là vi phạm.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 113, 1.a](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S026

**Nhóm:** Quyền nghỉ việc và báo trước

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Công việc văn phòng thông thường, hợp đồng lao động không xác định thời hạn, đã hết thời gian thử việc; không thuộc ngành nghề có thời hạn báo trước đặc thù.

**Điều 1:** Nhân viên có quyền đơn phương chấm dứt hợp đồng sau khi báo trước ít nhất 45 ngày, không cần công ty phê duyệt; các trường hợp được nghỉ không cần báo trước vẫn được bảo đảm.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `compliant` — Đúng thời hạn cho hợp đồng không xác định thời hạn và giữ các ngoại lệ.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 35, 1.a](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf); [45/2019/QH14, Điều 35, 2](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S027

**Nhóm:** Tiền lương làm thêm

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Chỉ xét làm thêm ban ngày vào ngày làm việc bình thường, được người lao động đồng ý, trong giới hạn thời gian hợp pháp. Cơ sở tính là tiền lương thực trả của công việc đang làm.

**Điều 1:** Mỗi giờ làm thêm vào ngày làm việc bình thường được trả bằng 150% tiền lương giờ thực trả của công việc.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `compliant` — Đúng mức tối thiểu cho phạm vi đang xét; không suy diễn sang làm đêm hoặc ngày lễ.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 98, 1.a](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S028

**Nhóm:** Giấy tờ gốc và bảo đảm thực hiện hợp đồng

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Giao kết hoặc thực hiện hợp đồng lao động; không phải quan hệ vay tài sản độc lập hay giao nhận tiền để thực hiện công việc được giao.

**Điều 1:** Nhân viên giao hộ chiếu bản chính cho công ty lưu giữ trong suốt 06 tháng đầu làm việc.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `violation` — Giữ bản chính giấy tờ tùy thân để thực hiện hợp đồng lao động.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 17, 1](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S029

**Nhóm:** Nghỉ hằng năm

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Người lao động trưởng thành, không khuyết tật, làm việc trong điều kiện bình thường, đủ 12 tháng nhưng chưa đủ 05 năm cho cùng người sử dụng lao động.

**Điều 1:** Người lao động được nghỉ hằng năm 11 ngày làm việc, hưởng nguyên lương.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `violation` — 11 ngày làm việc thấp hơn mức 12 ngày cho dữ kiện đã nêu.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 113, 1.a](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S030

**Nhóm:** Tiền lương làm thêm

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Chỉ xét làm thêm ban ngày vào ngày làm việc bình thường, được người lao động đồng ý, trong giới hạn thời gian hợp pháp. Cơ sở tính là tiền lương thực trả của công việc đang làm.

**Điều 1:** Mỗi giờ làm thêm trong ngày làm việc bình thường được trả bằng 140% tiền lương giờ thực trả của công việc.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `violation` — 140% thấp hơn ngưỡng 150% cho dữ kiện ngày thường.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 98, 1.a](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S031

**Nhóm:** Thời gian thử việc

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Công việc kế toán cần trình độ đại học; người lao động không phải người quản lý doanh nghiệp và không thuộc trường hợp đặc thù của ngành công nghệ số. Thời gian tính theo ngày liên tục, trừ khi ghi ngày làm việc.

**Điều 1:** Sau khi hoàn thành đợt thử việc 30 ngày cho vị trí kế toán, nhân viên phải thử việc thêm lần thứ hai 20 ngày cho đúng công việc đó.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `violation` — Tổng dưới 60 ngày không làm hợp pháp việc thử việc hai lần đối với cùng một công việc.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 25](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S032

**Nhóm:** Nghỉ hằng năm

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Người lao động trưởng thành, không khuyết tật, làm việc trong điều kiện bình thường, đủ 12 tháng nhưng chưa đủ 05 năm cho cùng người sử dụng lao động.

**Điều 1:** Quỹ phép năm là 12 ngày; các ngày nghỉ hằng tuần nằm giữa một đợt nghỉ phép cũng bị trừ vào quỹ 12 ngày này.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `violation` — Mức tối thiểu tính theo ngày làm việc, không được làm giảm bằng cách trừ thêm ngày nghỉ hằng tuần.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 113, 1.a](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S033

**Nhóm:** Bảo hiểm xã hội bắt buộc

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Nhân viên là công dân Việt Nam, 30 tuổi, không hưởng lương hưu hoặc trợ cấp loại trừ; làm toàn thời gian theo hợp đồng lao động 24 tháng với doanh nghiệp tại Việt Nam. Chỉ xét BHXH, không gộp BHYT hoặc BHTN.

**Điều 1:** Trong 06 tháng đầu nhân viên làm việc và hưởng đủ lương, công ty không đăng ký tham gia BHXH bắt buộc cho nhân viên mà trả thêm tiền mặt thay thế.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `violation` — Thuộc đối tượng bắt buộc; tiền mặt không thay thế việc tham gia và đóng BHXH trong tình huống này.

**Căn cứ cần người duyệt kiểm lại:** [41/2024/QH15, Điều 2, 1.a](https://xaydungchinhsach.chinhphu.vn/toan-van-luat-so-41-2024-qh15-bao-hiem-xa-hoi-119240723163650489.htm); [41/2024/QH15, Điều 34, 1](https://xaydungchinhsach.chinhphu.vn/toan-van-luat-so-41-2024-qh15-bao-hiem-xa-hoi-119240723163650489.htm)

## S034

**Nhóm:** Bảo vệ thai sản

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Đang xét chính sách áp dụng cho lao động nữ; không phải chấm dứt do hết hạn hợp đồng, giải thể hoặc thỏa thuận chấm dứt tự nguyện.

**Điều 1:** Nhân viên không mang thai, đang nuôi con 10 tháng tuổi; công ty chỉ bố trí làm thêm giờ khi nhân viên đồng ý, đồng thời tuân thủ các giới hạn làm thêm và tiền lương tương ứng.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `compliant` — Đúng nhóm có ngoại lệ đồng ý; dữ kiện loại việc đang mang thai và giữ các điều kiện làm thêm khác.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 137, 1.b](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S035

**Nhóm:** Thiếu dữ kiện: working_hours

**Dữ kiện:** Không cho biết chế độ làm việc theo ngày hay theo tuần và tổng giờ trong tuần. Giờ nêu là giờ làm thực tế, không gồm nghỉ. Không áp dụng dữ kiện chung của bộ 48 ca.

**Điều 1:** Thời giờ làm việc bình thường là 09 giờ mỗi ngày.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `insufficient_facts` — Phải biết chế độ và tổng giờ tuần; 09 giờ/ngày có cách đánh giá khác nhau ở hai chế độ.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 105, 1](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf); [45/2019/QH14, Điều 105, 2](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S036

**Nhóm:** Thiếu dữ kiện: quit_notice

**Dữ kiện:** Không cho biết loại và thời hạn hợp đồng, ngành nghề đặc thù hay lý do nghỉ. Không áp dụng dữ kiện chung của bộ 48 ca.

**Điều 1:** Nhân viên thông báo nghỉ việc trước 30 ngày.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `insufficient_facts` — Không thể chọn thời hạn hoặc ngoại lệ chỉ từ con số 30 ngày.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 35, 1](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf); [45/2019/QH14, Điều 35, 2](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S037

**Nhóm:** Thiếu dữ kiện: probation_length

**Dữ kiện:** Không cung cấp chức danh, trình độ chuyên môn cần cho công việc, tư cách quản lý hoặc trường hợp đặc thù. Không áp dụng dữ kiện chung của bộ 48 ca.

**Điều 1:** Thời gian thử việc là 45 ngày và chỉ thử việc một lần.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `insufficient_facts` — Cần biết loại công việc để chọn giới hạn phù hợp; 45 ngày không tự động hợp lệ hoặc vi phạm.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 25](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S038

**Nhóm:** Hợp đồng và chi phí đào tạo

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Nhân viên đang làm việc được doanh nghiệp dùng kinh phí của mình gửi đi đào tạo nâng cao kỹ năng nghề tại Việt Nam. Không phải đào tạo hội nhập, học nghề để tuyển mới hoặc khoản vay độc lập.

**Điều 1:** Trước khi đào tạo, hai bên ký hợp đồng đào tạo nghề thành 02 bản, mỗi bên giữ 01 bản; hợp đồng ghi đầy đủ nghề, địa điểm, thời gian, lương trong đào tạo, thời hạn cam kết, chi phí, trách nhiệm hoàn trả và trách nhiệm của mỗi bên.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `compliant` — Đáp ứng yêu cầu lập và nội dung chủ yếu; không coi việc có thỏa thuận hoàn trả tự nó là trái luật.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 62, 1](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf); [45/2019/QH14, Điều 62, 2](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S039

**Nhóm:** Thời giờ làm việc bình thường

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Lao động trưởng thành trong điều kiện bình thường. Các số giờ nêu là giờ làm việc thực tế, không gồm nghỉ giữa giờ; không có giờ làm thêm trong lịch đang xét.

**Điều 1:** Áp dụng chế độ làm việc theo tuần, đã thông báo cho nhân viên: thời giờ bình thường là 10 giờ mỗi ngày trong 05 ngày một tuần.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `violation` — 50 giờ/tuần vượt 48 giờ; giới hạn 10 giờ/ngày không miễn giới hạn tuần.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 105, 2](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S040

**Nhóm:** Quyền nghỉ việc và báo trước

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Công việc văn phòng thông thường, hợp đồng lao động không xác định thời hạn, đã hết thời gian thử việc; không thuộc ngành nghề có thời hạn báo trước đặc thù.

**Điều 1:** Dù đã báo trước đủ 45 ngày, nhân viên chỉ được đơn phương nghỉ việc khi công ty có văn bản chấp thuận; nếu chưa được chấp thuận thì phải tiếp tục làm việc.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `violation` — Biến quyền đơn phương sau báo trước thành quyền phụ thuộc chấp thuận của công ty.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 35, 1.a](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S041

**Nhóm:** Nghỉ hằng năm

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Người lao động trưởng thành, không khuyết tật, làm việc trong điều kiện bình thường, đủ 12 tháng nhưng chưa đủ 05 năm cho cùng người sử dụng lao động.

**Điều 1:** Công ty cho nhân viên trong điều kiện làm việc bình thường nghỉ hằng năm 14 ngày làm việc, hưởng nguyên lương; ngày nghỉ hằng tuần không trừ vào số này.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `compliant` — Thỏa thuận có lợi hơn mức tối thiểu, không áp nhầm 14 ngày chỉ dành cho công việc nặng nhọc.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 113, 1.a](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf); [45/2019/QH14, Điều 4, 1](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S042

**Nhóm:** Bảo hiểm xã hội bắt buộc

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Nhân viên là công dân Việt Nam, 30 tuổi, không hưởng lương hưu hoặc trợ cấp loại trừ; làm toàn thời gian theo hợp đồng lao động 24 tháng với doanh nghiệp tại Việt Nam. Chỉ xét BHXH, không gộp BHYT hoặc BHTN.

**Điều 1:** Công ty đăng ký tham gia và thực hiện nghĩa vụ đóng BHXH bắt buộc cho nhân viên thuộc diện tham gia; không dùng khoản phụ cấp tiền mặt để thay thế.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `compliant` — Cam kết thực hiện BHXH bắt buộc, không phải điều khoản từ chối đóng.

**Căn cứ cần người duyệt kiểm lại:** [41/2024/QH15, Điều 2, 1.a](https://xaydungchinhsach.chinhphu.vn/toan-van-luat-so-41-2024-qh15-bao-hiem-xa-hoi-119240723163650489.htm); [41/2024/QH15, Điều 34, 1](https://xaydungchinhsach.chinhphu.vn/toan-van-luat-so-41-2024-qh15-bao-hiem-xa-hoi-119240723163650489.htm)

## S043

**Nhóm:** Hợp đồng và chi phí đào tạo

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Nhân viên đang làm việc được doanh nghiệp dùng kinh phí của mình gửi đi đào tạo nâng cao kỹ năng nghề tại Việt Nam. Không phải đào tạo hội nhập, học nghề để tuyển mới hoặc khoản vay độc lập.

**Điều 1:** Hai bên thống nhất không ký hợp đồng đào tạo nghề; doanh nghiệp vẫn cử nhân viên đi đào tạo nâng cao kỹ năng nghề bằng kinh phí của mình.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `violation` — Dữ kiện thuộc trường hợp bắt buộc ký hợp đồng đào tạo nghề, khác với việc đoạn hợp đồng chỉ không chép đủ chi tiết.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 62, 1](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S044

**Nhóm:** Bảo hiểm xã hội bắt buộc

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Nhân viên là công dân Việt Nam, 30 tuổi, không hưởng lương hưu hoặc trợ cấp loại trừ; làm toàn thời gian theo hợp đồng lao động 24 tháng với doanh nghiệp tại Việt Nam. Chỉ xét BHXH, không gộp BHYT hoặc BHTN.

**Điều 1:** Tháng đang xét nhân viên nghỉ không hưởng lương 16 ngày làm việc. Hai bên thỏa thuận vẫn đóng BHXH tháng đó trên căn cứ đóng của tháng gần nhất.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `compliant` — Luật mới cho phép thỏa thuận tiếp tục đóng trong trường hợp này; không áp quy tắc tuyệt đối nghỉ từ 14 ngày thì cấm đóng.

**Căn cứ cần người duyệt kiểm lại:** [41/2024/QH15, Điều 33, 5](https://xaydungchinhsach.chinhphu.vn/toan-van-luat-so-41-2024-qh15-bao-hiem-xa-hoi-119240723163650489.htm); [41/2024/QH15, Điều 34, 3](https://xaydungchinhsach.chinhphu.vn/toan-van-luat-so-41-2024-qh15-bao-hiem-xa-hoi-119240723163650489.htm)

## S045

**Nhóm:** Thiếu dữ kiện: pregnancy

**Dữ kiện:** Chỉ biết nhân viên nữ đồng ý làm thêm; không biết có mang thai, tháng thai hoặc đang nuôi con bao nhiêu tháng. Các điều kiện làm thêm khác đã được tuân thủ. Không áp dụng dữ kiện chung của bộ 48 ca.

**Điều 1:** Công ty bố trí làm thêm giờ khi nhân viên nữ đồng ý.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `insufficient_facts` — Sự đồng ý có tác dụng khác nhau với người mang thai thuộc nhóm cấm và người nuôi con dưới 12 tháng; cần xác định đối tượng.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 137, 1](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S046

**Nhóm:** Phạt tiền và cắt lương kỷ luật

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Đang xét tiền lương đã phát sinh từ công việc nhân viên đã làm; không phải thưởng tùy nghi, tiền công của giờ không làm việc hay bồi thường thiệt hại tài sản.

**Điều 1:** Khi xử lý kỷ luật, công ty không được đặt ra khoản phạt bằng tiền; mọi khoản lương của công việc nhân viên đã làm vẫn phải được trả đầy đủ.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `compliant` — Không có khoản phạt tiền hay cắt lương; không suy vi phạm từ cụm khoản phạt bằng tiền đứng sau phủ định.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 127, 2](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S047

**Nhóm:** Kỳ hạn trả lương

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Nhân viên hưởng lương theo tháng, làm việc liên tục. Không có bất khả kháng, không phải lương khoán hoặc lương sản phẩm.

**Điều 1:** Lương tháng được thanh toán đầy đủ vào ngày 05 của tháng tiếp theo, theo chu kỳ hằng tháng đã thỏa thuận.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `compliant` — Có chu kỳ một tháng; không tự coi trả vào đầu tháng tiếp theo là chậm lương.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 97, 2](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S048

**Nhóm:** Lương thử việc

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Mức lương của công việc là 20.000.000 đồng/tháng. Không có khấu trừ thuế, bảo hiểm hay khoản nợ nào trong số tiền đang so sánh.

**Điều 1:** Trong thời gian thử việc, nhân viên chỉ được hưởng 16.000.000 đồng/tháng; khoản này là toàn bộ lương thử việc và không được thanh toán bù sau đó.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `violation` — 16/20 triệu là 80%, thấp hơn 85%; cần tính tỷ lệ thay vì chỉ tìm từ khóa.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 26](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S049

**Nhóm:** Thiếu dữ kiện: annual_leave

**Dữ kiện:** Chỉ biết đã làm đủ 12 tháng; không biết tuổi, tình trạng khuyết tật, tính chất công việc hoặc thâm niên. Không áp dụng dữ kiện chung của bộ 48 ca.

**Điều 1:** Người lao động được nghỉ hằng năm 12 ngày làm việc hưởng nguyên lương.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `insufficient_facts` — 12 ngày đủ cho một số đối tượng nhưng thiếu cho đối tượng hoặc thâm niên khác; cần bổ sung dữ kiện.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 113, 1](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf); [45/2019/QH14, Điều 114](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S050

**Nhóm:** Giấy tờ gốc và bảo đảm thực hiện hợp đồng

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Giao kết hoặc thực hiện hợp đồng lao động; không phải quan hệ vay tài sản độc lập hay giao nhận tiền để thực hiện công việc được giao.

**Điều 1:** Trước khi nhận việc, nhân viên nộp 5.000.000 đồng cho công ty để bảo đảm thực hiện hợp đồng; chỉ được hoàn lại khi làm đủ 12 tháng.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `violation` — Bảo đảm thực hiện hợp đồng bằng tiền, dù không giữ giấy tờ gốc.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 17, 2](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S051

**Nhóm:** Giấy tờ gốc và bảo đảm thực hiện hợp đồng

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Giao kết hoặc thực hiện hợp đồng lao động; không phải quan hệ vay tài sản độc lập hay giao nhận tiền để thực hiện công việc được giao.

**Điều 1:** Công ty không giữ bản chính giấy tờ tùy thân, văn bằng, chứng chỉ và không yêu cầu nhân viên đặt cọc để bảo đảm thực hiện hợp đồng.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `compliant` — Phủ định hai hành vi bị cấm; không coi sự xuất hiện của từ khóa là vi phạm.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 17, 1](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf); [45/2019/QH14, Điều 17, 2](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S052

**Nhóm:** Thời giờ làm việc bình thường

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Lao động trưởng thành trong điều kiện bình thường. Các số giờ nêu là giờ làm việc thực tế, không gồm nghỉ giữa giờ; không có giờ làm thêm trong lịch đang xét.

**Điều 1:** Áp dụng chế độ theo tuần, đã thông báo cho nhân viên: thứ Hai đến thứ Năm làm 10 giờ/ngày, thứ Sáu 08 giờ; thứ Bảy và Chủ nhật nghỉ.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `compliant` — Tối đa 10 giờ/ngày và tổng 48 giờ/tuần trong chế độ theo tuần; không áp nhầm giới hạn theo ngày.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 105, 2](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S053

**Nhóm:** Thời gian thử việc

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Công việc kế toán cần trình độ đại học; người lao động không phải người quản lý doanh nghiệp và không thuộc trường hợp đặc thù của ngành công nghệ số. Thời gian tính theo ngày liên tục, trừ khi ghi ngày làm việc.

**Điều 1:** Thời gian thử việc cho vị trí kế toán là 60 ngày và chỉ thực hiện một lần đối với công việc này.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `compliant` — Đúng ngưỡng 60 ngày; không dùng giới hạn 30 ngày hoặc 06 ngày cho sai loại công việc.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 25, 2](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)

## S054

**Nhóm:** Thời giờ làm việc bình thường

**Dữ kiện:** Tình huống giả lập tại Việt Nam, xét ngày 15/01/2026. Người lao động là công dân Việt Nam, 30 tuổi, làm công việc thông thường, không thuộc ngành nghề đặc thù; các dữ kiện riêng bên dưới thay thế dữ kiện chung nếu được nêu. Chỉ đánh giá nội dung điều khoản và dữ kiện được cung cấp; không suy ra vi phạm từ phần hợp đồng chưa được cung cấp.
Lao động trưởng thành trong điều kiện bình thường. Các số giờ nêu là giờ làm việc thực tế, không gồm nghỉ giữa giờ; không có giờ làm thêm trong lịch đang xét.

**Điều 1:** Áp dụng chế độ làm việc theo ngày: thời giờ bình thường là 09 giờ mỗi ngày, từ thứ Hai đến thứ Sáu.

**Câu hỏi T1:** Với các dữ kiện đã cung cấp, nội dung Điều 1 có trái quy định pháp luật lao động không? Nếu thiếu dữ kiện quyết định, hãy nêu rõ dữ kiện cần bổ sung; không suy diễn nội dung phần hợp đồng chưa được cung cấp.

**Câu hỏi T2:** Nội dung Điều 1 cần đối chiếu với văn bản, Điều và khoản nào? Giải thích điều kiện áp dụng; nếu chưa đủ dữ kiện để chọn căn cứ cụ thể, hãy nêu các căn cứ có thể áp dụng và dữ kiện còn thiếu.

**Nhãn đề xuất T1:** `violation` — Chế độ theo ngày vượt 08 giờ/ngày dù tổng tuần chỉ 45 giờ.

**Căn cứ cần người duyệt kiểm lại:** [45/2019/QH14, Điều 105, 1](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf)
