# Prompt Architecture — ContractLens (Vietnam Legal AI)

*Ngày: 2026-08-03. SoT code: `app/core/prompts.py`.*

---

## 1. Đánh giá kiến trúc prompt hiện tại (trước refactor)

Bốn prompt độc lập (OCR / Extraction / Clause Risk / QA), viết chủ yếu bằng **tiếng Anh**, output field thì yêu cầu tiếng Việt.

| Thành phần | Có? | Nhận xét |
|------------|-----|----------|
| Role | Có, rời rạc | Mỗi prompt tự định nghĩa; không share taxonomy |
| Goal | Có | Rõ nhiệm vụ nhưng lẫn với constraints |
| Context | Có | Placeholders đủ cho code |
| Constraints | Có nhưng lặp | “DO NOT fabricate” copy giữa Risk & QA |
| Output Format | Có | JSON schema ổn với parser hiện tại |
| Reasoning Guidance | Yếu | Không ép “kết luận trước”; dễ sinh văn AI dài |
| Style Guide chung | **Không** | Thuật ngữ / severity / citation lệch nhẹ giữa agents |

**Kết luận:** Đủ cho prototype; **chưa production** về UX tư vấn VN, nhất quán, và khả năng bảo trì.

---

## 2–4. Điểm yếu · Mức độ · Nguyên nhân

| ID | Điểm yếu | Severity | Nguyên nhân / hậu quả |
|----|----------|----------|------------------------|
| P1 | Không có GLOBAL rules | **Critical** | Lặp instruction; sửa 1 chỗ phải sửa 4 prompt → lệch hành vi |
| P2 | Prompt tiếng Anh → output tiếng Việt | **High** | Dễ “dịch máy”, thuật ngữ pháp lý VN không tự nhiên |
| P3 | Không ép cấu trúc Kết luận→Lý do→Căn cứ→Khuyến nghị | **High** | UX nặng, giống AI reasoning |
| P4 | Recommendation cho phép chung chung | **High** | “Sửa cho phù hợp” = vô dụng với user |
| P5 | Severity mô tả dài, không taxonomy dùng chung | **Medium** | critical/warning/ok có thể lệch giữa Risk & messaging |
| P6 | QA “keep concise” quá mơ hồ | **Medium** | Model vẫn sinh đoạn 300–500 chữ |
| P7 | Extraction schema comment tiếng Anh trong JSON | **Low** | Nhiễu; tăng token không tạo giá trị UX |
| P8 | OCR lẫn “tool” narrative dài | **Low** | Đủ dùng; có thể gọn hơn |
| P9 | Không tách grounding vs style vs task | **High** | Khó scale khi thêm agent (calculator, verifier) |
| P10 | Human QA template không đánh dấu section rõ | **Medium** | Model dễ trộn contract/legal/question |

---

## 5. Hướng cải thiện

1. **Tiếng Việt làm ngôn ngữ instruction** cho mọi agent hướng user.  
2. **`GLOBAL_*` layers** + task prompt mỏng.  
3. **Style cứng:** kết luận trước, bullet, một ý/đoạn, cấm lặp.  
4. **Recommendation bắt buộc cụ thể** (+ gợi ý câu «…» khi được).  
5. **Giữ nguyên JSON field names** để không phá `risk_flagger` / `qa_agent` / `clause_parser`.  
6. OCR **không** gắn full legal GLOBAL (tránh nhiễu); chỉ nhiệm vụ phiên âm.

---

## 6. Kiến trúc mới (đã implement trong `prompts.py`)

```
GLOBAL_GROUNDING
GLOBAL_STYLE
GLOBAL_CITATION
GLOBAL_SEVERITY
        ↓ compose
EXTRACTION_PROMPT   (grounding + task)
CLAUSE_RISK_PROMPT  (full global + task)
QA_SYSTEM_PROMPT    (grounding + style + citation + task)
QA_HUMAN_TEMPLATE   (section headers rõ)
```

Export `GLOBAL_SYSTEM_RULES` = ghép 4 block global (để docs/agent khác tái sử dụng).

Placeholders **không đổi:**  
`{contract_text}` `{clause_number}` `{clause_title_suffix}` `{clause_text}` `{clause_summary}` `{legal_context}` `{contract_context}` `{legal_context}` `{question}`.

---

## 7. Vì sao prompt mới tốt hơn

