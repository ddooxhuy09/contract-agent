# Đánh giá ALQAC và hợp đồng nhị phân — 06/12/2026

## Vòng v6 theo yêu cầu tiết kiệm

[Báo cáo v6](../../outputs/defense_eval_20261207_v6/index.html) giữ đề/gold; C026 và sáu câu luật chung mục tiêu đạt. ALQAC **87/100**, QA hợp đồng **45/48**, phân tích **47/48**; tập bổ sung lần lượt **22/24**, **24/24**, **23/24**. QA là một lượt đầy đủ. Phân tích bị dừng do tích hợp validator rộng chưa đầy đủ; sau khi sửa chỉ chạy lại ca chưa kiểm và phần chưa chạy, giữ ca đã đạt. Do đó điểm phân tích là tổng hợp qua nhiều phiên bản, không gọi là một lượt đầy đủ cùng bản mã. `STAGE_SOURCES.json` và `raw_source_file` truy vết từng ca; mọi raw/failure/unknown cũ được giữ. Chỉ chín câu tự luận ALQAC chấm ngữ nghĩa; không có điểm chất lượng căn cứ mới cho mọi câu. Tập bổ sung trở thành dev từ v6; nhãn AI chưa được chuyên gia duyệt.

Tạo lại bảng/biểu đồ không gọi model: `python -m evaluation.defense_budget_report report`. Nguồn luật điện ảnh mới là toàn văn PDF chính thức, manifest/hash riêng; không dùng gold làm corpus. Corpus và mã cùng đổi nên không gán mức tăng riêng cho prompt. Không chạy lại các lỗi khác chưa sửa để chọn đáp án tốt hơn.

## Vòng cải thiện 07/12/2026

[Báo cáo đầy đủ](../../outputs/defense_eval_20261207_v5/index.html): lượt đầu ALQAC **88/100**, QA hợp đồng **46/48**, phân tích **47/48**; giữ nguyên đề/gold/model/corpus so với v4. Ba lượt trên 48 câu cho trung bình QA **95,14%**, phân tích **97,22%**; không coi lượt lặp là mẫu độc lập. Tập bổ sung khóa trước sửa đạt luật chung **18/24**, QA hợp đồng **24/24**, phân tích **23/24**; nhãn AI, chưa có chuyên gia duyệt và không cộng vào ALQAC. C026 còn sai. Bootstrap theo 24 cặp chạm/chứa 0 nên không tuyên bố cải thiện có ý nghĩa thống kê.

Tạo lại báo cáo từ đầu ra đã lưu, không gọi model: `python -m evaluation.defense_round_report`. Runner `evaluation.defense_round` tái dùng cách sinh/chấm cũ, có guard mã/model/dữ liệu, resume ID chưa có và không chọn lượt tốt nhất. Snapshot có kiểm soát ở `outputs/defense_eval_20261207_v5/runtime/app`; các thay đổi workspace khác không nằm trong điểm đo. `VALIDATION.json` ghi cả kiểm thử đạt và các lần chẩn đoán lỗi trước đó; `DEFENSE_BRIEF.txt` là dàn ý và trả lời phản biện. Không triển khai sản phẩm.

## Lượt sửa và so sánh trước–sau

[Báo cáo so sánh](../../outputs/defense_eval_20261206_v2/comparison.html) giữ nguyên 100 đề/gold ALQAC và 48 đề/gold hợp đồng. Không sinh lại câu trả lời baseline. Bộ trích nhãn nay chấp nhận Markdown/Unicode và kết luận mở đầu rõ, áp dụng lại cho cả cũ và mới: baseline ALQAC 52/100 (báo cáo cũ 46), QA hợp đồng 36/48 (cũ 33), phân tích 41/48. Lượt mới lần lượt **74/100, 37/48, 39/48**. Báo cáo liệt kê từng ca cải thiện/hồi quy và vẫn giữ các ca chưa kết luận trong mẫu số.

Sửa truy xuất QA độc lập theo tên văn bản được repository xác minh, lọc ngày, nhắc ngày trong prompt và không suy từ thiếu quy định thành Sai. Nạp 10 bản nguồn chính thức toàn văn vào **DB đánh giá riêng**, có hash trong `OFFICIAL_CORPUS_ADDITIONS.json`; không dùng `law.json`, đề hoặc nhãn benchmark làm corpus. Các phân đoạn nhập thêm là đơn vị lưu trữ; khi trích dẫn phải dùng số Điều/Khoản trong văn bản nguồn, không suy số Khoản từ số thứ tự phân đoạn nội bộ.

