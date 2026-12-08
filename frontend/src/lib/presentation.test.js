import test from "node:test";
import assert from "node:assert/strict";
import { contractName, formatDate, formatDisplayText, clauseParagraphs, reportText } from "./presentation.js";
import { normalizeRiskView } from "./riskDisplay.js";
import { chatInline } from "./chatPresentation.js";

test("date-only values keep the contract day; timestamps use Vietnam time", () => {
  assert.equal(formatDate("2026-07-15"), "15/07/2026");
  assert.equal(formatDate("2026-12-04T18:09:43+00:00", true), "05/12/2026, 01:09");
  assert.equal(formatDate("2026-12-04T18:09:43", true), "05/12/2026, 01:09");
  assert.equal(formatDate("2026-12-05T01:09:43+07:00", true), "05/12/2026, 01:09");
  for (const raw of ["2026-02-30", "2026-13-01", "không xác định", "15/07/2026"]) assert.equal(formatDate(raw), raw);
  assert.equal(formatDate(null), "");
});

test("dates in findings, citation statuses and chat are readable without altering source links", () => {
  const text = "Tại ngày ký 2026-07-15; xem https://example.org/2026-07-15";
  assert.equal(formatDisplayText(text), "Tại ngày ký 15/07/2026; xem https://example.org/2026-07-15");
  const risk = { title: "Áp dụng từ 2026-07-15", reasons: [text], legal_citations: [{ title: "Luật", status: "Đã đối chiếu tại ngày ký 2026-07-15" }], revised_clause: "Từ 2026-07-15" };
  const view = normalizeRiskView(risk);
  assert.equal(view.title, "Áp dụng từ 15/07/2026");
  assert.equal(view.citations[0].status, "Đã đối chiếu tại ngày ký 15/07/2026");
  assert.equal(view.revisedClause, "Từ 15/07/2026");
  const parts = chatInline("Ngày **2026-07-15** [Nguồn](https://example.org/2026-07-15)");
  assert.equal(parts.find(p => p.type === "strong").text, "15/07/2026");
  assert.equal(parts.find(p => p.type === "link").href, "https://example.org/2026-07-15");
});

test("contract names and proposed clauses separate into readable sections", () => {
  assert.equal(contractName("Công ty.docx"), "Công ty");
  assert.deepEqual(clauseParagraphs("Điều 3: Quyền lợi 3.1. Lương (i) Trả đủ. (ii) Đúng hạn. 3.2. Nghĩa vụ"), ["Điều 3: Quyền lợi", "3.1. Lương", "(i) Trả đủ.", "(ii) Đúng hạn.", "3.2. Nghĩa vụ"]);
});

test("report explanations expand standalone acronyms without changing source URLs or longer words", () => {
  assert.equal(reportText("NLĐ làm OT; đóng BHXH/BHYT/BHTN theo BLLĐ."), "người lao động làm thêm giờ; đóng bảo hiểm xã hội/bảo hiểm y tế/bảo hiểm thất nghiệp theo Bộ luật Lao động.");
  assert.equal(reportText("NSDLĐ giữ CCCD; HĐLĐ, CMND"), "người sử dụng lao động giữ căn cước công dân; hợp đồng lao động, chứng minh nhân dân");
  assert.equal(reportText("https://example.org/OT/BHXH ROBOT MỘT"), "https://example.org/OT/BHXH ROBOT MỘT");
  assert.equal(reportText(null), "");
});

test("each report finding keeps its own quote and sources without pairing unrelated action arrays", () => {
  const risk = {
    title: "Nhiều vấn đề", impact: ["Ảnh hưởng chung"], actions: ["Sửa cả điều"],
    original_clause: "NLĐ giữ bản này.", revised_clause: "Đề xuất HĐLĐ.",
    findings: [
      { key: "insurance", title: "Không đóng BHXH", severity: "critical", reason: "Lý do bảo hiểm", violated_text: "Không đóng BHXH.", legal_citations: [{ title: "Luật A", source_url: "https://example.org/a" }] },
      { key: "identity", title: "Giữ CCCD", severity: "warning", reason: "Lý do giấy tờ", violated_text: "Giữ CCCD.", legal_citations: [{ title: "Luật B", source_url: "https://example.org/b" }] },
    ],
  };
  const view = normalizeRiskView(risk);
  assert.equal(view.findings[0].description, "Lý do bảo hiểm");
  assert.equal(view.findings[1].originalClause, "Giữ CCCD.");
  assert.equal(view.findings[1].citations[0].sourceUrl, "https://example.org/b");
  assert.equal(view.findings[1].severity, "warning");
  assert.deepEqual(view.findings[0].actions, []);
  assert.deepEqual(view.actions, ["Sửa cả điều"]);
  assert.equal(view.originalClause, risk.original_clause);
  assert.equal(view.revisedClause, risk.revised_clause);
  assert.deepEqual(normalizeRiskView({ issue: "Kết quả cũ" }).findings, []);
});

test("saved privacy notes use everyday wording without exposing personal values", () => {
  const note = reportText("Đã có cách xưng hô ông/bà nhưng chưa ghi rõ giới tính; cần xác nhận, không suy đoán từ xưng hô. Đã xác nhận có giá trị trong văn bản gốc; khi gửi LLM được che PII: Họ tên người lao động; Ngày sinh; Số CCCD/CMND/hộ chiếu.");
  assert.ok(note.includes("Bạn cần xác nhận và bổ sung mục giới tính"));
  assert.ok(note.includes("được che trước khi gửi cho AI phân tích"));
  assert.ok(note.includes("căn cước công dân/chứng minh nhân dân/hộ chiếu"));
  assert.doesNotMatch(note, /LLM|PII|token/);
});


test('discussion titles stay concise without changing the stored title', async () => {
  const { conversationTitle } = await import('./presentation.js');
  assert.equal(conversationTitle('Tôi muốn thảo luận và tìm phương án sửa cho Điều 2. Làm thêm giờ'), 'Điều 2. Làm thêm giờ');
  assert.equal(conversationTitle('tôi có thể kiện công ty không?'), 'tôi có thể kiện công ty không?');
  assert.equal(conversationTitle('  '), 'Cuộc trò chuyện');
  const long = 'Điều 2. Hợp đồng bắt làm thêm và không trả lương '.repeat(5);
  assert.ok(conversationTitle(long).length <= 64);
  assert.ok(conversationTitle(long).endsWith('…'));
});


test("risk headings preserve full text and recover truncated titles from findings", () => {
  const title = "Không đóng bảo hiểm xã hội / bảo hiểm y tế · Giữ giấy tờ gốc · Tước lương tháng cuối · Bồi thường chi phí đào tạo";
  assert.equal(normalizeRiskView({ issue: title }).title, title);
  assert.equal(normalizeRiskView({ title }).title, title);
  const findings = [{ title: "Không đóng bảo hiểm" }, { title: "Bồi thường chi phí đào tạo bằng số tháng lương cố định" }];
  for (const suffix of ["…", "..."]) {
    assert.equal(normalizeRiskView({ title: "Không đóng bảo hiểm · Bồi thường" + suffix, findings }).title, findings.map(f => f.title).join(" · "));
  }
});
