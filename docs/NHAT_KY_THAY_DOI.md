# Nhật ký thay đổi theo kế hoạch 1 tuần

## 2026-11-29: hoàn thiện WIP local

- Áp dụng Ponytail mức full mặc định trong `AGENTS.md`. QA rà toàn hợp đồng không còn cắt ngữ cảnh 16.000 ký tự, Điều luật 1.200 ký tự hoặc 14 Điều luật; giữ định tuyến từ câu hỏi gốc sau rewrite, không thay toàn hợp đồng bằng top-k khi thiếu các Điều. Thêm test cho Điều cuối hợp đồng dài và ngoại lệ cuối Điều luật; không đổi node/cạnh, retry, checkpointer hay SSE.
- Bốn API đồ thị giữ đường dẫn, schema và xác thực; chuyển qua `BrowseLegalGraph` → `LegalGraphRepository` do `AppContainer` nối với adapter hiện có. Test API bao phủ dependency injection, 401/404, giới hạn query và không lộ lỗi driver; smoke test chỉ đọc trên Postgres thật đạt cho network/search/document/neighborhood.
- Đánh giá chất lượng LLM hiện tại chờ bộ hợp đồng mới do chủ dự án/nhóm cung cấp. Không dùng lại điểm QA cũ sau khi lượt kiểm chứng bản nháp đã bị bỏ; chưa commit/push WIP.
- Kiểm chứng sau sửa: `473 passed, 1 skipped` với `tests --ignore=tests/integration`; Ruff `--select F` đạt. Chưa chạy toàn bộ integration hoặc LLM thật; trình duyệt kiểm thử mới xác nhận màn hình đăng nhập, chưa kiểm tra giao diện đồ thị sau đăng nhập.

## 2026-11-28: tích hợp main và tách WIP local

- Rà cấu hình môi trường theo Settings, code, script và Compose: loại 6 biến Neo4j/chunking không còn dùng, chuẩn hóa `GROG_KEY` thành `GROQ_API_KEY`, đồng bộ cổng DB host và giữ tracing tắt. Giữ nguyên giá trị credential; `.env` và bản sao lưu chỉ ở local, không commit. Cập nhật `.env.example`/README để tránh khai báo lặp alias và tái thêm biến cũ.

- Pull/merge tiếp `c2874bf` từ `origin/feat/pii-masking-prompt-guard`: OCR ảnh chuyển sang Tesseract (`vie`) local, thêm dependency/Docker và test không gửi ảnh tới LLM. Giữ nguyên giao diện đã duyệt và các bản sửa JSON. Cần rebuild API sau cập nhật; không thay đổi dữ liệu Postgres.

- Cập nhật tiếp theo: chủ dự án duyệt giao diện mới; đưa riêng 22 file frontend từ nhánh local lên main. Backend/evaluation dang dở tiếp tục giữ local. Gồm theme/layout, màn hình chính, trình bày rủi ro/chat/điều khoản, thông báo mất kết nối và xử lý token hết hiệu lực.

- Merge nhánh eval v1 và PII/prompt guard; không merge lại nhánh fix đã có trong lịch sử main.
- Lưu các thay đổi chưa hoàn tất ở nhánh local `codex/wip-local-20261128` (`c746f7b`), không push nhánh này.
- Sửa khôi phục PII trong JSON để dấu ngoặc kép/gạch chéo ngược không phá cấu trúc kết quả; thêm test hồi quy.
- Nội dung, giới hạn và hướng dẫn team cập nhật: `docs/MAIN_HANDOFF_20261128.md`.

## 2026-11-18: v4 — kiểm chứng bản nháp theo bằng chứng thật

- V3 tăng retrieval/nguồn nhưng còn ca đảo nghĩa điều cấm, nhầm thiếu chi tiết với vi phạm và viện dẫn lệch phạm vi. Giữ toàn bộ kết quả v3, không sửa rubric hoặc gold để nâng điểm.
- V4 bổ sung Điều 1 của hợp đồng, căn cứ nguyên tắc và quyền tiếp cận Tòa án theo chủ đề, bỏ vector lệch phạm vi khi đã có căn cứ; model sinh kiểm chứng bản nháp một lần, lỗi thì giữ bản nháp. Không đổi API, node/cạnh, retry kỹ thuật hoặc checkpointer.
- Đóng băng trước kết quả: 32 regression + 8 ca có nguồn đã dùng chẩn đoán, thêm 16 validation không trùng ca gốc các vòng trước. Cả hai cấu hình gọi model thật; judge/rubric giữ nguyên. Không gọi 16 ca là benchmark pháp lý mới độc lập vì vẫn thuộc v1 từng được đánh giá.
- Test không integration cuối: 381 passed, 1 skipped. Sửa harness dùng một event loop cho nhiều split để tránh client HTTP cache trỏ loop đã đóng; có test hồi quy. Kết quả QA, chi phí và các ca còn sai: `docs/bo_test_hoi_dong/CAI_THIEN_V4_KET_QUA.md`. Không tự cập nhật cờ hiệu lực BHXH 2024 dù phát hiện dữ liệu cần audit.

## 2026-11-18: vòng nghiên cứu v3 — căn cứ đúng chủ đề và QA có viện dẫn

- Tham khảo CRAG/ALCE và đối chiếu nguồn Chính phủ, gồm văn bản hợp nhất 125/VBHN-VPQH; nguồn và phạm vi áp dụng ghi ở `evaluation/contract_eval_v2/RESEARCH_NOTES.md`.
- `qa_evidence.py` lấy Điều luật thật theo chủ đề, kiểm phạm vi/ngày, ghép văn bản và bỏ phần lặp/tràn Điều; không chứa nhãn hoặc id test. Query bỏ số thứ tự hợp đồng, giữ số Điều luật; prompt và xác minh `cited_clauses` phân biệt hai loại nguồn.
- Protocol chốt trước kết quả: baseline v2 từ snapshot, candidate mới, cùng model/judge/rubric. Đo dev, 32 regression cân bằng từ test v1 và 8 ca thử việc/nghỉ phép mới có nguồn; không sửa gold hoặc xóa test.lock.
- Test không integration: 379 passed, 1 skipped. Kết quả đo thật và các ca giảm điểm: `docs/bo_test_hoi_dong/NGHIEN_CUU_V3_KET_QUA.md`.

## 2026-11-18: QA dùng nội dung Điều được hỏi và thí nghiệm dev có đối chứng

- `_retrieve_contract_docs` ưu tiên số Điều hợp đồng nêu trong câu hỏi qua port `ContractChunkRepository`; không dùng gold và không thêm SQL trong agent. Tham chiếu có tên luật/nghị định được phân biệt với số Điều hợp đồng.
- `ground_qa_retrieval_query` bổ sung nội dung Điều thực tìm được khi truy xuất luật. Câu hỏi không nêu số Điều giữ truy vấn trước đó. Không đổi API, auth, prompt sinh, streaming, node/cạnh, retry hoặc checkpointer.
- `evaluation/contract_eval_v2/`: audit chất lượng v1, bộ dev 80 câu từ 16 ca gốc (thêm paraphrase và đổi số Điều), ba cấu hình retrieval đối chứng, hai cấu hình QA, ngữ cảnh thực dùng để chấm, CI lấy mẫu theo ca gốc. Không chỉnh v1, không mở khóa test, không tuyên bố đây là test giữ kín mới.
- Bộ đánh giá và phép sửa có 17 test mới. Toàn bộ test không integration trong container: 372 passed, 1 skipped. Báo cáo so sánh: `docs/bo_test_hoi_dong/CAI_THIEN_V2_KET_QUA_VA_BANG_CHUNG.md`.

Ghi lại các quyết định và thay đổi so với kế hoạch gốc. Mốc đối chiếu: tag `baseline-tuan-0` (commit `dd1782f`).