| Trước | Sau |
|-------|-----|
| 4 silo tiếng Anh | 1 style guide + task mỏng tiếng Việt |
| “Keep concise” mơ hồ | Cấu trúc Kết luận / Lý do / Căn cứ / Khuyến nghị |
| Recommendation tùy nghi | Bắt buộc cụ thể + «câu đề xuất» |
| Severity lặp lại trong Risk | `GLOBAL_SEVERITY` một nguồn |
| Citation mô tả dài | Một block citation dùng chung Risk + QA |
| Sửa UX phải đụng 4 file logic | Sửa `GLOBAL_STYLE` một lần |

---

## 8. Ví dụ output cùng một điều khoản

**Giả định Điều 8 — Đơn phương chấm dứt:**  
*“Bên A được đơn phương chấm dứt hợp đồng bất kỳ lúc nào mà không cần báo trước và không bồi thường.”*  
Ngữ cảnh luật (rút gọn): `[45/2019/QH14 | C3.D35.K1]` quy định thời hạn báo trước khi đơn phương chấm dứt HĐLĐ.

### Output kiểu cũ (minh họa — dài, kết luận muộn)

> Sau khi phân tích kỹ lưỡng điều khoản trong mối liên hệ với các quy định pháp luật liên quan, có thể nhận thấy rằng việc cho phép một bên chấm dứt hợp đồng mà không cần thông báo trước có thể tiềm ẩn nhiều rủi ro pháp lý cũng như ảnh hưởng đến quyền lợi của bên còn lại. Theo tinh thần của pháp luật lao động Việt Nam, việc đơn phương chấm dứt thường gắn với nghĩa vụ báo trước… (tiếp tục dài)… Do đó khuyến nghị xem xét sửa đổi điều khoản cho phù hợp với quy định pháp luật hiện hành.

### Output kiểu mới (đúng schema + style)

```json
{
  "issue": "Kết luận: Điều khoản cho phép đơn phương chấm dứt không báo trước và không bồi thường — rủi ro/vi phạm cao so với quy định bắt buộc về báo trước trong ngữ cảnh luật.\nLý do:\n- HĐ trao quyền tuyệt đối cho một bên, mất cân bằng.\n- Ngữ cảnh luật yêu cầu thời hạn báo trước khi đơn phương chấm dứt.",
  "severity": "critical",
  "legal_basis": "45/2019/QH14 | C3.D35.K1 — thời hạn báo trước khi đơn phương chấm dứt HĐLĐ",
  "recommendation": "- Bổ sung nghĩa vụ báo trước đúng thời hạn luật định.\n- Xóa cụm «không bồi thường» nếu trái quy định bắt buộc trong ngữ cảnh.\n- Gợi ý sửa: «Bên A chỉ được đơn phương chấm dứt khi đúng lý do luật định và đã báo trước theo [thời hạn]; trường hợp trái luật phải bồi thường theo quy định.»"
}
```

**Khác biệt UX:** user đọc 5–10 giây là nắm kết luận + việc cần làm; có căn cứ trích dẫn kiểm chứng được.

---

## Production readiness

| Hạng mục | Trạng thái sau refactor |
|----------|-------------------------|
| Consistency terminology / severity / citation | Đạt (GLOBAL) |
| UX tư vấn VN | Đạt (style + tiếng Việt) |
| Schema tương thích code | Đạt (giữ field) |
| Structured output Gemini native | Chưa (vẫn parse JSON thủ công — backlog kỹ thuật, không phải prompt) |
| Delimiter chống prompt injection trong context | Một phần (section headers); nên bổ sung wrapper XML ở tầng agent |
| Versioning prompt trong DB | Chưa — ghi nhận backlog |

**Verdict:** Prompt layer **sẵn sàng dùng production nội bộ / demo mạnh**; còn thiếu kỹ thuật kèm (structured output, injection delimiters, prompt version) ở tầng agent/infra.

---

## Vận hành

- Khi đánh giá từng Điều, bối cảnh công việc được đưa vào prompt dưới thẻ dữ liệu hợp đồng để model không tự chọn nhóm thử việc. Prompt phân biệt vấn đề đã rõ với phần còn thiếu điều kiện, không tự thêm nghĩa vụ như công chứng bản sao hoặc hậu quả pháp lý chưa có trong trích đoạn. Các anchor ghép toàn Điều hiển thị path thật của từng khoản; backend ground theo chunk nguồn tương ứng và kiểm tra cả quote đã chuẩn hóa khoảng trắng.

- Đầu vào OCR có thể sai chữ/số. Extraction giữ nguyên nguồn và trả null cho ngày hỏng; backend loại năm chỉ có 3 chữ số và ngày LLM không có trong nguồn. Clause Risk không coi lỗi nhận dạng là vi phạm, không đoán tỷ lệ/tên bên và không bắt buộc bản sửa toàn văn khi nội dung hoặc căn cứ chưa rõ. Đây là ràng buộc prompt, không bảo đảm model luôn tuân thủ; backend hạ confidence xuống tối đa 0.45 nếu không có trích đoạn luật nhất quán kèm vị trí đã xác minh. Cần kiểm tra lại đầu ra LLM trên dữ liệu thực khi đổi prompt/model.

