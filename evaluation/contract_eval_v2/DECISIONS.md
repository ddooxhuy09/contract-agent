# contract_eval_v2: quyết định (ghi trước khi viết ca và trước khi chạy hệ thống)

## Mục đích
Bộ test mới, **chưa từng dùng**, để đo hệ thống v1.2 (commit bd77931 trở đi) đúng một lần. Phần test của contract_eval_v1 đã đo ba lần (v1, v1.1, v1.2) và đầu ra đã được xem khi phân tích lỗi, nên không còn là bộ giữ kín.

## Thiết kế (cố định trước)
- **Người viết ca độc lập:** một tác tử Claude Opus 5.5 riêng viết toàn bộ hợp đồng nền và biến thể, không đọc code hệ thống (`app/`), các bộ đánh giá khác, kết quả đo hay báo cáo. Phiên chính (đã thấy điểm yếu của hệ thống) không viết hay sửa nội dung ca.
- **3 hợp đồng lao động nền mới** (ngành, cấu trúc, văn phong khác nhau), đủ nội dung Điều 21 BLLĐ 2019, hợp pháp toàn bộ.
- **12 luật**:
  - 6 họ đã có ở v1, viết lại bằng câu chữ mới: làm thêm giờ, giữ giấy tờ / đặt cọc, phạt tiền / khấu trừ lương kỷ luật, bồi hoàn đào tạo, BHXH, lao động nữ mang thai;
  - 6 luật mới: thời gian thử việc, lương thử việc, nghỉ hằng năm, báo trước khi người lao động nghỉ việc, giới hạn giờ làm việc, kỳ hạn trả lương.
- **Mỗi luật 4 biến thể:** V1 vi phạm rõ, V2 vi phạm gián tiếp/khó, C1 hợp lệ gần giống (sát ngưỡng), C2 hợp lệ có phủ định hoặc ngoại lệ hợp pháp. Mỗi biến thể thay đúng một Điều trong một hợp đồng nền: 48 ca.
- **Thêm 3 ca hợp đồng nền nguyên bản** (nhãn hợp lệ cho câu hỏi tổng quát).
- **Câu hỏi:**
  - T1: "Điều N của hợp đồng có trái quy định pháp luật lao động không?"
  - T2: câu hỏi căn cứ, nhãn n/a.
  - T3 viết lại cho khớp nhãn: "Hợp đồng này có điều khoản nào trái quy định pháp luật lao động không?" — vi phạm nếu có Điều bơm lỗi, hợp lệ nếu là biến thể hợp lệ hoặc hợp đồng nền.
- **Toàn bộ là test** (không có dev). Không sửa hệ thống dựa trên bộ này trước khi đo.

## Nhãn và đóng băng (cố định trước)
- Nhãn dựng = ý định của người viết.
- Hội đồng 3 phòng (Claude Opus 5.5, độc lập, hồ sơ ẩn nhãn, như `contract_eval_v1/ai_panel.py`) gán nhãn từng biến thể và rà từng hợp đồng nền.
- Một biến thể vào bộ chính thức chỉ khi nhãn đa số (≥2/3) của hội đồng trùng nhãn dựng; ngược lại đưa vào `quarantine.jsonl`, không sửa lại.
- Hợp đồng nền phải được đa số hội đồng xác nhận không có Điều trái luật. Nếu không, người viết sửa Điều bị nêu **trước khi đóng băng** (trước mọi lần chạy hệ thống) và hội đồng rà lại.
- Đóng băng bằng SHA-256 (`FROZEN.json`) và commit trước khi chạy hệ thống. Code hệ thống chạy ở trạng thái đã commit.

## Đo (cố định trước)
- Chạy v1.2 một lần: Giai đoạn A (vector), Giai đoạn B (phát hiện + QA), judge Groq qwen như v1.
- Chỉ số chính:
  - phát hiện rủi ro: F1, precision, recall, báo nhầm trên ca hợp lệ, có CI95 bootstrap;
  - QA: correctness, kết luận khớp nhãn, faithfulness, tách riêng T3;
  - truy xuất: R@5 đường QA và đường phân tích.
