# Protocol đánh giá trên hợp đồng lao động thật (đăng ký trước)

Phiên bản 1.0, ngày 02/12/2026. Tài liệu này được viết và commit **trước khi** thu thập hợp đồng, gán nhãn hay chạy hệ thống trên dữ liệu mới. Sau khi gắn tag `real-eval-protocol`, mọi thay đổi chỉ được ghi thêm vào mục 13 (Nhật ký sai lệch), kèm ngày và lý do; không sửa nội dung các mục khác.

Mục tiêu: trả lời câu hỏi hội đồng chắc chắn sẽ hỏi, "hệ thống làm việc thế nào trên hợp đồng thật?". Các bộ v1–v4 trước đây dùng hợp đồng do AI viết, nhãn do LLM tạo và kiểm, và tập test đã được dùng để sửa hệ thống (xem `KET_QUA_BO_TEST_V2.md`, `CAI_THIEN_V4_KET_QUA.md`). Protocol này không thay thế các kết quả đó; nó thêm một bộ dữ liệu thật, giữ kín, nhãn do người gán.

## 1. Câu hỏi đánh giá

| Mã | Câu hỏi | Bộ dữ liệu |
|---|---|---|
| RQ1 | Trên một hợp đồng thật, hệ thống đưa ra bao nhiêu cảnh báo sai? | A |
| RQ2 | Hệ thống phát hiện được bao nhiêu điều khoản thực sự có rủi ro, và hơn bộ luật cố định (`rule_only`) bao nhiêu? | A (chính), B (bổ sung recall) |
| RQ3 | Khi cảnh báo đúng, hệ thống có dẫn đúng Điều luật không? | A |
| RQ4 | Module truy xuất luật tìm đúng Điều luật đến đâu trên kho hiện tại? | C |

## 2. Ba bộ dữ liệu và vai trò

| Bộ | Nội dung | Nguồn nhãn | Vai trò | Đã dùng khi phát triển? |
|---|---|---|---|---|
| **A** | 15–30 hợp đồng lao động thật, đã ẩn danh | Tác giả gán, đối chiếu văn bản luật gốc | **Bộ chính**, giữ kín | Không |
| B | 147 câu từ 51 ca gốc của `contract_eval_v2` (hợp đồng tổng hợp, bơm lỗi) | Do cách tạo ca, hội đồng AI kiểm | Kiểm tra recall có kiểm soát trên 12 luật đỏ | Có: chỉ là regression |
| C | Phần test của bộ truy xuất Zalo AI 2021 (`legalqa-split-frozen`) | Dữ liệu bên ngoài | Đo truy xuất luật | Có: đã chạy test một lần (`legalqa-test-done`) |

Số chính trình bày với hội đồng lấy từ **phần test của Bộ A**. Kết quả của B và C luôn được báo cùng dòng chú thích "đã dùng khi phát triển" và không được gộp với A.

## 3. Bộ A: thu thập và xử lý dữ liệu

### 3.1 Tiêu chí nhận
- Hợp đồng lao động (hoặc hợp đồng có nội dung là quan hệ lao động theo Điều 13 BLLĐ 2019) thuộc pháp luật Việt Nam, bằng tiếng Việt.
- Bản đã ký hoặc bản mẫu doanh nghiệp đang dùng thật. Ghi loại nguồn của từng bản (`da_ky` / `mau_doanh_nghiep`) vào manifest.
- Ngày ký (hoặc ngày bắt đầu) từ 01/01/2021 trở đi, để BLLĐ 2019 là luật áp dụng.
- Người cung cấp đồng ý cho dùng bản đã ẩn danh trong đề tài. Ghi việc đồng ý vào `nguon_va_dong_y.md` (giữ cục bộ, không commit): người cung cấp, ngày, hình thức đồng ý. Không ghi thông tin cá nhân của người lao động trong hợp đồng.

### 3.2 Tiêu chí loại (chỉ những lý do sau)
- Không phải hợp đồng lao động: hợp đồng dịch vụ, cộng tác viên rõ ràng không có quan hệ lao động. Ghi số bản bị loại và lý do.
- Bản trùng: hai hợp đồng cùng một mẫu doanh nghiệp, chỉ khác thông tin cá nhân. Chỉ giữ một bản.
- Không đọc được cả bằng mắt người (mờ, thiếu trang).