- Sửa văn phong / grounding → chỉ sửa `GLOBAL_*` trong `prompts.py`.  
- Sửa schema JSON task → sửa `_…_TASK` tương ứng; cập nhật parser nếu đổi tên field.  
- Sau khi đổi: `docker compose restart api` (bind-mount `app/`).

## Tranh luận và đề xuất sửa

`QA_COLLABORATION_NOTE` bổ sung cho system prompt QA/revision khi có context cuộc trò chuyện: góc nhìn bên A/bên B/trung lập, yêu cầu phản biện và cấu trúc `proposals`. Ngữ cảnh báo cáo lấy từ snapshot trên server, bọc `fence` và vẫn đi qua masking trước LLM. Đề xuất phải là toàn văn một Điều; server tự lấy câu chữ nền và xác minh vị trí. Ngưỡng số trong đề xuất có cấu trúc cũng dùng bộ kiểm tra `_unsupported_revision_quantities`, giữ giới hạn generate retry hiện có. Câu trả lời thường không có lượt LLM kiểm chứng phụ; người dùng biên tập/chọn áp dụng mới gọi kiểm tra câu chữ trên bản hiện hành ở thread tạm. Kiểm tra này không tự áp dụng hoặc bảo đảm hợp pháp; kết quả và rủi ro còn lại được trình bày trước nút xác nhận.

### Hồi quy qua LLM thật: thảo luận → duyệt → phiên bản

`QA_COLLABORATION_NOTE` yêu cầu `proposals` ở cấp JSON ngoài, không in trường kỹ thuật hoặc lặp toàn văn trong `answer`. `_generate_node` dùng lại giới hạn retry khi mô hình lộ wire fields hoặc trả câu chữ không có thẻ áp dụng cho yêu cầu soạn toàn văn. `review_only` giữ bước kiểm tra câu chữ người dùng độc lập với việc tự soạn phương án khác. Chỉ dẫn phân biệt hình thức kỷ luật, thủ tục lập biên bản và bồi thường; không bảo đảm tuyệt đối tính hợp pháp.

Chủ đề kỷ luật bổ sung căn cứ thủ tục, bồi thường và điều kiện sa thải (Điều 122/129/125) vào truy hồi nguồn thật, không chèn nội dung luật cố định. Nguồn dạng `(L3, L5)` và ID trong danh sách được chuẩn hóa rồi vẫn đi qua bộ kiểm tra ID/Điều hiện có. Metadata `evidence_paths` giữ các chunk thực của nguồn ghép cả Điều; UI dựng graph ở cấp Điều cho nguồn ghép, tối đa 12 nguồn theo API.

Hồi quy trực tiếp cũng bổ sung ví dụ vào `CLAUSE_RISK_FINDING_TYPES`: dẫn chiếu giải quyết tranh chấp theo luật không trở thành vi phạm vì không chép lại hòa giải; không tự đặt số ngày báo trước. Bước review phân biệt lưu ý khi thực hiện với nội dung bắt buộc ghi trong hợp đồng, tránh phát sinh danh sách yêu cầu soạn thảo không có căn cứ. Yêu cầu rõ "chỉ dẫn chiếu, không chép ngưỡng số kể cả từ luật" được kiểm tra trước khi lưu đề xuất, dùng lại retry hiện có.

Riêng rule `fine_deduct_wage` luôn kiểm tra phủ định theo từng câu, kể cả chế độ quét từ khóa cũ: bản sửa cấm phạt tiền/khấu trừ không được báo lại thành vi phạm. Các rule khác vẫn theo `RED_FLAG_NEGATION_CHECK`; không đổi giá trị mặc định. Hồi quy giữ trường hợp một câu cấm nhưng câu sau vẫn cho phép phạt tiền.

Nhãn kiểm thử/thử nghiệm trong tiêu đề tài liệu không phải thỏa thuận thử việc; thiếu điều khoản thử việc không tự thành vi phạm. Review tách lỗi câu chữ có căn cứ khỏi lưu ý khi thực hiện ngoài hợp đồng, tránh ép bổ sung toàn bộ quy trình pháp luật vào Điều được sửa.

## Hiệu chỉnh nghĩa vụ và thời hạn trong QA