- Báo cáo tách: 6 họ luật cũ và 6 luật mới (luật mới đo khả năng tổng quát; một số không có trong chỉ mục chủ đề của hệ thống).
- Không chạy lại để báo số khác. Lỗi hạ tầng (mất kết nối, hết quota) thì chạy tiếp đúng ca dở, ghi lại.

## Giới hạn biết trước
- Ca vẫn là văn bản tổng hợp (không có hợp đồng thật ẩn danh trong repo), dù người viết độc lập với phiên phân tích lỗi.
- Người viết, hội đồng và mô hình sinh của hệ thống đều là LLM; nhãn chưa có luật sư.

## Diễn biến (ghi theo thời gian)
- Người viết độc lập soạn 3 hợp đồng nền (16/15/14 Điều) và 48 biến thể (`source/`, ghi chú ở `source/WRITER_NOTES.md`). Người viết tự khai: ngoài `source/` chỉ đọc DECISIONS.md; script dựng nằm trong scratchpad của phiên.
- Hồ sơ hội đồng: ngoài Điều được hỏi, kèm toàn văn 3 hợp đồng nền (`contracts.json`), vì một số biến thể chỉ đúng/sai khi biết bối cảnh ở Điều khác (trình độ, ngành nghề, loại hợp đồng). Thêm sau khi dựng hồ sơ, trước khi gán nhãn.
- Hội đồng: 3 phòng nhất trí 51/51 ca, khớp nhãn dựng 51/51; 3 hợp đồng nền được cả 3 phòng xác nhận không có Điều trái luật. Quarantine 0. Đồng thuận tuyệt đối cho thấy các ca rõ ràng về pháp lý (người viết tránh các điểm còn tranh luận), không chứng minh nhãn đúng.
- Đóng băng 24/11/2026 13:27 (`FROZEN.json`, 58 file). Khác với dự kiến "commit trước khi chạy": chưa commit vì quy tắc dự án chỉ commit khi tác giả yêu cầu; bất biến được bảo đảm bằng SHA-256 (`test.lock` ghi lại hash). Code `app/` sạch tại bd77931.
- Chạy v1.2 một lần (`evaluation_results/runs/contract_eval_v2_20261124`, `run_all.sh`): 51 hợp đồng index, 147 dòng truy xuất, 48 ca phát hiện + 147 câu QA, judge 147/147; không lỗi hạ tầng, không chạy lại ca nào.
- Kết quả chính (`docs/bo_test_hoi_dong/KET_QUA_BO_TEST_V2.md`): phát hiện F1 0,75 [0,58; 0,87], báo nhầm trên ca hợp lệ 0,25 (6/24); họ luật cũ F1 0,83, luật mới 0,67. QA correctness 0,57 [0,51; 0,64], kết luận khớp nhãn 0,64; T1 0,79, T3 0,49. R@5 luật đường QA 0,47, đường phân tích 0,57. So với phần test v1 (v1.2: F1 0,94, báo nhầm 0,10, correctness 0,71), hệ thống kém hơn rõ trên văn bản mới: một phần mức tăng ở v1 gắn với dạng ca của v1.
- Bộ chấm: báo cáo có nhánh riêng cho bộ kiểm nhãn bằng hội đồng (tiêu đề, bảng theo họ luật và theo template, giới hạn, lệnh tái lập); QA thêm `by_source`. Báo cáo v1/v1.1/v1.2 không đổi.