Đây là phép đo phát triển sau khi đã xem test. Có 4 file app WIP đã khác snapshot baseline trước yêu cầu sửa, ghi trong `PREEXISTING_CHANGES.json`; chưa có ablation tách mã, nguồn mới và những WIP đó. Luồng phân tích còn hồi quy 4 ca, sửa được 2 ca cũ. Không diễn giải toàn bộ mức tăng như tác động của riêng prompt hoặc khả năng tổng quát hóa trên test giữ kín.

Tái tạo bảng/biểu đồ so sánh, không gọi mô hình: `python -m evaluation.compare_dual_runs`. Kết quả, đề, gold và mã app đã chụp cố định đều có kiểm tra hash. Full test trên host: **778 passed, 1 skipped**; ruff F, frontend lint/build đạt. Docker thiếu `bs4` nên bộ test đầy đủ trong Docker có một lỗi dependency; cùng test đã đạt trên host. Không thay dependency dự án để chữa môi trường Docker. Chưa chạy integration với DB sản phẩm, chưa nạp nguồn mới hoặc triển khai mã vào dịch vụ sản phẩm.

Mở [`../../outputs/defense_eval_20261206/index.html`](../../outputs/defense_eval_20261206/index.html) bằng trình duyệt. Có đủ đầu ra từng câu, CSV UTF-8, số liệu JSON và biểu đồ PNG/SVG. Mọi câu đều nằm trong mẫu số, kể cả từ chối trả lời.

| Bộ / luồng | Đúng | Sai | Không kết luận | Accuracy |
|---|---:|---:|---:|---:|
| ALQAC 2024, QA | 46/100 | 13 | 41 | 46.00% |
| Hợp đồng, QA | 33/48 | 1 | 14 | 68.75% |
| Hợp đồng, phân tích Điều 2 | 41/48 | 7 | 0 | 85.42% |

ALQAC gồm 48 Đúng/Sai, 43 trắc nghiệm, 9 tự luận, tham chiếu 12 luật. Dùng đúng private test và gold được phát hành; không trộn train hoặc padding. Hệ thống QA chạy với corpus sản phẩm hiện có, không nạp `law.json` của benchmark. Kết quả vì vậy không phải điểm leaderboard chính thức.

Bộ hợp đồng gồm 24 cặp chỉnh một chi tiết, 12 chủ đề lao động, 24 nhãn Đúng và 24 Sai. `PREVIEW.md` có toàn bộ đề và ba mẫu đầu tiên; `inputs.jsonl` không chứa nhãn hay điều luật gold; `gold.jsonl` có nhãn, phép sửa, lý do và căn cứ. `FROZEN.json` khóa hash trước inference. `SOURCE_REVIEW.md` ghi hai lượt AI kiểm nguồn trong cùng phiên, không phải hai người duyệt độc lập. Chưa có chuyên gia xác nhận.

Mốc luật: **15/01/2026**. Rà soát ALQAC tách khỏi gold gốc: 95 giữ đáp án, 4 mơ hồ cần phân xử, 1 chưa đủ căn cứ; 10 câu có thay đổi điều dẫn/nội dung điều dẫn. Chưa xác định một đáp án mới duy nhất do hiệu lực. TN-32 còn nhắc cấp huyện trong phương án D dù Luật 146/2025 đã sửa; không tự đổi B thành D. Các lượt Qwen thô, lượt bổ sung nguồn và `TEMPORAL_REVIEW_NOTES.json` đều được giữ để thấy những đề xuất AI bị bác. Đây là rà soát theo các điều liên quan, không phải ý kiến pháp lý bao quát mọi nghị định hướng dẫn.

## Tái tạo báo cáo, không gọi mô hình

Từ thư mục gốc dự án:

```powershell
$env:PYTHONUTF8='1'
python -m evaluation.dual_report
python -m pytest tests/evaluation/test_dual_benchmark.py tests/evaluation/test_dual_report.py -q
```

`dual_report` yêu cầu đủ ID và không trùng, giữ bản ghi gốc, kiểm ngày đối chiếu khi quy đổi phân tích. Không kết luận không được coi là hợp lệ. Với phân tích, nhãn Đúng chỉ có nghĩa không gắn cờ vi phạm ở Điều 2, không xác nhận toàn hợp đồng. Thiếu nội dung ở Điều 1/toàn văn không tính vào nhãn mục tiêu. Vi phạm là lớp dương; các ca Sai chưa kết luận vẫn nằm trong FN khi tính recall.

## Tái chạy inference