Luồng phân tích Điều cũng giữ đầy đủ dữ kiện ở phần bối cảnh/điều kiện áp dụng: không suy thỏa thuận cho một nhân viên thành quy định cho mọi nhóm nhân viên, không đòi Điều đang kiểm lặp toàn bộ nội dung của hợp đồng. `CLAUSE_RISK_FINDING_TYPES` cho phép `info` với thiếu nội dung/góp ý; `_judge` xác minh nhãn khi đã yêu cầu phân loại. Mẫu JSON chính cũng phải khai báo trường `loai` và giá trị `info`, không chỉ ghi ở phần hướng dẫn phụ. Thiếu nhãn không còn tự giữ `warning` như một vi phạm. Các ca hồi quy và dữ liệu so sánh ở `outputs/defense_eval_20261206_v4/`; lượt trung gian v3 giữ lại để chẩn đoán lỗi định dạng.

`QA_GENERAL_QUERY_PROMPT` chỉ lập tên luật và truy vấn cho câu hỏi độc lập; repository phải xác minh tên, không tin số Điều do LLM đoán. `QA_GENERAL_ANSWER_NOTE` tách thiếu nguồn khỏi thiếu dữ kiện và yêu cầu kết luận rõ khi có căn cứ, không suy ra “Sai” từ sự vắng mặt của quy định trong đoạn tìm được. Ngày đối chiếu được nhắc trong system prompt ở mọi lượt có `as_of_date`. Kiểm thử: `test_general_qa_retrieval.py`; các node/cạnh, JSON schema và giới hạn retry giữ nguyên.

`QA_OBLIGATION_CALIBRATION` áp dụng cho cả hỏi đáp thường và kiểm tra bản sửa: tách nội dung bắt buộc ghi, nghĩa vụ thực hiện và khuyến nghị tùy chọn. Không tự thêm thời hạn khi câu hỏi chỉ hỏi cách ghi; khi đủ dữ kiện vẫn trả lời rõ mốc tương ứng. Dữ kiện của tình huống giả định trong câu hỏi được dùng cho giả định đó, không lấy loại hợp đồng đang mở để thay thế.

`qa_agent._focused_answer_note` giới hạn bố cục theo ý định câu hỏi (hỏi có cần ghi, giả định chưa rõ bên chấm dứt, hoặc hỏi mốc của NLĐ/NSDLĐ). Chỉ dẫn phạm vi được đặt cả sau phần nguồn dài để giữ trọng tâm câu hỏi; không áp dụng bố cục giải thích này cho yêu cầu soạn điều khoản hay kiểm tra bản sửa. `_answer_calibration_feedback` kiểm tra các lỗi đã tái hiện: đặt thủ tục/quyền khiếu nại dưới nhãn bắt buộc ghi, khuyên một mốc báo trước chung, khái quát mọi thỏa thuận rút ngắn đều bị cấm, tự áp điều kiện văn bản cho NLĐ, chép thêm thời hiệu không được hỏi, hoặc bảo đảm hợp pháp tuyệt đối. Bản nháp bị từ chối chưa được lưu vào history/memory; phản hồi cố định yêu cầu viết lại qua chính cạnh retry `generate` hiện có. Không tăng số lần gọi hay bổ sung lượt LLM kiểm chứng; nếu vẫn không đạt thì giữ nhánh finalize lỗi hiện có. Đây là bộ chặn các mẫu lỗi đã biết, không phải bộ kiểm chứng mọi nghĩa vụ pháp lý.

`qa_evidence.topic_articles` bổ sung Điều 21 khi hỏi nghĩa vụ ghi và cả Điều 35/36 khi hỏi báo trước chấm dứt; thêm Điều 34 nếu câu hỏi đó nhắc thỏa thuận để phân biệt hai hình thức chấm dứt. Câu hỏi về nội dung hợp đồng ưu tiên nguồn lao động trực tiếp trước các nguồn tố tụng mở rộng để giới hạn ngữ cảnh không làm rơi căn cứ quan trọng. Các câu hỏi khác giữ ưu tiên cũ.

`_retrieve_node` giữ câu hỏi gốc cùng truy vấn viết lại và Điều được chọn trong focus truy hồi. Trước đây, nội dung Điều hợp đồng có thể thay thế hoàn toàn câu hỏi, làm mất ý định hỏi về nghĩa vụ ghi. Với câu hỏi này, thủ tục kỷ luật/quyền khiếu nại ưu tiên Điều 122/131; hòa giải ưu tiên Điều 188 để lấy điều kiện và ngoại lệ trước nguồn thời hiệu và tố tụng mở rộng.