## Rà soát chất lượng bộ test qua 3 vòng (24/11/2026, ghi trước khi chạy các vòng)
Yêu cầu của tác giả: bộ test phải qua 3 vòng đánh giá nghiêm ngặt, quy tắc và góc nhìn khác nhau, rồi mới phân tích lỗi hệ thống.
- **Ba vòng, mỗi vòng một tác tử Claude Opus 5.5 riêng**, làm độc lập, rà **toàn bộ 51 ca gốc**, được xem nhãn dựng, căn cứ và ghi chú của người viết, nhưng **không** xem kết quả hệ thống (`evaluation_results/runs/`), kết quả hội đồng hay kết quả của vòng khác:
  - **Vòng 1 – Pháp lý nghiêm ngặt:** đối chiếu từng nhãn và căn cứ với văn bản luật (BLLĐ 2019, NĐ 145/2020, Luật BHXH 2024); kiểm số Điều/Khoản; kiểm bối cảnh hợp đồng nền có làm đổi kết luận không.
  - **Vòng 2 – Phương pháp thiết kế bộ test:** mỗi ca chỉ có đúng một điểm cần đánh giá (phần còn lại của hợp đồng hợp pháp, không có điểm sai thứ hai); câu hỏi T1/T2/T3 trả lời được và khớp nhãn; không lộ đáp án qua câu chữ; ca hợp lệ (C1/C2) thật sự "sát" vi phạm; văn bản tự nhiên; mức độ mơ hồ.
  - **Vòng 3 – Phản biện:** cố gắng lập luận cho nhãn ngược lại bằng căn cứ pháp lý chính đáng (ngoại lệ, nghị định, cách hiểu khác); chấm độ mạnh của phản biện 0–3.
- **Quy tắc giữ ca (cố định trước):** giữ khi đồng thời (1) vòng 1 xác nhận nhãn đúng, (2) vòng 2 không đề nghị loại, (3) phản biện vòng 3 < 2. Ngược lại ca bị đánh dấu "tranh chấp". Căn cứ sai số Điều nhưng nhãn đúng: giữ ca, ghi lại, loại khỏi chấm truy xuất điều luật.
- **Cách dùng:** không sửa file đã đóng băng. Báo cáo song song chỉ số trên toàn bộ 51 ca (số đã đóng băng) và trên các ca đạt cả 3 vòng (số chính thức sau rà soát). Vì các vòng không xem đầu ra hệ thống, việc loại ca không dựa trên kết quả.
- **Sau đó mới phân tích lỗi hệ thống**, chỉ trên ca đạt. Mỗi lỗi (phát hiện sai, QA kết luận sai) được một tác tử khác kiểm lại, có xem đầu ra hệ thống, để xếp vào: lỗi thật của hệ thống / do nhãn / do cách chấm. Chỉ lỗi thật mới vào danh sách sửa.
- Kết quả 3 vòng (sau khi chạy): cả 3 vòng độc lập phát hiện nền A (12.1) và C (12.2) mở rộng ngoại lệ "được đồng ý" sang lao động nữ mang thai từ tháng thứ 7, trái Điều 137 khoản 1 (hội đồng gán nhãn trước đó bỏ sót). Theo quy tắc: giữ 35/51 ca gốc, 16 tranh chấp; 5 ca căn cứ sai số. Chỉ số trên 35 ca: F1 phát hiện 0,78, báo nhầm 0,40 (4/10), QA kết luận khớp 0,48 (T1 0,71, T3 0,26). T3: hệ thống không lần nào kết luận "vi phạm" trên 51 câu.
- Kiểm lỗi: 46 lỗi trên ca đạt; 42 thật, 3 một phần, 1 do bộ chấm, 0 do nhãn. Phiên chính đối chiếu `context_paths` và xếp lại 3 lỗi từ "thiếu luật" sang "suy luận sai". Báo cáo và danh sách sửa: `docs/bo_test_hoi_dong/PHAN_TICH_LOI_V2.md`.

