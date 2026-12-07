import test from "node:test";
import assert from "node:assert/strict";
import { citationHeading, citationHref, isCompletenessSummary, isOptionalAddition, numberReportRisks, requiredCitations } from "./riskDisplay.js";

test("citation headings include clauses and points without duplicating labels", () => {
  assert.equal(citationHeading({ article: "Điều 98", clause: "Khoản 1", point: "Điểm a", docNumber: "45/2019/QH14" }), "Điểm a khoản 1 Điều 98 văn bản số 45/2019/QH14");
  assert.equal(citationHeading({ article: "98", clause: "1", point: "a" }), "Điểm a khoản 1 Điều 98");
  assert.equal(citationHeading({ article: "Điều 98", location: "Chương VII > Điều 98 > Khoản 1", docNumber: "45/2019/QH14" }), "Khoản 1 Điều 98 văn bản số 45/2019/QH14");
  assert.equal(citationHeading({ title: "Khoản 2 Điều 98 — Bộ luật Lao động" }), "Khoản 2 Điều 98 Bộ luật Lao động");
  assert.equal(citationHeading({ title: "Điều 98 · Khoản 1 · 45/2019/QH14" }), "Khoản 1 Điều 98 văn bản số 45/2019/QH14");
  assert.equal(citationHeading({ article: "21", clause: "1", point: "Điểm dd" }), "Điểm đ khoản 1 Điều 21");
});

test("saved source links gain highlighting while full-range links and safe fallbacks are preserved", () => {
  const old = { deepLink: "https://vbpl.vn/doc?ItemID=45#article98", quote: "1. Tiền lương làm thêm giờ.", evidencePath: "law.D98.K1" };
  const href = citationHref(old);
  assert.ok(href.includes("tabs=toan-van#article98:~:text="));
  assert.ok(decodeURIComponent(href).endsWith("text=1. Tiền lương làm thêm giờ."));
  assert.equal(citationHref({ ...old, deepLink: href }), href);
  assert.equal(citationHref({ sourceUrl: "https://example.org/law" }), "https://example.org/law");
  assert.equal(citationHref({ sourceUrl: "javascript:alert(1)" }), null);
});

test("article-only and legacy citations do not invent a clause from the quote", () => {
  assert.equal(citationHeading({ article: "Điều 98", quote: "1. Người lao động...", docNumber: "45/2019/QH14" }), "Điều 98 văn bản số 45/2019/QH14");
  assert.equal(citationHeading({ title: "Căn cứ pháp lý" }), "Căn cứ pháp lý");
});

test("only explicit optional additions move out of the ordinary advice list", () => {
  assert.equal(isOptionalAddition({ severity: "info", actions: ["Bổ sung địa chỉ liên hệ."] }), true);
  assert.equal(isOptionalAddition({ severity: "info", recommendation: "- Thêm đầu mối trao đổi." }), true);
  for (const risk of [
    { severity: "critical", actions: ["Bổ sung thông tin."] },
    { severity: "info", finding_type: "vi_pham", actions: ["Thêm nội dung."] },
    { severity: "info", finding_type: "thieu_noi_dung", actions: ["Bổ sung thông tin bắt buộc."] },
    { severity: "info", actions: ["Không cần bổ sung."] },
    { severity: "info", actions: ["Bổ sung không cần thiết."] },
    { severity: "info", actions: ["Sửa lại câu chữ cho rõ."] },
  ]) assert.equal(isOptionalAddition(risk), false);
});

test("counts and per-group numbers use the same deduplicated report items before filtering", () => {
  const risks = numberReportRisks([
    { item_id: "a", severity: "info", clause_ref: "Điều 2", title: "Bổ sung", actions: ["Thêm nội dung."] },
    { item_id: "b", severity: "critical", clause_ref: "Điều 1", title: "Vấn đề" },
    { item_id: "c", severity: "info", clause_ref: "Điều 3", title: "Diễn đạt" },
    { item_id: "d", severity: "critical", clause_ref: "Điều 1", title: "Vấn đề trùng" },
    { severity: "ok", clause_ref: "Điều 4" },
    { severity: "info", clause_ref: "Văn bản pháp luật áp dụng" },
  ]);
  assert.deepEqual(risks.map(risk => [risk.key, risk.number]), [["b", 1], ["a", 1], ["c", 2]]);
  assert.deepEqual(risks.filter(risk => risk.severity === "info" && !risk.optionalAddition).map(risk => risk.number), [2]);
  assert.equal(risks.filter(risk => risk.severity === "info").length, 2);
});

test("checklist sources never pair an item with a sibling point or another article", () => {
  const sources = [
    { article: "Điều 21", clause: "Khoản 1", point: "Điểm a" },
    { article: "Điều 21", clause: "Khoản 1", point: "Điểm b" },
    { article: "Điều 21", clause: "Khoản 1" },
    { article: "Điều 21" },
    { article: "Điều 22" },
  ];
  assert.deepEqual(requiredCitations({ can_cu: "Điều 21 khoản 1 điểm a" }, sources), [sources[0], sources[2], sources[3]]);
  assert.deepEqual(requiredCitations({}, sources), []);
  assert.equal(requiredCitations({ can_cu: "Điều 21 khoản 1 điểm đ" }, [{ article: "Điều 21", clause: "Khoản 1", point: "Điểm dd" }]).length, 1);
});

test("completed and non-applicable checklist items use their own citations without a missing-content risk", () => {
  for (const status of ["co", "khong_ap_dung"]) {
    const item = { trang_thai: status, legal_citations: [{ title: "Bộ luật Lao động", article: "Điều 21", clause: "Khoản 1", point: "Điểm a", doc_number: "45/2019/QH14", quote: "a) Tên, địa chỉ của người sử dụng lao động;", evidence_path: "law.D21.K1.a", deep_link: "https://vbpl.vn/doc#:~:text=a" }] };
    const sources = requiredCitations(item, []);
    assert.equal(sources.length, 1);
    assert.equal(sources[0].quote, item.legal_citations[0].quote);
    assert.equal(sources[0].evidencePath, "law.D21.K1.a");
  }
});

test("only the duplicate whole-contract completeness warning is merged into the checklist", () => {
  const summary = { clause_ref: "Hợp đồng (toàn văn)", severity: "warning", summary_topics: ["Thiếu nội dung bắt buộc", "Điều 21 BLLĐ"] };
  assert.equal(isCompletenessSummary(summary), true);
  assert.equal(isCompletenessSummary({ ...summary, summary_topics: ["Cần xác minh nội dung bắt buộc"] }), true);
  assert.equal(isCompletenessSummary({ ...summary, clause_ref: "Điều 3" }), false);
  assert.equal(isCompletenessSummary({ ...summary, severity: "critical" }), false);
  assert.equal(isCompletenessSummary({ ...summary, summary_topics: ["Không đóng bảo hiểm"] }), false);
});