## Ngày 1
- **Không dùng `git add -A`** để chụp snapshot: sẽ kéo cả các file riêng chưa theo dõi (ví dụ `.serena/`, `docs/presentations/`, `tests/fixtures/legal_qa.jsonl` 15 MB). Chỉ gắn tag lên HEAD đã sạch.
- **Môi trường kiểm thử sạch** là container api (Python 3.12), không phải venv 3.12 cục bộ (máy dùng 3.11). Kết quả: `docs/test_baseline.txt`.
- **Hiệu lực luật:** cờ sai, đã sửa dữ liệu cho 3 văn bản luật lao động, có bảng sao lưu. Chi tiết và giới hạn: `docs/kiem_tra_hieu_luc.md`.

## Ngày 2: lỗi nuốt âm thầm
- Điều khoản mà judge lỗi hoặc trả JSON hỏng không còn bị coi là sạch. `analysis.coverage` ghi `tong_so_dieu`, `da_kiem`, `chua_kiem`, `ty_le_da_kiem` và danh sách điều chưa kiểm kèm trạng thái `unchecked_error` hoặc `unparsable`.
- Judge trả JSON thiếu `severity` hoặc có `severity` ngoài `critical|warning|ok` cũng tính là không dùng được (trước đây thiếu `severity` bị coi là "ok").
- Không trích xuất được điều khoản nào: `/analyze` trả 502, không lưu kết quả (trước đây lưu một analysis rỗng rồi phục vụ từ cache).
- Cache chỉ phục vụ kết quả đầy đủ: analysis không có điều khoản hoặc có `chua_kiem > 0` sẽ được chạy lại.
- Giao diện: điều chưa kiểm tính riêng ("Chưa kiểm"), không tính vào "Ổn", và banner xanh không hiện khi còn điều chưa kiểm.
- Không thêm trường vào `RiskItem`; chỉ thêm `coverage` tùy chọn vào `ContractAnalysis`.

## Ngày 3: đầu vào
- `.doc` bị từ chối trước khi lưu (400, "chuyển sang .docx"). Trước đây `.doc` được nhận rồi python-docx thất bại.
- Tệp không đọc được (PDF ảnh quét không có lớp chữ, tệp hỏng) bị từ chối với 400 và xóa tệp đã lưu. Trước đây vẫn lưu hợp đồng trạng thái `uploaded` và giao diện đi tiếp sang bước phân tích rồi báo lỗi khó hiểu. Lỗi khi tạo chunk/embedding/ghi DB giờ lan ra (không nuốt), tệp đã lưu được xóa.
- Xóa `app/document/file_handler.py`: không nơi nào gọi.
- **Giới hạn 12.000 ký tự** (`clause_parser._LLM_GAPFILL_CHAR_LIMIT`): chỉ giới hạn đầu vào của LLM bù các trường mà regex bỏ sót; việc tách và đánh giá điều khoản chạy trên toàn văn. Báo cáo cũ nói điều khoản sau 12.000 ký tự không được kiểm là chưa đúng. Đã thêm cảnh báo log khi bị cắt. Chưa đo trên 5–10 hợp đồng: máy chỉ có 1 hợp đồng mẫu thật (3.605 ký tự, dưới ngưỡng) nên cần bạn cung cấp thêm file để đo. Cập nhật 2026-11-09: đã đo thêm 6 hợp đồng tổng hợp của gold set, 2.715 đến 3.765 ký tự, đều dưới ngưỡng; mẫu này không đại diện cho hợp đồng dài.