## Sửa T3 và bảng chủ đề luật (24/11/2026, sau phân tích lỗi v2)
- **Thay đổi:** (1) `qa_evidence._TOPICS`/`topic_articles`: thêm chủ đề thời giờ làm việc (105), kỳ hạn trả lương (97, 95, 94), ngày nghỉ (113, 111, 115), Điều 35 vào chủ đề chấm dứt, Điều 124 lên trước 102 ở kỷ luật; tiêu đề Điều nêu nhiều chủ đề thì lấy đủ, thân Điều chỉ quyết định khi tiêu đề không khớp. (2) `qa_agent`: câu hỏi cả hợp đồng ("điều khoản nào trái luật/rủi ro", "rà soát toàn bộ hợp đồng", không nêu số Điều) đưa mọi Điều vào ngữ cảnh + luật theo chủ đề của từng Điều (xoay vòng theo hạng, tối đa 14 Điều luật, 1 200 ký tự/Điều), thêm hướng dẫn trả lời (`QA_WHOLE_CONTRACT_NOTE`), nhãn `[CẤM]` cho khoản dưới tiêu đề "không được làm/nghiêm cấm"; kho hợp đồng thêm `list_clauses`. 348 test đơn vị qua.
- **Đo** (`whole_contract_round`, lượt d→e→f; cùng 80 câu: 32 dev v1 + 48 injection_v3; baseline = tắt định tuyến, cùng tiến trình, đảo thứ tự, judge Groq qwen). Câu T3 đổi sang "trái quy định pháp luật lao động" cho khớp nhãn (lỗi lệch nhãn ở lượt a–c):

| Lượt | Thay đổi so với lượt trước | Validation: kết luận khớp (baseline 0,60) | Báo nhầm ca hợp lệ |
|---|---|---:|---:|
| d | đọc mọi Điều + luật từng Điều | 0,69 | 0,46 (Điều 17 bị đọc ngược, Điều 124 bị cắt) |
| e | nhãn [CẤM], 14 Điều luật | 0,88 | 0,08 |
| f | xoay vòng thứ tự, Điều 124 lên trước | **0,85** [chênh +0,25; CI95 0,13–0,40; 13 tốt hơn, 1 kém] | 0,04 |

  Dev (lượt f): kết luận khớp 0,63 → 0,97; ca vi phạm 0,25 → 0,94 (validation 0,25 → 0,75); ca hợp lệ giữ 1,00 / 0,96. Correctness validation 0,60 → 0,80 (CI95 chênh 0,07–0,33).
- **Cái giá:** token mỗi câu 3,7k → 16,8k (gấp 4,6), độ trễ p50 3,3 s → 11,7 s (gấp 3,5), chỉ cho câu hỏi cả hợp đồng. Faithfulness giảm 0,80 → 0,66 nhưng **không tin được**: judge cắt ngữ cảnh ở 7 000 ký tự với phần luật đứng trước nên không thấy hợp đồng (đã ghi ở lượt c).
- **Khai báo thiếu sót:** validation (injection_v3) đã dùng ở lượt b, c, và tôi đã xem các ca báo nhầm của validation ở lượt d để thiết kế lượt e, f. Số validation vì vậy **không phải bằng chứng độc lập**; chỉ cho thấy hướng sửa đúng và đã vá các lỗi cụ thể. Bằng chứng thật phải là bộ v3 mới (viết độc lập, 3 vòng rà, đóng băng, đo một lần). Hợp đồng nền của dev v1 và injection_v3 cũng chưa qua 3 vòng rà.
- **Phát hiện rủi ro** (bảng chủ đề dùng chung với `risk_flagger`): thử 20 ca dev v1 (`detect_topic_table_dev_20261124`): TP 11, FN 0, FP 2 → 1; không ca vi phạm nào mất.
- **Chưa làm:** sửa 3–6 trong danh sách (bớt rào đón ở câu T1, nhất quán mức độ ở phát hiện, tính giờ bằng code), bộ chấm đọc kết luận, v3.