Bản scan mà OCR của hệ thống đọc kém **không bị loại**: tính là lỗi của hệ thống (mục 7.3).

### 3.3 Ẩn danh
1. Bản gốc để ở `data/real_contracts_raw/` (thư mục `data/` đã nằm trong `.gitignore`). Không đưa bản gốc vào bất kỳ API nào.
2. Tác giả ẩn danh thủ công thành `.docx` hoặc `.txt`: tên người, CCCD/CMND, ngày sinh (giữ năm sinh), số điện thoại, email, số tài khoản, địa chỉ chi tiết (giữ quận/huyện và tỉnh vì liên quan vùng lương tối thiểu), chữ ký. **Giữ** tên doanh nghiệp nếu người cung cấp đồng ý, nếu không thì thay bằng `[CONG_TY]`; giữ mức lương, ngày tháng (trừ ngày sinh), tỷ lệ phần trăm, chức danh.
3. Chạy kiểm tra tự động bằng `app/core/masking.py` trên bản đã ẩn danh. Mọi giá trị nó còn tìm thấy phải được xử lý trước khi đi tiếp. `masking.py` chỉ dùng regex nên không bắt được tên đứng một mình: bước thủ công ở trên là bắt buộc.
4. Bản đã ẩn danh để ở `data/real_contracts/`, đặt tên trung tính `RC01`, `RC02`, ... theo thứ tự nhận. Tên file gốc không được lưu.
5. Chỉ commit: manifest (mã, SHA-256 bản ẩn danh, loại nguồn, ngành, năm ký), nhãn theo `unit_id` và kết quả. Không commit nội dung hợp đồng, trừ khi người cung cấp đồng ý công khai. Hội đồng có thể xem bản ẩn danh trực tiếp nếu yêu cầu.

### 3.4 Quy mô
Tối thiểu 15 hợp đồng, mục tiêu 20–30. Nếu đến hạn thu thập (ngày ghi ở mục 13) chưa đủ 15 bản, vẫn chạy với số đã có và ghi rõ trong báo cáo; không ghép thêm hợp đồng tổng hợp vào Bộ A.

## 4. Đơn vị đánh giá và nhãn

### 4.1 Đơn vị
- Một đơn vị là **một Điều** (hoặc mục đánh số tương đương) của hợp đồng, do `chunk_by_clause` tách, như `evaluation/gold/prepare_units.py` đang làm. Gán nhãn **toàn bộ** Điều đủ dài của mỗi hợp đồng, không lấy mẫu: chạy với `--per-contract 999`.
- Trước khi gán nhãn, tác giả so cách tách của hệ thống với hợp đồng gốc và ghi vào manifest: số Điều theo người đọc, số Điều hệ thống tách được, các Điều bị gộp hoặc bị mất. Không sửa cách tách để khớp; sai lệch này là một kết quả (mục 7.3).
- Hợp đồng không đánh số theo "Điều" (dùng "1.", "I.", "Mục"): giữ nguyên, ghi nhận như trên.

### 4.2 Nhãn của mỗi đơn vị
| Cột | Giá trị |
|---|---|
| `co_rui_ro` | `1` nếu Điều có ít nhất một nội dung trái pháp luật lao động, hoặc bất lợi cho người lao động hơn mức luật cho phép, **tính theo luật có hiệu lực tại ngày ký**. `0` nếu không. Điều khoản chỉ "nên viết rõ hơn" gán `0` và ghi chú. |
| `nhom` | Nếu `1`: mã luật đỏ (12 mã của `contract_eval_v2`) hoặc `khac`. |
| `can_cu` | Điều, khoản luật làm căn cứ, kèm **link văn bản gốc** đã mở (vanban.chinhphu.vn, thuvienphapluat.vn hoặc bản hợp nhất của Văn phòng Quốc hội). Bắt buộc khi `co_rui_ro = 1`. |
| `chac_chan` | `cao` / `thap`. `thap` khi việc gán nhãn phụ thuộc diễn giải hoặc dữ kiện ngoài hợp đồng. |
| `ghi_chu` | Lý do, đặc biệt với `thap`. |

