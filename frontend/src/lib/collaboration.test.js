import test from "node:test";
import assert from "node:assert/strict";
import { canCreateConversation, discussionQuestion, historyMessages, sourcePaths, sourceCitations, reportDiscussion } from "./collaboration.js";
import { riskKey, citationHeading, citationHref } from "./riskDisplay.js";

test("source panel preserves exact evidence without inferring a clause from a graph path", () => {
  const [cite] = sourceCitations([{ path: "139264.C3.D17.K1", article: 17, doc_number: "45/2019/QH14", quote: "Toàn Điều 17", deep_link: "https://vbpl.vn/example#:~:text=abc" }]);
  assert.equal(citationHeading(cite), "Điều 17 văn bản số 45/2019/QH14");
  assert.equal(cite.clause, undefined);
  assert.equal(cite.quote, "Toàn Điều 17");
  assert.equal(citationHref(cite), "https://vbpl.vn/example#:~:text=abc");
  assert.equal(citationHref(sourceCitations([{ deep_link: "javascript:alert(1)" }])[0]), null);
});

test("attached report excerpts accompany the edited question without entering the draft", () => {
  assert.equal(discussionQuestion("  Kiểm tra giúp tôi  ", "Điều 2\n48 giờ/tuần"), "Kiểm tra giúp tôi\n\nTrích đoạn đính kèm:\nĐiều 2\n48 giờ/tuần");
  assert.equal(discussionQuestion("Câu hỏi", undefined), "Câu hỏi");
  assert.equal(discussionQuestion("Câu hỏi", "  "), "Câu hỏi");
});

test("discussion attachments retain the selected snapshot, original clause, findings and proposals", () => {
  const context = reportDiscussion({ item_id: "item-old", clause_ref: "Điều 2", title: "Thời giờ", issue: "Làm thêm không trả lương", findings: [{ title: "Tiền lương", reason: "Cần trả đủ", violated_text: "Không trả thêm" }], actions: ["Sửa tiền lương"], revised_clause: "Trả đúng quy định", legal_citations: [{ title: "Bộ luật Lao động", article: "Điều 98", clause: "Khoản 1", doc_number: "45/2019/QH14", quote: "Tiền lương làm thêm giờ" }] }, { report_id: "report-old", version_id: "version-old", clauses: [{ clause_number: "2", summary: "Nội dung Điều 2" }] });
  assert.equal(context.report_id, "report-old");
  assert.equal(context.version_id, "version-old");
  assert.equal(context.item_id, "item-old");
  for (const text of ["Nội dung Điều 2", "Không trả thêm", "Cần trả đủ", "Sửa tiền lương", "Trả đúng quy định", "Khoản 1 Điều 98", "Tiền lương làm thêm giờ"]) assert.ok(context.excerpt.includes(text), text);
  assert.ok(discussionQuestion("Câu hỏi đã sửa", context.excerpt).includes(context.excerpt));
});

test("checklist discussion includes missing, found and unverified information instead of an empty note", () => {
  const context = reportDiscussion({ item_id: "required", noi_dung: "Thông tin người lao động", con_thieu: ["Địa chỉ"], da_co: ["Họ tên"], can_xac_minh: ["Giới tính"], can_cu: "Điều 21 khoản 1 điểm b" }, { report_id: "r", version_id: "v" });
  for (const text of ["Địa chỉ", "Họ tên", "Giới tính", "Điều 21 khoản 1 điểm b"]) assert.ok(context.excerpt.includes(text));
  assert.equal(context.title, "Thông tin người lao động");
});

test("new conversation reuses an empty current chat and waits for history or pending requests", () => {
  assert.equal(canCreateConversation("current", [], false), false);
  assert.equal(canCreateConversation("current", [{ role: "user", text: "hello" }], false), true);
  assert.equal(canCreateConversation("", [], false), true);
  assert.equal(canCreateConversation("", [], true), false);
  assert.equal(canCreateConversation("current", [{ role: "user" }], true), false);
  assert.equal(canCreateConversation("current", [], true), false);
});

test("saved version transitions remain between the correct historical turns", () => {
  const messages = historyMessages([
    { question: "old", answer: "a", created_at: "2026-12-01T01:00:00Z", version_id: "v1", legal_sources: [{ path: "law.a1" }] },
    { question: "new", answer: "b", created_at: "2026-12-01T03:00:00Z", version_id: "v2" },
  ], [{ report_id: "r2", version_id: "v2", created_at: "2026-12-01T02:00:00Z" }]);
  assert.deepEqual(messages.map((m) => m.role), ["user", "assistant", "system", "user", "assistant"]);
  assert.equal(messages[1].legal_sources[0].path, "law.a1");
  assert.equal(messages[2].report_id, "r2");
  assert.equal(messages[4].version_id, "v2");
});
test("report links survive filtering and sorting by using persisted item IDs", () => {
  const risk = { item_id: "stable-id", clause_ref: "Điều 1", severity: "warning" };
  assert.equal(riskKey(risk, 0), riskKey(risk, 99));
  assert.equal(riskKey(risk, 3), "stable-id");
});

test("aggregated sources graph the cited article and respect the graph API limit", () => {
  assert.equal(sourcePaths(Array.from({ length: 20 }, (_, i) => ({ path: `law.D${i}` }))).length, 12);
  assert.deepEqual(sourcePaths([{ path: "law.D127.K1", evidence_paths: ["law.D127.K1", "law.D127.K2"] }, { path: "law.D127.K2" }, {}]), ["law.D127", "law.D127.K2"]);
});