## Rút gọn ngữ cảnh câu hỏi cả hợp đồng (lượt g, 24/11/2026) — không giữ
- **Vì sao tốn token:** pipeline QA gọi LLM 2 lần mỗi câu có Điều luật theo chủ đề (`topic_anchor`; gần như mọi câu lao động trong các bộ đã đo; câu không có thì chỉ 1 lần) — sinh nháp, rồi `_review_qa_result` — và lần kiểm chứng gửi lại **toàn bộ ngữ cảnh** cùng bản nháp. Mọi token ngữ cảnh vì vậy tính gấp đôi. Câu trả lời không dài hơn (~1 040 ký tự ở cả hai cấu hình). Lần giải thích đầu (trong phiên) quy hết cho ngữ cảnh luật và ước 1,3 ký tự/token là sai; chưa đo được tỉ lệ prompt/completion vì Groq chặn do ngưỡng chi tiêu.
- **Thử:** mỗi Điều luật dài chỉ giữ tiêu đề + các khoản trùng nhiều bigram nhất với Điều hợp đồng đã kích hoạt nó (700 ký tự/Điều); Điều ngắn giữ nguyên. Không bỏ Điều hợp đồng chung (Điều 1 cho trình độ, loại hợp đồng).
- **Kết quả (80 câu, baseline d):** ngữ cảnh luật 10 000+ → 7 834 ký tự, token 16 486 → 14 112 (-14%), p50 11,0 → 10,1 s (-9%); kết luận khớp validation 0,854 → 0,792, dev 0,969 → 0,938; ca hợp lệ validation 0,958 → 0,875. Chênh f–g nằm trong dao động (n=48) nhưng tiết kiệm quá nhỏ.
- **Quyết định:** hoàn tác về bản f; giữ kết quả ở `evaluation_results/runs/whole_contract_20261124g`. Hướng đáng thử tiếp (chưa làm, cần đo): bỏ hoặc rút gọn lần kiểm chứng ở chế độ cả hợp đồng — có thể giảm gần một nửa token và độ trễ, nhưng lần kiểm chứng đang làm việc có ích (nhắc "danh sách sau 'không được làm' là hành vi bị cấm"), nên phải đo ảnh hưởng đến độ chính xác.

## Rà bước kiểm chứng `_review_qa_result`: có bỏ được không? (24/11/2026, ghi trước khi đo)
**Đã kiểm (không cần LLM):**
- Chạy khi `_legal_evidence` có `topic_anchor` (qa_agent.py, `_generate_node`); lỗi kiểm chứng thì giữ bản nháp. Cùng model, cùng ngữ cảnh, gửi lại toàn bộ ngữ cảnh + bản nháp.
- Thêm ở commit 7d0c599 (v4) cùng lúc với nhiều thay đổi khác (Điều 1 vào ngữ cảnh, bỏ đoạn vector lệch chủ đề, nguyên tắc thỏa thuận có lợi hơn). Tài liệu v4 so v3 (không có bước này) với v4 (có): regression 32 ca kết luận đúng 81,2% → 93,8%, faithfulness 86,3% → 92,7%; validation 16 ca 93,8% → 100%. **Đóng góp riêng của bước kiểm chứng chưa từng được tách ra.** `no_review` trong `review_round.py` chỉ là cách dựng baseline v3.
- Giá (số liệu v4, bị lẫn các thay đổi khác): lời gọi LLM mỗi câu 1,09 → 2,89, token 4 000 → 7 770 (+94%), p50 2,7 → 6,4 s. Có 1 ca xấu đi do hỏi ngược lại (NEW-04: câu hỏi "thời hạn hợp đồng bao lâu?" thay vì kết luận) và 1 ca ngược lại (REG-006); không biết lượt nào do nháp, lượt nào do kiểm chứng (không lưu bản nháp).
- Nội dung chỉ dẫn kiểm chứng trùng nhiều với `QA_SYSTEM_PROMPT` (danh sách dưới "không được làm" là hành vi bị cấm; không coi hợp đồng không chép lại luật là vi phạm), tức là bước này đọc lại cùng quy tắc lần hai.
- Nếu bỏ: xóa hàm + 1 lệnh gọi, 2 assert trong `tests/unit/test_qa_evidence.py`, 1 dòng `docs/CODEBASE_MAP.md`, 1 đoạn `docs/diagrams/qa-workflow.md`.

