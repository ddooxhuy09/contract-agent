import test from "node:test";
import assert from "node:assert/strict";
import { contractName, formatDate, formatDisplayText, clauseParagraphs } from "./presentation.js";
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