## Ngày 4-5: công cụ gold set và đánh giá (nhãn do người gán)
- `evaluation/gold/`: mẫu CSV, hướng dẫn gán nhãn, `prepare_units.py` (chọn Điều bằng rút ngẫu nhiên có seed, không nhìn đầu ra hệ thống, ghi băm SHA-256 hợp đồng chứ không ghi tên tệp), `kappa.py` (Cohen's kappa thuần Python, không thêm pandas/sklearn), `make_split.py` (chia dev/test theo hợp đồng), `draw_citations.py` (rút 50 trích dẫn để hai người kiểm 3 tiêu chí). Đổi tên từ `sample_citations.py` vì `.gitignore` có mẫu `sample_*`.
- `evaluation/run_eval.py`: Precision/Recall/F1/False rate ở mức Điều, bootstrap 95% (1000 lần, mức đơn vị), độ phủ, hash commit; cấu hình `rule_only` (regex luật đỏ + căn cứ pháp lý ở phần mở đầu, không LLM) và `full`. Điều chưa kiểm được tính là dự đoán "không có rủi ro" và báo riêng ở cột độ phủ.
- Đã chạy thử toàn bộ đường đi (rule_only và full) trên hai hợp đồng mẫu với nhãn giả; kết quả thử không được lưu vào repo và không có ý nghĩa thống kê.
- Chưa làm: baseline không RAG (kế hoạch cho phép cắt). Chưa có gold set thật nên chưa có số liệu đánh giá.
- Lưu ý khi chạy: hợp đồng đưa vào nên là `.docx`; tệp `.md` còn dấu `#`/`**` làm bước trích điều khoản không thấy Điều nào (nay báo lỗi 502 thay vì trả kết quả rỗng).

## Ngày 6: bảo mật nhẹ và tài liệu
- Mật khẩu đăng ký tối thiểu 8 ký tự. Đăng nhập không đặt sàn độ dài để tài khoản cũ (6 ký tự) vẫn vào được. Giao diện hiển thị được lỗi 422.
- Giới hạn đăng nhập sai: 5 lần mỗi 15 phút theo (địa chỉ, email), trả 429 kèm `Retry-After`. Trong bộ nhớ, một tiến trình; không thêm thư viện mới.
- Đăng ký trùng email: trả 400 với thông báo chung (trước là 409 "Email already registered"). Giới hạn: không có xác minh email nên người dùng vẫn phân biệt được qua việc đăng ký email mới thành công (200).
- Giới hạn tải lên 10 MB (`MAX_UPLOAD_MB`), 413. Chỉ đọc tối đa giới hạn+1 byte vào bộ nhớ của ứng dụng; máy chủ vẫn nhận phần thân yêu cầu trước đó (muốn chặn sớm hơn cần cấu hình ở proxy).
- `requirements.txt` ghim phiên bản theo container đang chạy (Python 3.12); Dockerfile ghim `torch==2.13.0` từ chỉ mục CPU. Chưa dựng lại image sau thay đổi này.
- README: đổi sang hợp đồng lao động, thêm mục Giới hạn. README trước đó không nêu đa-LLM, `as_of_date` hay HITL trên giao diện, nên không có gì cần xóa ở đó; cần rà các tuyên bố này ở slide và báo cáo (tệp của bạn).
- Credential mặc định ghi rõ chỉ dành cho phát triển (README), chưa đổi giá trị.

## Gold set nháp do AI soạn (cần người xác minh)
- Bạn không có 6-8 hợp đồng lao động thật đã ẩn danh nên AI viết 6 hợp đồng tổng hợp (`evaluation/gold/contracts/`, 10 Điều mỗi hợp đồng, 4 Điều cài lỗi và các Điều đối chứng đúng luật; hợp đồng 06 chỉ có 2 lỗi). Không dùng hợp đồng mẫu `data/demo_contracts` và `CTR-LAB-01` vì mã đã được chỉnh theo chúng.
- 30 đơn vị rút ngẫu nhiên có seed (`prepare_units`), trong đó 12 có rủi ro theo thiết kế (40%). Nhãn nháp ở cột `ai_*` kèm điều luật; các điều luật chính (Điều 17, 20, 25, 35, 48, 98, 105, 107, 113, 127, 137, 168, 187) đã đối chiếu với nội dung trong kho luật của hệ thống. Riêng cụm "chỉ được thử việc một lần đối với một công việc" (Điều 25) không tìm thấy trong kho, cần mở văn bản gốc.
- Các cột người gán (`ann1_*`, `ann2_*`, `expert_final`) để trống có chủ đích: nhãn AI không phải gold. Điền hộ cả hai người gán và chuyên gia sẽ cho kappa giả. Người xác minh dùng `adopt_ai` sau khi đã kiểm từng đơn vị.
- Hệ quả cho báo cáo: đây là bộ kiểm thử tổng hợp, đo xem hệ thống có phát hiện đúng các lỗi đã biết không; không phải độ chính xác trên hợp đồng thật. Lỗi viết ngay theo mẫu quen thuộc của 7 luật đỏ nên kết quả `rule_only` có thể cao hơn thực tế.

## Truy xuất: lượt tìm phạm vi luật lao động
- Thêm lượt tìm riêng trong Bộ luật Lao động 2019 và Nghị định 145/2020 khi truy vấn là về lao động (`RAG_LABOR_SCOPE`, mặc định bật; `PgLegalVectorSearch.search_in_doc_nums`). Đo trên bản sao cách ly: exact provision recall 0,230 lên 0,299, recall@5 0,230 lên 0,270, ba ca tốt lên, không ca nào xấu đi; số liệu và cách đọc ở `evaluation_results/reports/LABOR_EFFECTIVITY_RAG_RUN.md`.
- Đa dạng hóa hạt giống đã thử và gỡ bỏ vì không có lợi (một ca xấu đi, không ca nào tốt lên).
- Dùng lại vector embedding của cùng một truy vấn trong một lượt truy xuất (bộ nhớ đệm 64 mục), giảm độ trễ của lượt tìm phụ.
- Nhánh từ khóa FTS vẫn chưa sửa (ba cách thử đều thất bại; xem báo cáo trên).
- Lưu ý khi đọc kết quả: đây là thay đổi truy xuất, cần chạy lại các đánh giá sau này trên cấu hình mới; số liệu RAG-only cũ (0,201) là trước hai thay đổi (sửa cờ hiệu lực và lượt tìm phụ).

## 2026-11-09: rà soát độ chính xác pipeline (commit `fa71544`, nhánh `fix/pipeline-accuracy-review`)
Nguồn: 10 nhận xét về kết quả phân tích hợp đồng `CÔNG TY CỔ PHẦN CÔNG NGHỆ TƯƠNG LAI_SAI.docx`. Nguyên nhân gốc từng lỗi, trước/sau và giới hạn: `docs/accuracy-review-contractlens-f87af2fa.md`. Gold set **chưa đóng băng** (chưa có tag `eval-frozen`), nên các thay đổi dưới đây không vi phạm nguyên tắc đóng băng; nhưng chúng đổi hành vi hệ thống, nên mọi số liệu đánh giá phải chạy lại trên mã này.
- **Trích dẫn:** truy vấn kho luật đúng Điều/khoản/điểm (trước đây lấy dòng đầu theo độ sâu `ltree`, ra sai khoản: Điều 98 K2, 127 K1, 137 K2 → nay K1, K2, K3). Quote cắt đúng khoản; thêm kiểm tra nhất quán `article`/`location`/`evidence_path`/`quote`. Căn cứ pháp lý của các luật đỏ đổi theo đối chiếu kho: bỏ Điều 141 (ốm đau) và Điều 129 khỏi `terminate_pregnancy`/`fine_deduct_wage`.
- **Luật đỏ:** thêm `training_cost_flat` (bồi thường chi phí đào tạo bằng số tháng lương cố định, Điều 62, Điều 40 K3) và tách `forfeit_wage_quit`. Còn 8 cờ (trước 7). Điều bị gán theo nội dung vi phạm thật, mỗi vi phạm là một `finding` riêng. **Ảnh hưởng gold set:** nếu cột `ai_luat_dau_ra` dùng "7 luật đỏ" thì cần ánh xạ lại cho cờ mới.
- **Điều khoản sửa đổi:** viết lại theo câu rồi kiểm lại (còn vi phạm, câu cụt, mất số liệu hợp pháp); không qua kiểm tra thì không hiển thị. Áp dụng cả cho bản sửa do LLM sinh.
- **Điều 21 BLLĐ:** 4 trạng thái `co`/`chua_day_du`/`thieu`/`khong_ap_dung`, thêm giới tính, địa điểm cụ thể, thời giờ nghỉ ngơi; `ppe` là "không áp dụng" cho việc văn phòng. Test `contract_qa_cases` đổi theo (kỳ vọng `ppe` thay đổi).
- **Phần mở đầu hợp đồng:** văn bản chỉ hết hiệu lực một phần không còn tự tạo cảnh báo.
- **Trích xuất:** `Party.id_number` tách khỏi `tax_id`; `duration` tính từ ngày; mỗi trường LLM bù bị cắt đúng chủ đề; `parse_vn_date` sửa lỗi "15 tháng 07 năm 2026" âm thầm thành ngày hôm nay.
- **Báo cáo:** `coverage.pham_vi`/`phat_hien` (độ phủ điều khoản không phải chất lượng phát hiện), `legal_as_of` (đối chiếu luật tại ngày ký), độ tin cậy theo chất lượng chứng cứ thay cho 0,9 cố định, `confidence_notes`. Chỉ thêm trường tùy chọn vào schema.
- **Giới hạn chưa đóng:** Điều 1 chưa được LLM chấm lại vì hết quota Gemini ngày; đường LLM mới kiểm bằng LLM giả; Điều bị quy tắc cờ critical vẫn bỏ qua LLM; phát hiện thiếu Điều 21 dựa trên mẫu câu; chưa có số liệu đo recall/precision.
## 2026-11-09: benchmark truy xuất pháp luật chung (dev)
- Đã chạy `coverage`, đóng băng `split` (commit `2a41124`, tag `legalqa-split-frozen`) và chạy dev cho `fts`, `vector`, `hybrid` với `--only-covered`. Không chạy test.
- **Không sửa code truy xuất, không sửa `norm_doc` / `article_from_path`.** Coverage thấp (772/3.196 câu tìm được) do văn bản gold hết hiệu lực (`status_flag=2`) hoặc chunk `is_effective=false` bị lọc, không do chuẩn hoá số hiệu. Chi tiết: `evaluation_results/legal_qa/PHAN_TICH_LOI_DEV.md`.
- Phát hiện chưa xử lý, chờ quyết định: FTS dùng `plainto_tsquery` (AND toàn câu) nên rỗng ở 50/216 câu và chen hit nhiễu vào rank 2 khi RRF; chunk mở đầu không có Điều chiếm chỗ trong top 10.
- Nguồn `data/dataset.csv` chưa xác định (xem `NGUON_DATASET.md`).

## 2026-11-09: khai báo trước 3 biến thể thử trên dev (legal QA)
Khai báo **trước khi cài đặt và trước khi chạy**. Chỉ thử đúng 3 biến thể dưới đây; **không thêm biến thể nào sau khi xem kết quả** (kể cả đổi trọng số, đổi `rrf_k`, đổi cách tách từ). Mọi biến thể là cờ cấu hình, mặc định giữ hành vi cũ, không xoá code cũ.

| Biến thể | Nội dung | Cờ (`app/core/settings.py`) |
|---|---|---|
| V1 | FTS dùng truy vấn OR: tách câu hỏi thành các từ `\w+` (không trùng), nối bằng `\|`, dùng `to_tsquery('simple', ...)` thay cho `plainto_tsquery` (AND). Không lọc stopword. | `legal_fts_query = "or"` (mặc định `"plain"`) |
| V2 | V1 + loại chunk không có Điều (path không có token `D<số>`, tức PREAMBLE, `article=None`) ngay trong SQL của cả vector và FTS (để top-k được lấp bằng chunk có Điều). | `legal_article_chunks_only = true` (mặc định `false`) |
| V3 | V2 + RRF có trọng số: vector 0,7, FTS 0,3 (`rrf_k=60` giữ nguyên). | `legal_rrf_weight_vector = 0.7`, `legal_rrf_weight_fts = 0.3` (mặc định 1,0 / 1,0) |

Cấu hình sẽ chạy (dev, `--only-covered`, n=216, cùng split đóng băng): `fts` cũ, `fts`+V1, `vector` (không đổi), `hybrid` cũ, `hybrid`+V1, `hybrid`+V2, `hybrid`+V3.

Quy tắc chọn, khai báo trước:
- Chọn biến thể (trong V1, V2, V3 ở mode hybrid) có **MRR@10 cao nhất** trên dev.
- Coi là "hơn vector rõ ràng" chỉ khi **khoảng tin cậy 95% bootstrap ghép cặp** của (MRR@10 biến thể − MRR@10 vector) trên cùng 216 câu **không chứa 0 và nằm phía dương**. Nếu không, ghi trung thực là không có biến thể nào hơn vector rõ ràng (khi đó biến thể chọn vẫn là biến thể MRR cao nhất để báo cáo, nhưng không tuyên bố cải thiện).
- Chưa chạy test. Chỉ chạy test một lần sau khi được duyệt, cho: `fts`, `vector`, `hybrid` cũ, biến thể được chọn.

Về dấu `*` (dirty) trong `RESULTS.md`: `git status` toàn repo luôn có file không liên quan (`docs/dfd.md`, báo cáo gemini, `.serena/`, ...). Không stash hay xoá chúng. `git_info()` sẽ chỉ tính dirty trên mã ảnh hưởng kết quả: `app/` và `evaluation/legal_qa_retrieval.py` (kể cả file chưa theo dõi), và ghi rõ phạm vi này vào `metrics.json`.

### Kết quả dev 3 biến thể (2026-11-09)
- Chạy 7 cấu hình trên dev `--only-covered` (n=216) tại commit `551e9e2`; bảng và so sánh ghép cặp: `evaluation_results/legal_qa/DEV_BIEN_THE.md`.
- Chọn **V3** (MRR@10 0,7112 cao nhất trong V1-V3). V3 không hơn vector rõ ràng (chênh +0,0088, CI95 [−0,0015; +0,0200]); hơn hybrid cũ (+0,0332, CI95 [+0,0180; +0,0504]).
- V3 (và mọi biến thể OR) chậm: median 3,9 s so với 0,25 s của hybrid cũ. Chưa xử lý, chưa đổi mặc định của ứng dụng.
- Không thêm biến thể thứ tư. Chưa chạy test.

### Chạy test (2026-11-09)
- Đã duyệt chạy test một lần cho `fts`, `vector`, `hybrid` cũ, `hybrid`+V3 (`--only-covered`, n=556).
- `fts`, `vector`, `hybrid` cũ chạy tại commit `ae9e230`. Lần chạy `hybrid`+V3 bị từ chối sau 1 giây vì khoá test đặt tên theo `mode` (`hybrid.lock` của hybrid cũ chặn nhầm cấu hình V3 chưa từng chạy trên test). Không có kết quả test nào của V3 bị bỏ đi.
- Sửa: khoá đặt tên theo `mode` + `variant` (biến thể `none` giữ tên cũ `<mode>.lock`). Không dùng `--rerun-test`, không xoá hay sửa file khoá nào, không đổi logic truy xuất. Thay đổi làm sau khi đã thấy kết quả test của 3 cấu hình kia nhưng không ảnh hưởng đến chúng; V3 chạy tại commit chứa sửa lỗi này (khác `ae9e230` chỉ ở tên khoá).
- Kết quả test (n=556): `evaluation_results/legal_qa/TEST_KET_QUA.md`. MRR@10: fts 0,0068; vector 0,6816; hybrid cũ 0,6420; hybrid+V3 0,6857. V3 − vector = +0,0042 (CI95 [−0,0061; +0,0139]), không hơn vector rõ ràng; V3 − hybrid cũ = +0,0437 (CI95 [+0,0290; +0,0571]).
- Mặc định của ứng dụng **chưa đổi** (V3 chậm ~4,2 s/truy vấn). Vì chưa đổi hành vi retrieval của ứng dụng nên chưa cần chạy lại RAG-only v04; nếu sau này bật V3 hoặc đổi sang vector-only thì phải chạy lại.

## 2026-11-09: chọn retrieval mặc định bằng RAG-only v04 (khai báo trước khi chạy)
Mục đích: kiểm tra "không làm hỏng" phần hợp đồng, **không phải bằng chứng chính**. v04 có nhãn nháp tổng hợp, n=34.

Hai cấu hình, chạy trong worker cách ly `contractlens-eval-01a154eb` (bản sao DB/Neo4j, không Gemini, `rag_only.py`), cùng commit, cùng ngày:
- (a) hiện tại: `LEGAL_RETRIEVAL_MODE=hybrid` (vector + FTS bằng RRF). Cờ V1-V3 giữ mặc định (tắt).
- (b) vector-only: `LEGAL_RETRIEVAL_MODE=vector` (cùng hàm `search()`, chỉ tắt nhánh FTS; ngưỡng tương đồng và nhánh còn lại giữ nguyên).
Hai lần chạy khác nhau duy nhất ở cờ này.

Số liệu chính để quyết định: **exact provision recall của `final_retrieval`** (`RETRIEVAL_METRICS.json`, trung bình trên 34 ca), đổi ra "số ca tương đương" = recall × 34.
- **Quy tắc:** nếu `recall(b) × 34 ≥ recall(a) × 34 − 1` (vector-only không thấp hơn hybrid quá 1 ca) thì **đổi mặc định ứng dụng sang vector-only** (`legal_retrieval_mode = "vector"`) và chạy pytest sau khi đổi. Ngược lại giữ nguyên `hybrid` và ghi lý do.
- Số liệu phụ, chỉ báo cáo, **không** tham gia quyết định: MRR, cross-document coverage, độ trễ, danh sách ca đổi điểm.
- Quy tắc không đổi sau khi xem kết quả. Nếu một trong hai lần chạy lỗi hoặc thiếu ca (không đủ 34/34 hoàn tất), dừng và báo cáo, không quyết định.
- Bối cảnh từ benchmark pháp luật chung (test, n=556): vector MRR@10 0,6816, hybrid cũ 0,6420, khác biệt có ý nghĩa; đây là lý do thử vector-only, không thay cho quy tắc trên.

### Kết quả RAG-only v04 và quyết định (2026-11-09)
- Chạy tại commit `087256a` (mã sạch), 34/34 mỗi cấu hình: exact provision recall 0,2990 cả hai; MRR 0,3000 cả hai; cross-document coverage hybrid 0,4461, vector 0,4608. Chi tiết và danh sách 6 ca đổi: `evaluation_results/reports/RAG_V04_HYBRID_VS_VECTOR.md`.
- Theo quy tắc khai báo trước (vector không thấp hơn hybrid quá 1 ca): **đổi mặc định sang vector-only** (`legal_retrieval_mode = "vector"`). Hoàn tác: `LEGAL_RETRIEVAL_MODE=hybrid`. pytest: 311 passed, 1 skipped.
- `evaluation/legal_qa_retrieval.py`: chế độ `--mode hybrid` nay tự đặt `legal_retrieval_mode=hybrid`, vì nếu không nó sẽ âm thầm chạy vector-only theo mặc định mới và benchmark hybrid mất ý nghĩa. Không ảnh hưởng kết quả test đã chạy (chạy khi mặc định còn là hybrid).
- Lưu ý: V3 (OR + chỉ chunk có Điều + RRF 0,7/0,3) vẫn tắt; không bật.

## 2026-11-09: bộ bơm lỗi hợp đồng (evaluation/injection)
- Bộ đóng băng ở `e268fcb`, tag `injection-frozen`, trước khi chạy hệ thống. `_FLAGS` có 8 luật đỏ (yêu cầu ghi 7) nên bộ gồm 80 ca (8 × 10). `data/demo_contracts` không có hợp đồng sạch nên nền được soạn mới (`base_contract.txt`).
- Rule-only (80 ca): precision 0,53, recall 0,40, F1 0,46, 14/40 ca hợp lệ bị báo nhầm. Recall bị chặn bởi thiết kế bộ ca (3/5 ca vi phạm cố ý viết khác mẫu regex). Báo cáo: `evaluation_results/injection/BAO_CAO.md`.
- Pipeline đầy đủ (Gemini): mới 2/48 ca mẫu, dừng vì hết quota ngày. Không có kết luận định lượng. Resume: `python -m evaluation.injection.run full`.
- Không sửa `app/agents/labor_red_flags.py`.

## 2026-11-09: judge cho bộ bơm lỗi đổi sang Groq (khai báo trước khi chạy)
- Lý do: quota Gemini ngày đã hết; người dùng cấp key Groq (biến `GROG_KEY`). Thêm provider qua `LLM_PROVIDER=groq`, model `openai/gpt-oss-120b`, nhiệt độ 0; mặc định ứng dụng vẫn là Gemini.
- 48 ca mẫu của bộ bơm lỗi chạy bằng **Groq (openai/gpt-oss-120b)**. Mỗi bản ghi trong `evaluation_results/injection/full/` có trường `llm`. Hai ca đã chạy bằng Gemini (OT-02, OT-08) chuyển sang `full_gemini_pilot/`, không trộn vào chỉ số.
- Cách chấm, mẫu, seed không đổi. Kết quả này là của Groq judge, không so sánh trực tiếp với run Gemini khác.
- Chạy thử 2 ca trước để tiết kiệm token; dừng khi gặp giới hạn.

## 2026-11-09: cấu hình demo mặc định chuyển sang Groq
- `LLM_PROVIDER` mặc định `groq`, model `openai/gpt-oss-120b` (`groq_model`), để demo dùng đúng cấu hình đã đánh giá ở bộ bơm lỗi (48 ca). Gemini vẫn dùng được: `LLM_PROVIDER=gemini` cùng `GEMINI_API_KEY`.
- Key Groq đọc từ `GROQ_API_KEY` hoặc `GROG_KEY`. `.env.example` chỉ có tên biến, không có key. README cập nhật.
- Nhãn nhà cung cấp trả về qua `get_providers()` hiển thị model đang dùng; id nội bộ `gemini` giữ nguyên để không đổi API.
- **Lưu ý:** run `gemini_full_laborscope_20261108` còn 19 ca chưa chạy; muốn tiếp tục phải đặt `LLM_PROVIDER=gemini`, nếu không sẽ chạy bằng Groq và làm lẫn cấu hình đánh giá.
- `settings_summary()` của harness đánh giá ghi thêm `llm_provider`, `groq_model`.

## 2026-11-09: bước quét luật cố định xét phủ định (injection_v2)
- Bộ `evaluation/injection_v2` (32 ca) viết và gắn tag `injection-v2-frozen` (`fab1cef`) **trước** khi sửa code. Kỳ vọng ghi trước: sửa được phủ định ngay trước cụm khóa (C1), không sửa được dạng khác (C2), có thể nuốt nhầm một số vi phạm thật (V2).
- `labor_red_flags.py`: quét dùng `_violates` (thay vì `pattern.search`) ở `check_labor_red_flags`, `_locate_clause`, `rewrite_clause`, danh sách câu vi phạm; cửa sổ phủ định dừng ở dấu chấm/xuống dòng. `matching_law_blurbs` (hỏi đáp) giữ nguyên vì khớp trên câu hỏi của người dùng.
- Kết quả rule-only (cũ → mới): TP 16→8, FP 16→8, FN 0→8; precision 0,50→0,50; recall 1,00→0,50; F1 0,67→0,50. Chi tiết `evaluation_results/injection_v2/BAO_CAO.md`. Kết quả ròng trên bộ này không tốt hơn; không chỉnh thêm sau khi xem số.
- Bộ 80 ca cũ không chạy lại.

## 2026-11-10: kiểm tra phủ định đưa vào cờ `RED_FLAG_NEGATION_CHECK`, mặc định TẮT
- Bản sửa ở `04f1e6c` thay thẳng hành vi quét. Nay nằm sau cờ cấu hình `red_flag_negation_check` (biến môi trường `RED_FLAG_NEGATION_CHECK`), **mặc định `false` = hành vi quét cũ**. Bật cờ cho đúng hành vi của `04f1e6c`.
- Lý do tắt mặc định: trên injection_v2, recall giảm 1,00 → 0,50 mà precision không đổi (0,50); cửa sổ phủ định 30 ký tự bỏ cả 8 báo nhầm nhưng cũng bỏ 8 vi phạm thật. Đây là công cụ sàng lọc, ưu tiên không bỏ sót hơn là ít báo nhầm.
- Kiểm tra sau khi đưa vào cờ (tính trực tiếp, không ghi đè file kết quả): cờ tắt cho TP/FP/FN = 16/16/0 và trùng từng ca với `rule_only_old.json`; cờ bật cho 8/8/8 và trùng `rule_only_new.json`.
- Test: `tests/unit/test_red_flags_negation.py` kiểm cả hai trạng thái (bật: 11 test như trước; tắt và mặc định: 4 test mới).

## 2026-11-10: lỗi `.agent-harness/HANDOFF.md` khi chạy judge
- **Giả thuyết ban đầu (model gpt-oss-120b tự gọi công cụ đọc file, Groq trả lỗi): không đúng.** Không thấy `tool_calls` hay mã lỗi HTTP nào; lỗi là `FileNotFoundError` của Python, ném ra trước khi lời gọi Groq được gửi.
- **Nguyên nhân thật:** file `C:\Users\Lenovo\AppData\Local\Temp\h2.py` (ngoài dự án, của việc khác) có dòng đầu `open(".agent-harness/HANDOFF.md")`. Khi chạy script nằm trong thư mục Temp (`python /tmp/e2e.py`), thư mục Temp thành `sys.path[0]`, nên `import h2` (gói HTTP/2 mà httpx nạp khi tạo client) chạy nhầm file đó. Tái hiện trực tiếp: `import sys; sys.path.insert(0, TEMP); import h2` ném đúng lỗi này, còn không có Temp trong đường dẫn thì `import h2` ra gói thật. Chỉ các lời gọi tạo client HTTP/2 bị ảnh hưởng (trích xuất dự phòng và Điều 1, nơi duy nhất cần LLM với hợp đồng demo).
- **Không đổi mã để "tắt tool"**: không có tool nào được truyền cho Groq (`ChatGroq` không gọi `bind_tools`). Đã thêm log thô (`RawResponseLog` trong `app/agents/llm_client.py` và traceback ở `chat_completion`) để lần sau thấy ngay `tool_calls`, thân phản hồi HTTP và traceback nếu lỗi thật của Groq xảy ra.
- **Chạy qua API 5 lần liên tiếp** (API chạy ở máy chủ, cổng 8011, cùng DB; `scripts/api_e2e.py`): Điều chưa kiểm mỗi lần = 0, 0, 0, 0, 0 (5/5 Điều đã kiểm; 6, 5, 6, 6, 6 rủi ro; 11 đến 23 giây mỗi lần). Không có lần nào thấy lỗi.
- **Tái hiện lỗi cũ**: chạy script từ thư mục Temp, 4 lần liên tiếp đều có 1 Điều chưa kiểm cùng lỗi trên; cùng script chạy từ thư mục khác thì 0 chưa kiểm.
- **Cách tránh:** đổi tên hoặc xóa `h2.py` trong Temp, hoặc không đặt script chạy trong Temp. Tôi không xóa file đó (ngoài dự án).
- **Lệnh chạy lại từ PowerShell thường:**
  ```
  cd D:\contract-agent
  $env:PYTHONUTF8 = "1"
  Start-Process python -ArgumentList "-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8011" -WindowStyle Hidden
  # đợi khoảng 1 phút cho bge-m3 khởi động, rồi:
  python scripts\api_e2e.py http://127.0.0.1:8011 5
  # tái hiện nguyên nhân:
  python -c "import sys; sys.path.insert(0, r'$env:TEMP'); import h2"
  ```
  Dừng API: `Get-CimInstance Win32_Process | ? { $_.CommandLine -match 'uvicorn.*8011' } | % { Stop-Process -Id $_.ProcessId -Force }`.
- **Phát hiện kèm theo:** `requirements.txt` thiếu `langchain-groq` (đã thêm `langchain-groq==1.1.2`). Container `contractlens-api-1` đang chạy được tạo trước đó nên chưa có gói này và chưa có biến `GROG_KEY`; muốn demo Docker dùng Groq phải dựng lại: `docker compose up -d --build api`. Tôi chưa dựng lại vì nó thay stack đang chạy của bạn.
- **Tác dụng phụ của 5 lần chạy API:** tạo 1 tài khoản thử `e2e-*@example.com` và 5 bản ghi hợp đồng thử trong DB dự án (cổng 5433). Chưa xóa.

## 2026-11-11 chốt deadline
- **P0-A1 (git):** commit `6909191` gồm chương 5 (sửa mô tả 93 câu nhiều dòng nhãn; commit pipeline 48 ca ở bảng 5.9; thêm mối đe doạ "lần chạy 48 ca không gắn commit sạch" ở 5.10; Điều 17 khoản 2 sửa thành khoản 1), `BASE_CONTRACT_FLAGS.md` (cùng sửa Điều 17) và `docs/bo_test_hoi_dong/` (BO_TEST_HOI_DONG.md, REVIEW_BO_TEST_HOP_DONG.csv). Các sửa này không động đến `cases.jsonl` hay kết quả đo.
- **P0-A2/3:** `docs/dfd.md` (bản viết lại theo mã hiện tại) được commit theo quyết định của tác giả (`d389d0e`); `CLAUDE.md` đưa vào `.gitignore` (`6a97469`).
- **P0-A4 (kiểm tra trước push):** trong 25+ commit chưa đẩy không có `.env`, key hay token (chỉ có tên biến trong `.env.example`/README), không có dữ liệu hợp đồng thật; file >5 MB duy nhất là `tests/fixtures/legal_qa.jsonl` (15 MB, test cần).
- **P0-A5:** `git push origin main --tags` đã chạy với sự cho phép của tác giả; `git status -sb` không còn "ahead". Tag `defense-freeze` vẫn ở `be89669` (trước các commit docs sau đó).
- **P0-B (Docker):** `docker compose up -d --build api` (một lần, thành công). Image mới có `langchain-groq 1.1.2`, container có biến `GROG_KEY` (chỉ kiểm tên), `LLM_PROVIDER` không đặt nên dùng mặc định `groq`; `get_providers()` trả nhãn `Groq openai/gpt-oss-120b`. `/health` trả 200. Tác dụng phụ: compose tạo lại container `contractlens-postgres-1` (volume `contractlens_pgdata` giữ nguyên; dữ liệu còn).
- **P0-C (e2e trên Docker, cổng 8010):** `scripts/api_e2e.py` thêm bước hỏi đáp. Lần đầu dùng câu hỏi riêng của hợp đồng ("thời hạn và ngày trả lương"): phân tích 3/3 đạt (0 Điều chưa kiểm) nhưng hệ thống hỏi lại ngày trả lương (`needs_clarification`), không có trích dẫn. Đổi sang câu hỏi pháp lý ("nghỉ phép năm") rồi chạy lại 3 lần: 3/3 đạt, 0 chưa kiểm, 6 cờ mỗi lần, 15 đến 16 giây, QA có trích dẫn Điều (Điều 113 BLLĐ, Điều 23 NĐ 27/2014). Việc đổi câu hỏi được ghi rõ ở đây; cả hai bộ 3 lần đều được báo.
- **P1-C (test):** `pytest tests/unit tests/evaluation` trên máy: 331 passed, 1 skipped, 53 giây (khớp con số trong chương 5.8). Trong container api không chạy được: image không chứa thư mục `tests/` và `evaluation/`, và thử chép vào container không thành; không sửa image chỉ để chạy test.
- **P1-A (đối chiếu số liệu):** thêm `evaluation/check_chapter_numbers.py` (không nằm trong `app/`), sinh `evaluation_results/reports/DOI_CHIEU_SO_LIEU_CHUONG5.md`. Kết quả: 172 số, 171 khớp, 1 lệch. Chỗ lệch: mục 5.5.3 nói "trung bình 5,4 Điều khác bị gắn cờ mỗi ca", nhưng 5,4 tính cả cờ cấp toàn văn (ref rỗng, nghĩa là Điều 21 thiếu nội dung); chỉ tính Điều có số thì trung bình là 4,4. Tác giả đã duyệt (11/11/2026): chương mục 5.5.3 sửa thành "trung bình 4,4 Điều có số mỗi ca; 5,4 nếu tính cả cờ ở cấp toàn văn", không sửa chỗ khác; script đối chiếu cập nhật theo, chạy lại 172/172 khớp. Ghi chú làm tròn, không tính là lệch: 15/24 = 62,5% chương ghi 62%.
- **P1-B (dọn DB thử, cổng 5433):** sau khi tác giả đồng ý, xóa trong một transaction 7 tài khoản `e2e-*@example.com` cùng 15 hợp đồng, 90 chunk (cascade), 91 checkpoint, 510 checkpoint_writes, 106 checkpoint_blobs và 6 bản ghi `store` (qa_memory) gắn với các hợp đồng đó. Không có tài khoản `rag-eval-*`. Giữ `user@gmail.com`, `pooltest@example.com`. Tạo tài khoản demo sạch `demo.defense@example.com` với 1 hợp đồng demo đã phân tích (0 Điều chưa kiểm, 6 cờ); mật khẩu chỉ báo trong tin nhắn, không ghi vào repo. File .docx đã upload trong volume `uploads` không xóa.
- **P2-A (dự phòng demo):** thêm `docs/DEMO_CHECKLIST.md` (lệnh khởi động, kiểm tra key Groq còn hạn mức không in key, chuyển sang `LLM_PROVIDER=gemini`, bản ghi dự phòng, nhắc không chạy script từ thư mục Temp) và 4 ảnh chụp giao diện thật bằng tài khoản demo trong `docs/demo_backup/` (danh sách hợp đồng, kết quả phân tích, Điều bị cờ kèm căn cứ luật, hỏi đáp có trích dẫn). Lệnh kiểm tra hạn mức đã chạy thử: HTTP 200.
- **P2-B (README):** thêm mục "Đánh giá" trỏ tới chương 5, `docs/bo_test_hoi_dong/`, `evaluation_results/`; nêu cấu hình được đánh giá (vector-only, judge Groq gpt-oss-120b, `RED_FLAG_NEGATION_CHECK` tắt). Dòng "227 passed" ở mục Test của README đã cũ (lệnh khác, `tests --ignore=tests/integration`); chưa sửa vì chưa chạy lại lệnh đó.
- **Tag:** `defense-freeze` (`be89669`) = bản chốt chương lần 1, giữ nguyên, không force-push. `defense-final` = bản nộp (commit cuối sau khi chốt số liệu chương 5.5.3 và đối chiếu 172/172).

## 2026-11-15 bỏ Neo4j khỏi stack mặc định
- **Đo trước khi bỏ:** `rag_only` (34 ca, 0 lần gọi model, kho luật không đổi) trên bản sao eval với 3 giá trị `LEGAL_EXPAND_BACKEND`: `evaluation_results/runs/rag_expand_{neo4j,postgres,both}_20261115/`. Final R@1/R@3/R@5/MRR trùng nhau (0,142/0,230/0,270/0,300); R@10 và coverage: neo4j 0,299, postgres và both 0,314 (khác duy nhất ở TEMP-004). Trung vị thời gian truy xuất: neo4j ~774 ms, postgres ~570 ms. Neo4j trả nhiều `related_docs` hơn (đi 2 bước) nhưng không thêm evidence gold nào.
- **Thay đổi:** mặc định `LEGAL_EXPAND_BACKEND=postgres`; container chỉ tạo `Neo4jGraphRepository` khi backend là `neo4j`/`both`; ingest bỏ qua ghi đồ thị khi không có Neo4j. Service `neo4j` trong `docker-compose.yml` chuyển vào profile `neo4j`, `api` không còn phụ thuộc nó. Code Neo4j, `schema.cypher`, script restore giữ nguyên để bật lại được.
- **Lưu ý số liệu:** chương 5 và các lần chạy trước 15/11 đo với `neo4j`; không chạy lại, không sửa số chương 5.
- Volume `contractlens_neo4jdata` và `contractlens_eval_20261019_01a154eb_neo4jdata` chưa xóa (đã xóa ở mục kế tiếp).

## 2026-11-15 gỡ hẳn Neo4j
- Sau bước trên, tác giả quyết định gỡ hẳn. GraphRAG expand giờ chỉ chạy trên Postgres: `LegalGraphRag._expand` gọi `PgLegalChunkRepository.expand_paths` (ltree cho anh em/tổ tiên/khoản cha, `legal_document_relations` cho văn bản liên quan và văn bản bãi bỏ/thay thế). Hành vi bằng cấu hình `postgres` đã đo ở `rag_expand_postgres_20261115`.
- **Code đã xoá:** `app/infrastructure/neo4j/`, port `GraphRepository`, tham số `graph` của `LegalGraphRag`, `bind_retrieval`, `IngestLegalDocument` (cùng `graph_nodes` của `execute`) và `AppContainer`; setting `NEO4J_*`, `SCHEMA_CYPHER_PATH`, `LEGAL_EXPAND_BACKEND`; `schema.cypher`, `schemas/empty/contractlens_neo4j.cypher`, `scripts/restore_neo4j.{ps1,sh}`, `docs/neo4j-graphrag.puml`; thư viện `neo4j` trong `requirements.txt`; service, biến môi trường và volume `neo4j` trong `docker-compose.yml` và `evaluation/docker-compose.eval.yml`.
- **Đánh giá:** `rag_only.py`, `runtime_adapter.py`, `run_eval.py` bỏ graph; `audit.py` đếm cạnh văn bản từ `legal_document_relations` thay cho Neo4j (cùng định dạng output). Settings ghi vào `execution_metadata.json` không còn `legal_expand_backend`; các run từ nay đều là Postgres.
- **Tài liệu và slide** viết lại theo hệ thống hiện tại: README, AGENTS.md, ARCHITECTURE, CODEBASE_MAP, CODING_STANDARDS, PROJECT_TECHNICAL_DOCUMENTATION, tech-stack, dfd.md + các `dfd/*.puml`, `diagrams/system-architecture.md`, `schemas/empty/README.md`, `evaluation/README.md`, `evaluation/HANDOFF_CONTEXT.md`, slide HTML và PPTX trong `docs/presentations/` (slide "PostgreSQL & Neo4j" thành "PostgreSQL cho GraphRAG", kèm số đo so sánh). Bản ghi lịch sử (nhật ký này, report các run cũ, REFACTOR_PLAN, log test) giữ nguyên vì chúng đúng tại thời điểm chạy.
- Test: `pytest tests/unit tests/evaluation` 344 passed, 1 skipped. Chạy lại `rag_only` trên code đã gỡ (`evaluation_results/runs/rag_postgres_only_20261115/`): final R@1/R@3/R@5/R@10/MRR/coverage = 0,142/0,230/0,270/0,314/0,300/0,314, trùng run `rag_expand_postgres_20261115`; 34/34 ca, 0 lần gọi model, kho luật không đổi.
- **Docker:** theo đồng ý của tác giả, đã xóa container `contractlens-neo4j-1`, `contractlens-eval-01a154eb-neo4j-1`, volume `contractlens_neo4jdata`, `contractlens_eval_20261019_01a154eb_neo4jdata` (mỗi volume ~2,3 GB) và image `neo4j:5`. Không thể khôi phục; dữ liệu đồ thị vốn là bản sao dẫn xuất của Postgres.

## 2026-11-15: giảm báo nhầm của judge và luật cố định (sau cờ, mặc định TẮT)
- **Nguồn:** phân tích lỗi theo bước trên kết quả đã có, `evaluation_results/reports/PHAN_TICH_LOI_THEO_BUOC.md`. 15 FP của lần 48 ca: 6 do regex (Điều bị regex cờ critical không qua judge), 7 do judge gắn warning cho nội dung "thiếu / chưa rõ", 2 do judge kết luận sai.
- **`JUDGE_FINDING_TYPES`** (`judge_finding_types`): thêm vào prompt judge quy tắc "hợp đồng không bắt buộc chép lại luật", "thiếu chỉ là vấn đề khi thuộc Điều 21 khoản 1", "đối chiếu loại HĐ trước khi áp số liệu", và trường `loai` (`vi_pham`/`thieu_noi_dung`/`gop_y`/`khong_co`). Phát hiện không phải `vi_pham` được giữ với severity mới `info` (giao diện: "Góp ý"), không tính vào số rủi ro. `RiskItem.finding_type` mới (tuỳ chọn).
- **`RED_FLAG_LLM_VERIFY`** (`red_flag_llm_verify`): Điều bị regex cờ critical vẫn gửi judge kèm gợi ý luật nghi vi phạm. Judge xác nhận thì chỉ giữ cờ regex (không thêm cờ trùng); judge không xác nhận thì cờ regex hạ xuống `info` kèm lý do trong `confidence_notes`; judge lỗi thì giữ cờ regex như cũ và không tính "chưa kiểm".
- **Cả hai cờ tắt mặc định**: hành vi ứng dụng và cấu hình đã đánh giá ở chương 5 không đổi. Schema thêm giá trị `info` (cả `RiskItem` và `RiskFinding`); báo cáo xuất có thêm khoá `info` trong `findings_by_severity`.
- **Chưa đo.** Không chạy lại bộ 48/80 ca để tuyên bố cải thiện, vì phân tích lỗi đã làm trên chính các ca đó. Muốn bật mặc định phải: viết bộ ca mới (gợi ý `injection_v3`, nhiều hợp đồng nền đã kiểm sạch Điều 21), đóng băng bằng tag, ghi trước quy tắc chấp nhận, rồi chạy cờ tắt và cờ bật trên cùng bộ, cùng judge.
- Test: `tests/unit/test_rule_llm_verify.py` (4 test, cả hai trạng thái cờ) và 7 test mới trong `tests/unit/test_risk_flagger.py`. `pytest tests/unit tests/evaluation`: 342 passed, 1 skipped. `vite build` thành công.

## 2026-11-15: bộ ca injection_v3 và quy tắc chấp nhận (khai báo trước khi chạy)
- Bộ mới `evaluation/injection_v3` (48 ca = 8 luật × 3 vi phạm + 3 hợp lệ, trên 3 hợp đồng nền A/B/C đủ Điều 21) để đo `JUDGE_FINDING_TYPES` + `RED_FLAG_LLM_VERIFY`. Thiết kế, cách chấm và giới hạn: `evaluation/injection_v3/README.md`.
- **Quy tắc:** chạy `off` và `on` (cả hai cờ cùng tắt/bật), cùng commit, cùng judge Groq `openai/gpt-oss-120b`. Bật cờ mặc định khi và chỉ khi trên đủ 48/48 ca ở cả hai cấu hình: `FP(on) ≤ FP(off) − 3` và `FN(on) ≤ FN(off) + 1`. Thiếu ca thì không quyết định. Không đổi quy tắc sau khi xem kết quả.
- Chưa chạy `full`. Sẽ gắn tag `injection-v3-frozen` trước khi chạy. Khai báo: ca do cùng mô hình viết hai cờ soạn, sau khi xem phân tích lỗi, nên bộ đo việc sửa các kiểu lỗi đã biết trên văn bản mới, không đo tỷ lệ trên hợp đồng thực tế.

## 2026-11-15: rà soát trước khi chạy injection_v3 (sau tag `injection-v3-frozen`)
- Không đổi `bases/`, `cases.jsonl`, `contracts/`, cách chấm hay quy tắc chấp nhận (`build` chạy lại cho đúng các file cũ).
- `RED_FLAG_LLM_VERIFY`: cờ regex bị judge bác nay hạ cả `findings[].severity` xuống `info` (trước chỉ hạ mức của RiskItem, giao diện có thể vẫn hiện finding là critical).
- `coverage.phat_hien`: `so_rui_ro` và số Điều có rủi ro không tính mục `info`. Khi cờ tắt không có mục `info` nên không đổi.
- `JUDGE_FINDING_TYPES`: thêm vào prompt câu "không đủ căn cứ để kết luận vi phạm thì không dùng vi_pham", vì prompt gốc vẫn bảo dùng warning khi thiếu căn cứ (hai chỉ dẫn mâu thuẫn).
- `evaluation/injection_v3/run.py` (chỉ phần chạy, không phần chấm): gọi `bind_retrieval` bằng tham số tên, không truyền `graph` (đúng với nhánh bỏ Neo4j đang làm, mặc định `LEGAL_EXPAND_BACKEND=postgres`); từ chối chạy `full` khi `app/` hoặc `evaluation/injection_v3` có thay đổi chưa commit; mỗi bản ghi lưu thêm cấu hình (`settings`).

## 2026-11-24: phân tích rủi ro lấy luật theo chủ đề, tách "vi phạm" với "thiếu nội dung" (contract_eval_v1, v1.2)
- `app/agents/risk_flagger.py`: `_retrieve_legal` dùng lại `augment_legal_evidence` của QA (chỉ mục chủ đề BLLĐ 2019), nên điều khoản lao động có chủ đề đã biết được đối chiếu với đúng Điều luật thay cho kết quả vector. Khi ngữ cảnh có Điều lấy theo chủ đề, prompt judge thêm phần phân loại (`vi_pham` / `thieu_noi_dung` / `gop_y`) và chỉ `vi_pham` được giữ critical/warning; các trường hợp khác giữ hành vi cũ theo cờ `JUDGE_FINDING_TYPES` (vẫn tắt mặc định).
- Chọn trên dev, đo một lần trên phần test đóng băng của contract_eval_v1 (`evaluation_results/runs/contract_eval_v1_20261124`, 115 ca phát hiện): báo nhầm trên ca near-miss 0,51 → 0,10 (chênh lệch theo cặp −0,41, CI95 [−0,55; −0,27]; 21 ca hết báo nhầm, 1 ca mới), precision 0,72 → 0,93, recall 0,98 → 0,95 (bỏ sót 3 ca, cùng luật bồi hoàn đào tạo theo số tháng lương bị xếp `gop_y`), F1 0,83 → 0,94.
- Truy xuất luật của đường phân tích (R@5, vector) 0,54 → 0,90; trích đúng Điều gold khi phát hiện 0,60 → 0,85. QA không đổi code; chênh lệch QA theo cặp nằm trong dao động (correctness −0,01, CI95 [−0,04; 0,02]). Báo cáo: `docs/bo_test_hoi_dong/KET_QUA_BO_TEST_V1_2.md`.
- Đánh giá: Giai đoạn A đo đường phân tích qua đúng `_retrieve_legal`; `score check` nhận số âm trong bảng. Chi tiết và quyết định: `evaluation/contract_eval_v1/DECISIONS.md` (mục v1.2).
- Test: thêm `test_topic_anchor_replaces_context_and_enables_finding_types`; `pytest tests/unit` 343 passed, 1 skipped.

## 2026-11-24: bộ test mới contract_eval_v2 (chưa từng dùng) và kết quả v1.2 trên đó
- Bộ mới `evaluation/contract_eval_v2`: 3 hợp đồng lao động nền + 48 biến thể (12 luật × V1/V2/C1/C2; 6 họ luật cũ viết lại, 6 luật mới) do một tác tử độc lập soạn; câu T3 viết lại thành "có Điều nào trái quy định pháp luật lao động không". Nhãn: hội đồng 3 phòng Claude Opus 5.5 nhất trí 51/51, khớp nhãn dựng 51/51; quarantine 0. Đóng băng bằng SHA-256 trước khi chạy hệ thống. Quyết định ghi trước: `evaluation/contract_eval_v2/DECISIONS.md`.
- `evaluation/contract_eval_v1/{build,verify,run,score,ai_panel}.py` đọc thư mục dữ liệu từ `CONTRACT_EVAL_DATA` (mặc định v1, kết quả v1 không đổi).
- v1.2 trên v2 (một lần): phát hiện F1 0,75, báo nhầm trên ca hợp lệ 0,25, luật mới F1 0,67; QA correctness 0,57, T3 kết luận khớp 0,49. Báo cáo: `docs/bo_test_hoi_dong/KET_QUA_BO_TEST_V2.md`.

## 2026-11-24: sửa câu hỏi cả hợp đồng và bảng chủ đề luật (rút từ phân tích lỗi contract_eval_v2)
- `qa_evidence`: bảng chủ đề BLLĐ mở rộng (thời giờ làm việc 105, kỳ hạn trả lương 97/95/94, ngày nghỉ 113/111/115, Điều 35 cho chấm dứt, Điều 124 ở kỷ luật), nhiều chủ đề theo tiêu đề Điều; `augment_legal_evidence` nhận `articles`/`limit`. Phát hiện rủi ro dùng chung bảng này.
- `qa_agent`: câu hỏi về cả hợp đồng đọc mọi Điều (`list_clauses` mới ở kho hợp đồng) cùng luật theo chủ đề của từng Điều, `QA_WHOLE_CONTRACT_NOTE`, nhãn `[CẤM]` cho khoản dưới tiêu đề cấm. Tốn khoảng 4,6 lần token và 3,5 lần độ trễ cho loại câu hỏi này.
- Đo trên 80 câu (dev v1 + injection_v3, baseline = tắt định tuyến): kết luận khớp validation 0,60 → 0,85 (CI95 chênh 0,13–0,40), dev 0,63 → 0,97. Số validation không độc lập (đã xem lỗi của nó khi chỉnh); chưa đo trên bộ mới. Chi tiết: `evaluation/contract_eval_v2/DECISIONS.md`.
- Test: `tests/unit/test_qa_whole_contract.py` (4 test), thêm test bảng chủ đề; `pytest tests/unit` 348 passed, 1 skipped.

## 2026-11-24: bỏ bước kiểm chứng bản nháp của QA (`_review_qa_result`)
- Theo quyết định của tác giả (chi phí: lần gọi LLM thứ hai gửi lại toàn bộ ngữ cảnh, khoảng một nửa token và độ trễ mỗi câu có `topic_anchor`). QA nay gọi model một lần mỗi câu. Bước này thêm ở v4 (7d0c599) cùng nhiều thay đổi khác nên đóng góp riêng chưa từng được đo và không đo trước khi bỏ.
- Số đo QA ghi trước ngày này (v1.1, v1.2, v2, `whole_contract_round`) được đo khi còn bước kiểm chứng; chưa đo lại với mã hiện tại. `evaluation/contract_eval_v2/review_round.py` (v4 cũ) không còn chạy được, giữ làm hồ sơ.