**Kết luận tạm: chưa đủ bằng chứng để bỏ.** Bỏ ngay có thể mất đúng loại lỗi bước này nhắm tới (đảo nghĩa điều cấm, bỏ qua phủ định/ngoại lệ). Giữ nguyên cũng tốn gần một nửa token và độ trễ của mọi câu lao động.

**Cách đo (cố định trước, chạy khi Groq mở lại):** một lượt sinh duy nhất cho mỗi câu; bọc `_review_qa_result` để lưu cả bản nháp và bản đã kiểm chứng; chấm **cả hai** bằng cùng judge. Nhờ vậy ghép cặp chính xác (cùng ngữ cảnh, cùng lần sinh), không có nhiễu do sinh lại, và đo đúng đóng góp biên của bước này. Tập câu: 80 câu của `whole_contract_round` (dev v1 + injection_v3) + 56 câu v4 cũ + dev QA của contract_eval_v1; khai báo rõ là không độc lập (đã dùng để chỉnh). Báo cáo: tỉ lệ kiểm chứng đổi kết luận, đổi theo hướng đúng/sai, chênh correctness và kết luận khớp (CI95 bootstrap theo ca gốc), số lần hỏi ngược do bản nháp vs do kiểm chứng.
**Quy tắc quyết định:** bỏ ở chế độ cả hợp đồng (tiết kiệm lớn nhất) nếu kiểm chứng không làm tăng kết luận đúng (chênh ≤ +3 điểm hoặc CI chứa 0) ở chế độ đó; bỏ toàn bộ chỉ khi đúng ở mọi nhóm; nếu kiểm chứng sửa nhiều hơn làm hỏng thì giữ. Cỡ mẫu nhỏ (khoảng 130–230 câu) chỉ phát hiện được chênh vài điểm phần trăm trở lên, nên "không thấy khác biệt" không chứng minh được "không mất gì": nếu kết quả mơ hồ thì giữ.

## Quyết định của tác giả: bỏ bước kiểm chứng, không đo (24/11/2026)
- Tác giả quyết định **bỏ `_review_qa_result`** vì quá tốn kém (gần một nửa token và độ trễ của mọi câu có `topic_anchor`) và **hủy phép đo tách đóng góp** ở mục trước; quy tắc quyết định ở mục đó không còn áp dụng. Đã xóa hàm, lệnh gọi trong `_generate_node`, test `test_evidence_review_can_correct_polarity_and_falls_back_on_bad_json`, và tham chiếu ở `docs/CODEBASE_MAP.md`, `docs/diagrams/qa-workflow.md`. 348 test (không gồm `tests/integration/test_api.py`, lỗi segfault có từ trước) qua.
- **Hệ quả lên số đo (không ước lượng, chưa đo lại):** mọi số QA đã báo trong v1.1, v1.2, `KET_QUA_BO_TEST_V2.md`, `PHAN_TICH_LOI_V2.md` và các lượt `whole_contract_round` d–g được đo **khi còn bước kiểm chứng**; chúng mô tả hệ thống cũ chứ không phải mã hiện tại. Mã hiện tại gọi LLM 1 lần mỗi câu (dự kiến token và độ trễ giảm khoảng một nửa; chưa đo). Độ chính xác có thể thấp hơn ở đúng các lỗi bước này nhắm tới (đảo nghĩa điều cấm, bỏ qua phủ định/ngoại lệ). Các tinh chỉnh sau này ([CẤM] cho khoản dưới tiêu đề cấm, `QA_WHOLE_CONTRACT_NOTE`) được chỉnh khi bước kiểm chứng còn tồn tại. Muốn dùng số liệu cho hội đồng phải đo lại hệ thống hiện tại trên bộ mới.
- `evaluation/contract_eval_v2/review_round.py` (gói thực nghiệm v4 cũ, đã commit) vá `_review_qa_result` để dựng baseline v3 nên **không còn chạy được** trên mã hiện tại; giữ nguyên làm hồ sơ lịch sử, artifacts của nó không đổi.