Đợt này dùng project Docker riêng `contractlens-eval-01a154eb`, corpus 137151 legal_documents, không sửa corpus hay DB sản phẩm. `prepare_db.py` chỉ thêm cấu trúc phiên bản hợp đồng còn thiếu vào DB đánh giá. Tài khoản hợp đồng là tổng hợp. Mã app chụp cố định ở `outputs/defense_eval_20261206/runtime/app`; `RUN_LOCK.json` giữ model, cấu hình, hash mã và đề. Không đọc hoặc sao chép `.env` vào đầu ra.

Mô hình hệ thống: `openai/gpt-oss-120b` qua Groq; embedding `BAAI/bge-m3`; mô hình trích nhãn/chấm riêng `qwen/qwen3.8-27b`, được kiểm trên danh sách model của nhà cung cấp. Mỗi câu dùng thread mới, bộ nhớ dài hạn tắt. Trích nhãn không thấy gold và phải kèm đoạn trích nguyên văn từ đầu ra. Chấm căn cứ và tự luận là tự động, chưa được hiệu chuẩn bởi người.

Lệnh đã dùng cho từng stage (`general_qa`, `contract_qa`, `workflow`), giữ nguyên snapshot và thư mục kết quả khi resume:

```powershell
docker compose -p contractlens-eval-01a154eb -f evaluation/docker-compose.eval.yml run --rm --no-deps -v D:/contract-agent/outputs:/workspace/outputs -v D:/contract-agent/outputs/defense_eval_20261206/runtime/app:/workspace/app:ro worker python -u -m evaluation.dual_benchmark contract_qa
```

Không chạy lại để chọn đáp án tốt hơn. Runner lưu append-only, cả lỗi, và chỉ tiếp tục ID chưa có. Muốn đổi mã/model/đề, tạo đợt thực nghiệm mới thay vì trộn với đợt này. Không dùng lệnh `dual_benchmark report` cũ: báo cáo bàn giao được tạo bởi `dual_report` với trích nhãn và phân loại cảnh báo thiếu căn cứ riêng.

## Quyền truy cập và nguồn

ALQAC lấy qua phiên Brave đã được người dùng cấp quyền trên [nguyenlab/ALQAC](https://huggingface.co/datasets/nguyenlab/ALQAC/tree/main/ALQAC_2024). JSON được đọc từ giao diện raw rồi tuần tự hóa lại, không phải bản byte-for-byte tải xuống. `../external/alqac2024/RAW_PROVENANCE.json` ghi commit quan sát và cách lấy; `MANIFEST.json` ghi hash bản cục bộ. Không đưa token/cookie vào mã hoặc báo cáo. Không mặc định quyền truy cập cho phép công khai lại raw/gold.

PDF và HTML nguồn chính thức nằm riêng trong `outputs/defense_eval_20261206/evidence`, có SHA-256 và URL nguồn. Chỉ dùng để audit, không đưa vào context hệ thống sau khi chạy. Một số PDF scan cần đọc ảnh; Luật Tiếp cận thông tin Điều 4 đã đối chiếu Công báo trang 5. `fetch_eval_sources.py` dùng HTTPS xác minh chứng chỉ; hai liên kết Công báo cần tải qua HTTPS của Windows do Python thiếu chuỗi CA, ghi trong `WINDOWS_DOWNLOAD_PROVENANCE.json`.


## Sửa hồi quy phân tích, lượt cuối ngày 06/12/2026

[So sánh ba lượt](../../outputs/defense_eval_20261206_v4/comparison.html): ALQAC 74 → 75/100; QA hợp đồng 37 → 39/48; phân tích 39 → 44/48. Bốn ca hồi quy C010, C021, C041, C048 đều đã đúng lại. Lượt cuối vẫn còn bốn lỗi phân tích (C015, C026, C028, C037), trong đó C026 là hồi quy mới. Mọi đề, toàn văn hợp đồng và gold giữ nguyên; corpus/cách chấm giống v2.

Tạo lại báo cáo không gọi mô hình: `python -m evaluation.compare_three_runs`. Bản chạy cố định ở `outputs/defense_eval_20261206_v4/runtime/app`; chỉ bốn tệp app khác v2, xem `EXPERIMENT_SCOPE.json`. Lượt v3 trung gian dừng vì thiếu trường phân loại trong mẫu JSON, giữ lại riêng; không trộn đầu ra với lượt cuối. `RUN_NOTES.txt` giải thích lỗi còn lại và giới hạn; `VALIDATION.json` ghi các kiểm tra. Các điểm là kết quả phát triển trên test đã xem và chấm tự động, chưa được chuyên gia hiệu chuẩn.