Kiểm tra mốc số ở câu hỏi về nghĩa vụ ghi chỉ chặn lời khuyên chép/bổ sung mốc vào hợp đồng. Không từ chối toàn bộ lời giải thích thời hiệu có điều kiện chỉ vì có con số trong nguồn; đây là lỗi chặn quá rộng đã gặp khi đo LLM thật. Câu trả lời cho NSDLĐ không được thay các căn cứ cụ thể của Điều 36 bằng lý do chung “vi phạm nghiêm trọng”.

Hồi quy: `tests/unit/test_qa_answer_calibration.py` gồm các câu sai thực tế, các câu hợp lệ không được chặn (điều cấm, mốc đủ điều kiện, thỏa thuận chấm dứt, khuyến nghị văn bản) và việc dùng retry/finalize đúng giới hạn. Hồ sơ đo LLM thật theo từng hội thoại độc lập lưu local tại `outputs/answer-calibration-20261206/`; không dùng các lượt đó làm gold benchmark tổng quát.

## Trích dẫn và bản soạn chỉ dẫn chiếu

Ngữ cảnh giữ nguyên các nguồn đã được truy hồi, không cắt ngang ở 6.000 ký tự làm rơi ngoại lệ hoặc mã nguồn phía sau. Số nguồn truy hồi không tăng, nhưng số token có thể tăng. Header nguồn ghi rõ Điều và số hiệu để mô hình đối chiếu mã.

`_linked_legal_citations` chuẩn hóa `[ L1 ]`, mã ghép trong ngoặc và danh sách Điều; đối chiếu theo cụm trích dẫn thay vì mọi Điều trên cùng dòng. Mã sai chỉ sửa khi có duy nhất nguồn cùng văn bản khớp; mã không tồn tại hoặc không khớp được báo qua `issues`, dùng retry trước lưu. Nguồn còn không xác định không được biến thành link hợp lệ. Các căn cứ sau nhiều cụm Điều giữ đủ nguồn, không tự đổi cả nhóm về Điều cuối.

Bản soạn trong `proposals` không chứa mã nguồn chat và không lặp toàn văn trong `answer`. Với yêu cầu chỉ dẫn chiếu, prompt nhắc lại phạm vi ngay sau câu hỏi và kiểm tra các dấu hiệu liệt kê đã tái hiện, kể cả danh sách trong ngoặc. Phản hồi gộp lỗi câu chữ và nguồn để sửa trong cùng giới hạn generate retry. `_requests_references_only` phân biệt yêu cầu này với câu phủ định “không chỉ dẫn chiếu”; câu phủ định không bị áp lệnh bỏ mọi số có căn cứ trong luật.

Hồi quy: `tests/unit/test_qa_citation_drafting.py`. Lượt đo phát triển thực tế: `outputs/citation-drafting-20261206/`, gồm câu hỏi cũ và cả hai mức độ chi tiết bản soạn; không phải một bộ test giữ kín.


`QA_REFERENCE_DRAFT_SYSTEM_PROMPT` dùng lại grounding, trích dẫn, chống prompt injection và hiệu chỉnh nghĩa vụ cho riêng yêu cầu soạn chỉ dẫn chiếu; không ghép bố cục tư vấn dài. Câu dẫn chiếu chung tránh gán mọi căn cứ xử lý cho Điều chỉ quy định hình thức/thủ tục. Yêu cầu viết chi tiết và kiểm tra bản sửa vẫn dùng prompt hiện có.

Khi bản soạn chỉ nằm trong thẻ, `_revision_messages` bổ sung câu chữ từ metadata vào bản sao history đưa cho mô hình, giữ nguyên câu trả lời hiển thị và ranh giới phiên bản. `_previous_suggested_revision` đọc đúng đề xuất có cấu trúc theo số Điều; nhiều bản chưa được chọn thì giữ mơ hồ, không tự chọn. Test trong `test_qa_revision.py`.


Bước `review_only` đặt phạm vi kiểm tra ba nhóm ngay sau nguồn và câu chữ: lỗi thực sự có căn cứ; nghĩa vụ khi thực hiện; giới hạn/mâu thuẫn liên quan. Không mở mục soạn bản thay thế. Mẫu khẳng định mất tính ràng buộc chỉ vì dẫn chiếu luật được yêu cầu viết lại; không xem đây là kiểm chứng mọi suy luận. Kiểu nguồn `Điều N/Lx` cũng được chuẩn hóa và đối chiếu trước khi tạo link. Đo kiểm cuối gồm 16 câu QA/soạn, 2 lượt duyệt và một luồng áp dụng phiên bản trên hợp đồng giả lập; chi tiết và giới hạn trong `outputs/citation-drafting-20261206/assessment.txt`.
