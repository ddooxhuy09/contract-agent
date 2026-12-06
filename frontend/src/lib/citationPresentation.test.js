import test from "node:test";
import assert from "node:assert/strict";
import { citationHeading, isCompletenessSummary } from "./riskDisplay.js";

test("citation headings include clauses and points without duplicating labels", () => {
  assert.equal(citationHeading({ article: "Điều 98", clause: "Khoản 1", point: "Điểm a", docNumber: "45/2019/QH14" }), "Điều 98 · Khoản 1 · Điểm a · 45/2019/QH14");
  assert.equal(citationHeading({ article: "98", clause: "1", point: "a" }), "Điều 98 · Khoản 1 · Điểm a");
  assert.equal(citationHeading({ article: "Điều 98", location: "Chương VII > Điều 98 > Khoản 1", docNumber: "45/2019/QH14" }), "Điều 98 · Khoản 1 · 45/2019/QH14");
  assert.equal(citationHeading({ title: "Khoản 2 Điều 98 — Bộ luật Lao động" }), "Khoản 2 Điều 98 — Bộ luật Lao động");
});

test("article-only and legacy citations do not invent a clause from the quote", () => {
  assert.equal(citationHeading({ article: "Điều 98", quote: "1. Người lao động...", docNumber: "45/2019/QH14" }), "Điều 98 · 45/2019/QH14");
  assert.equal(citationHeading({ title: "Căn cứ pháp lý" }), "Căn cứ pháp lý");
});

test("only the duplicate whole-contract completeness warning is merged into the checklist", () => {
  const summary = { clause_ref: "Hợp đồng (toàn văn)", severity: "warning", summary_topics: ["Thiếu nội dung bắt buộc", "Điều 21 BLLĐ"] };
  assert.equal(isCompletenessSummary(summary), true);
  assert.equal(isCompletenessSummary({ ...summary, summary_topics: ["Cần xác minh nội dung bắt buộc"] }), true);
  assert.equal(isCompletenessSummary({ ...summary, clause_ref: "Điều 3" }), false);
  assert.equal(isCompletenessSummary({ ...summary, severity: "critical" }), false);
  assert.equal(isCompletenessSummary({ ...summary, summary_topics: ["Không đóng bảo hiểm"] }), false);
});
