import test from "node:test";
import assert from "node:assert/strict";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";
import { countRiskProblems } from "./riskDisplay.js";

test("problem total counts findings and extra reasons, excluding advice and duplicate explanations", () => {
  assert.equal(countRiskProblems([
    { severity: "critical", findings: [
      { severity: "critical", title: "A", reason: "Lỗi A" },
      { severity: "critical", title: "B", reason: "Lỗi B" },
      { severity: "info", title: "Góp ý", reason: "Góp ý C" },
    ], reasons: ["Lỗi A", "Lỗi B", "Lỗi mới", "Lỗi mới"] },
    { severity: "warning", title: "D", reasons: ["Lỗi D", "Lỗi E"] },
    { severity: "critical", issue: "Lỗi cũ" },
    { severity: "info", issue: "Góp ý" },
  ]), 6);
});

test("summary counts risks at the highest severity without singling out a clause", async () => {
  const server = await createServer({ server: { middlewareMode: true, hmr: false, watch: null } });
  try {
    const { default: ExecutiveSummary } = await server.ssrLoadModule("/src/components/ExecutiveSummary.jsx");
    const render = props => renderToStaticMarkup(createElement(ExecutiveSummary, {
      criticalCount: 0, warningCount: 0, clauseCount: 5,
      priorityTopic: "Điều 2 · Làm thêm giờ", ...props,
    }));
    const critical = render({ criticalCount: 4, warningCount: 2 });
    assert.match(critical, /Có 4 nhóm rủi ro nghiêm trọng cần xử lý trước khi ký/);
    assert.doesNotMatch(critical, /Điều 2|Làm thêm giờ|Ưu tiên xử lý/);
    assert.doesNotMatch(critical, /Các nhóm rà soát khác|report-secondary-counts/);
    assert.match(render({ warningCount: 3 }), /Có 3 nhóm rủi ro cần chú ý trước khi ký/);
    assert.match(render({ criticalCount: 1 }), /Có 1 nhóm rủi ro nghiêm trọng/);
    assert.match(render({ criticalCount: 3, problemCount: 14 }), /Tổng cộng 14 lỗi \/ rủi ro chi tiết trong 3 nhóm rủi ro/);
    assert.doesNotMatch(render({ problemCount: 0 }), /Tổng cộng/);
    assert.match(render({ requiredCount: 2 }), /Cần làm rõ trước khi ký/);
    assert.match(render({}), /Chưa ghi nhận vấn đề cần xử lý/);
  } finally {
    await server.close();
  }
});