Tác giả dùng chung hướng dẫn `evaluation/gold/HUONG_DAN_GAN_NHAN.md` cho định nghĩa từng luật đỏ, trừ phần hai người gán.

### 4.3 Quy tắc gán nhãn
1. **Gán nhãn trước khi chạy hệ thống** trên hợp đồng đó, không xem nhãn nháp của AI, không hỏi LLM về điều khoản cụ thể. Được tra văn bản luật và tài liệu pháp lý thứ cấp.
2. Ghi thời gian bắt đầu, kết thúc từng hợp đồng vào `ghi_chep_gan_nhan.md`.
3. Không có `unclear`: luôn gán `0` hoặc `1`, dùng `chac_chan = thap` khi không chắc.

## 5. Độ tin cậy nhãn khi chỉ có một người gán

Đề tài không có luật sư hay người gán thứ hai. Để hội đồng đánh giá được nhãn, protocol dùng bốn biện pháp:

1. **Gán lại sau thời gian chờ (test–retest).** Sau khi gán xong toàn bộ, chọn ngẫu nhiên 20% đơn vị (tối thiểu 40) bằng seed `20261202`, phân tầng theo nhãn lần 1. Tác giả gán lại sau **ít nhất 7 ngày**, không xem nhãn cũ. Báo Cohen kappa và tỷ lệ đồng ý giữa hai lần.
2. **Ngưỡng.** Kappa ≥ 0,6 thì giữ nhãn lần 1. Kappa < 0,6 thì tác giả đọc lại luật cho các đơn vị lệch, chốt nhãn và ghi từng thay đổi; vẫn hoàn tất **trước khi** chạy hệ thống trên phần test. Kappa được báo dù cao hay thấp.
3. **Căn cứ kiểm được.** Mỗi nhãn `1` có link văn bản gốc, nên hội đồng tự kiểm được bất kỳ dòng nào.
4. **Phân tích độ nhạy.** Mọi chỉ số chính được báo hai lần: trên toàn bộ đơn vị và chỉ trên đơn vị `chac_chan = cao`.

Hội đồng AI 3 phòng (như v1/v2) **không** được dùng làm nhãn gold. Có thể chạy sau khi đóng băng như một phân tích phụ về độ đồng thuận, báo riêng.

## 6. Trình tự và các mốc đóng băng

| Bước | Việc | Mốc |
|---|---|---|
| 1 | Commit protocol này | tag `real-eval-protocol` |
| 2 | Thu thập, xin đồng ý, ẩn danh, kiểm bằng `masking.py`, ghi manifest có SHA-256 | |
| 3 | Chia tập theo hợp đồng bằng seed `20261202`: dev = 20% số hợp đồng (tối thiểu 3), còn lại là test | commit `split.json` |
| 4 | Gán nhãn toàn bộ đơn vị (dev trước, test sau) | |
| 5 | Gán lại 20% sau ≥ 7 ngày, tính kappa, chốt nhãn | tag `real-eval-labels-frozen` (hash file nhãn) |
| 6 | Chạy hệ thống trên **dev**, chỉ để sửa lỗi kỹ thuật (đọc file, tách Điều, timeout). Không chỉnh prompt hay luật theo nhãn dev rồi báo kết quả dev như kết quả chính | |
| 7 | Đóng băng hệ thống: commit code, dump DB (SHA-256), model LLM và embedding, cấu hình | tag `real-eval-system` |
| 8 | Chạy test **một lần** mỗi cấu hình; ghi file khóa | `test.lock` |
| 9 | Chạy lại Bộ B và Bộ C trên cùng hệ thống ở bước 7 | |
| 10 | Chấm điểm, viết báo cáo theo mục 10 | |

Nếu bước 8 bị gián đoạn (hết quota, lỗi mạng), chỉ được chạy tiếp các hợp đồng chưa có kết quả, với cùng code và DB. Không chạy lại hợp đồng đã có kết quả.

## 7. Hệ thống được đo

### 7.1 Cấu hình so sánh
| Cấu hình | Mô tả | Lệnh hiện có |
|---|---|---|
| `rule_only` | Chỉ bộ luật đỏ cố định và kiểm căn cứ phần mở đầu, không LLM | `evaluation/run_eval.py --config rule_only` |
| `full` | Toàn bộ workflow phân tích hợp đồng: tách Điều, GraphRAG, LLM đánh giá từng Điều | `evaluation/run_eval.py --config full` |

