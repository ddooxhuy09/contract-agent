import test from "node:test";
import assert from "node:assert/strict";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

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
    assert.match(render({ requiredCount: 2 }), /Cần làm rõ trước khi ký/);
    assert.match(render({}), /Chưa ghi nhận vấn đề cần xử lý/);
  } finally {
    await server.close();
  }
});