Cả hai chạy trên cùng snapshot DB và cùng commit. LLM sinh và embedding giữ như cấu hình đang đánh giá (Groq `openai/gpt-oss-120b`, BGE-M3); nếu phải đổi model trước bước 7, ghi vào mục 13.

### 7.2 Đầu vào
Hệ thống nhận đúng file đã ẩn danh như người dùng tải lên (`.docx`, `.pdf` hoặc ảnh). Luật được xét theo ngày ký mà hệ thống tự trích từ hợp đồng; không đưa ngày ký từ nhãn vào hệ thống.

### 7.3 Lỗi đầu vào được tính, không loại
- Hợp đồng hệ thống không đọc được hoặc không tách được Điều nào: mọi đơn vị của nó tính là dự đoán âm. Báo riêng số hợp đồng như vậy.
- Điều hệ thống không kiểm (`coverage.chua_kiem`): tính là dự đoán âm trong chỉ số chính, báo riêng số lượng.
- Điều bị gộp khi tách: đơn vị gold vẫn được chấm theo số Điều; cảnh báo trên Điều gộp được tính cho số Điều mà hệ thống ghi trong `clause_ref`.

## 8. Chỉ số

### 8.1 Chỉ số chính (Bộ A, phần test, cấu hình `full`)
1. **Số cảnh báo sai trên mỗi hợp đồng** (trung bình, trung vị, lớn nhất). Cảnh báo sai là Điều hệ thống gắn mức `critical` hoặc `warning` mà nhãn là `0`. Đây là đại lượng người dùng thực sự cảm nhận khi đọc một bản rà soát.
2. **Precision, recall, F1 ở mức Điều.** Dương tính khi hệ thống có ít nhất một rủi ro `critical`/`warning` ở Điều đó (cách tính của `evaluate` trong `run_eval.py`).

### 8.2 Chỉ số phụ
- So sánh `full` với `rule_only` trên cùng đơn vị: chênh lệch precision, recall, F1 và số cảnh báo sai trên hợp đồng, kèm CI của chênh lệch.
- **Dẫn đúng căn cứ (RQ3):** trên các ca dương tính đúng, tỷ lệ hệ thống nêu đúng Điều luật trong `can_cu` của nhãn (khớp số hiệu văn bản và số Điều).
- **Trích dẫn ảo:** tỷ lệ Điều luật hệ thống nêu mà không tồn tại trong kho.
- Tỷ lệ hợp đồng có ít nhất một Điều rủi ro thật được phát hiện.
- Kết quả đọc file và tách Điều (mục 4.1, 7.3); độ trễ và token trên mỗi hợp đồng.
- Kết quả theo nhóm luật đỏ chỉ mang tính mô tả (mỗi nhóm có ít ca).

### 8.3 Khoảng tin cậy và kiểm định
- CI 95% bằng bootstrap **theo hợp đồng** (lấy mẫu lại cả hợp đồng, vì các Điều trong cùng hợp đồng không độc lập), 2.000 lần, seed `20261202`, phương pháp percentile. Chênh lệch `full` − `rule_only` dùng bootstrap theo cặp trên cùng hợp đồng.
- Không dùng p-value làm kết luận chính; chênh lệch được coi là rõ khi CI 95% không chứa 0.
- Luôn báo mẫu số: số hợp đồng, số đơn vị, số đơn vị dương tính theo nhãn.

### 8.4 Bộ B và Bộ C
- **B:** dùng lại cách chấm của `contract_eval_v1.score` (precision, recall, F1, tỷ lệ báo nhầm trên ca near-miss), chạy với hệ thống ở bước 7, thư mục kết quả mới. So với số v2 cũ chỉ để thấy thay đổi, có ghi chú rằng DB và code đã khác.
- **C:** R@5, R@10, MRR@10 như `evaluation/legal_qa_retrieval.py`. Báo cả tỷ lệ câu đánh giá được, vì sau khi bật lại các văn bản trạng thái 4 (02/12/2026) mẫu số này thay đổi.

## 9. Những việc không được làm

- Không sửa nhãn sau tag `real-eval-labels-frozen`. Nếu phát hiện nhãn sai sau đó, báo trong mục 13 và trình bày kết quả **cả trước và sau** khi sửa.
- Không chạy lại phần test để chọn lần có điểm tốt hơn.
- Không loại hợp đồng hay đơn vị ngoài các tiêu chí ở mục 3.2.
- Không sửa code, prompt, luật đỏ hay dữ liệu luật dựa trên kết quả phần test rồi báo lại như kết quả test. Mọi cải tiến sau khi xem test là thí nghiệm mới, báo riêng.
- Không dùng LLM để gán hoặc sửa nhãn gold.

## 10. Báo cáo

Một tài liệu duy nhất `KET_QUA_BO_TEST_THUC_TE.md`, gồm:
1. Bảng chính (một bảng): với mỗi cấu hình, số hợp đồng, số đơn vị, số dương tính, cảnh báo sai trên hợp đồng, precision, recall, F1, mỗi ô có CI 95%.
2. Cùng bảng đó chỉ trên đơn vị `chac_chan = cao`.
3. Độ tin cậy nhãn: kappa test–retest, số đơn vị gán lại, số thay đổi khi chốt.
4. Mô tả dữ liệu: số bản nhận, bị loại và lý do, loại nguồn, ngành, năm ký, số Điều, kết quả đọc file và tách Điều.
5. Danh sách **toàn bộ** cảnh báo sai và bỏ sót trên phần test, mỗi dòng kèm nguyên nhân theo tầng: (a) đọc file/tách Điều, (b) truy xuất không lấy được luật đúng, (c) có luật đúng nhưng LLM kết luận sai, (d) kết luận đúng nhưng dẫn sai căn cứ.
6. Kết quả Bộ B, Bộ C, có chú thích đã dùng khi phát triển.
7. Giới hạn (mục 11) và nhật ký sai lệch (mục 13).

## 11. Giới hạn biết trước

- **Một người gán, không phải luật sư.** Test–retest đo độ nhất quán, không đo độ đúng. Căn cứ có link giúp kiểm được, nhưng không thay thế thẩm định chuyên môn.
- **Mẫu nhỏ và không ngẫu nhiên.** 15–30 hợp đồng đến từ nguồn tác giả tiếp cận được, không đại diện cho mọi ngành hay quy mô doanh nghiệp.
- **Ít ca dương tính.** Hợp đồng thật thường có ít điều khoản trái luật rõ ràng, nên CI của recall trên Bộ A sẽ rộng; Bộ B bù phần này nhưng là dữ liệu tổng hợp.
- **Phạm vi:** chỉ hợp đồng lao động, chỉ pháp luật Việt Nam, chỉ tiếng Việt.
- **Kho luật:** cờ hiệu lực ở cấp văn bản; với văn bản "hết hiệu lực một phần", kho không biết chính xác Điều nào đã hết hiệu lực.

## 12. Công cụ cần bổ sung trước bước 4

Các công cụ trong `evaluation/gold/` đang giả định hai người gán và lấy mẫu 5 Điều mỗi hợp đồng. Cần sửa, commit và ghi vào mục 13 trước khi gán nhãn:
1. Thư mục dữ liệu riêng cho Bộ A (ví dụ `evaluation/real_contracts/`) để không trộn với 6 hợp đồng tổng hợp hiện có trong `evaluation/gold/`.
2. Chế độ một người gán: `gold_label` lấy nhãn của người gán duy nhất; thêm cột `chac_chan`, `can_cu`.
3. Chọn mẫu gán lại 20% phân tầng và tính kappa test–retest.
4. Bootstrap theo hợp đồng (hiện `bootstrap_ci` lấy mẫu theo Điều), CI cho chênh lệch theo cặp, chỉ số cảnh báo sai trên hợp đồng.
5. Kiểm tra ẩn danh: chạy `masking.py` trên bản ẩn danh, dừng nếu còn giá trị cá nhân.

## 13. Nhật ký sai lệch

| Ngày | Mục | Thay đổi | Lý do |
|---|---|---|---|
| | | | |

Hạn thu thập hợp đồng: _(tác giả điền trước bước 2)_.
