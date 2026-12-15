import test from "node:test";
import assert from "node:assert/strict";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

test("report proposals remain visible independently of collapsible section state", async () => {
  const server = await createServer({ server: { middlewareMode: true, hmr: false, watch: null } });
  try {
    const { Section, default: IssueCard } = await server.ssrLoadModule("/src/components/IssueCard.jsx");
    const renderSection = props => renderToStaticMarkup(createElement(Section, props, "Nội dung đề xuất"));
    assert.match(renderSection({ title: "Đề xuất", defaultOpen: false }), /Nội dung đề xuất/);
    assert.doesNotMatch(renderSection({ title: "Căn cứ", collapsible: true, defaultOpen: false }), /Nội dung đề xuất/);
    assert.match(renderSection({ title: "Căn cứ", collapsible: true }), /Nội dung đề xuất/);

    const action = "Bổ sung thời hạn thực hiện nghĩa vụ.";
    const html = renderToStaticMarkup(createElement(IssueCard, {
      risk: { severity: "info", title: "Thời hạn", optionalAddition: true, actions: [action] },
      open: true, onToggle() {},
    }));
    assert.equal(html.split(action).length - 1, 1);
    assert.ok(html.indexOf(action) > html.indexOf("Nội dung bổ sung"));
    const empty = renderToStaticMarkup(createElement(IssueCard, {
      risk: { severity: "warning", title: "Cần làm rõ" }, open: true, onToggle() {}, onDiscuss() {},
    }));
    assert.match(empty, /<footer[\s\S]*Hỏi thêm về vấn đề này[\s\S]*<\/footer>/);
    const draft = renderToStaticMarkup(createElement(IssueCard, {
      risk: { severity: "warning", title: "Cần làm rõ", revised_clause: "Câu chữ thay thế đầy đủ." }, open: true, onToggle() {}, onDiscuss() {},
    }));
    assert.match(draft, /<h5[^>]*>Câu chữ đề xuất<\/h5>/);
    assert.match(draft, /Câu chữ thay thế đầy đủ\./);
    assert.ok(draft.indexOf("<footer") > draft.indexOf("Câu chữ thay thế đầy đủ."));
    assert.match(draft, /aria-label="Sao chép câu chữ đề xuất"/);
    assert.doesNotMatch(draft, /Đã sao chép/);

    const ruleReason = "Công ty áp dụng phạt tiền để xử lý kỷ luật.";
    const semanticReason = "Thời gian thử việc vượt giới hạn theo công việc.";
    const combined = renderToStaticMarkup(createElement(IssueCard, {
      risk: {
        severity: "critical", title: "Kỷ luật và thử việc", issue: semanticReason,
        reasons: [ruleReason, semanticReason],
        findings: [{ key: "fine_deduct_wage", title: "Phạt tiền", reason: ruleReason, severity: "critical" }],
      },
      open: true, onToggle() {},
    }));
    assert.equal(combined.split(ruleReason).length - 1, 1);
    assert.equal(combined.split(semanticReason).length - 1, 1);

    const { default: IssueList } = await server.ssrLoadModule("/src/components/IssueList.jsx");
    const filters = renderToStaticMarkup(createElement(IssueList, {
      risks: [{ key: "deposit", severity: "critical", clause_ref: "Điều 4", title: "Phạt tiền" }],
      closedKeys: new Set(), filter: "all", requiredCount: 8,
    }));
    assert.equal(filters.split("Thiếu / cần xác minh").length - 1, 1);
    assert.match(filters, /aria-controls="required-content"/);
    assert.match(filters, />8<\/span>/);
    assert.match(filters, /Tất cả<span[^>]*>9<\/span>/);
    const requiredOnly = renderToStaticMarkup(createElement(IssueList, {
      risks: [], closedKeys: new Set(), filter: "all", requiredCount: 1,
    }));
    assert.match(requiredOnly, /Các mục cần rà soát/);
    assert.match(requiredOnly, /Tất cả<span[^>]*>1<\/span>/);
    assert.doesNotMatch(requiredOnly, /Không phát hiện vấn đề cần xử lý/);
    const noMatches = renderToStaticMarkup(createElement(IssueList, {
      risks: [{ key: "deposit", severity: "critical", clause_ref: "Điều 4", title: "Phạt tiền" }],
      closedKeys: new Set(), filter: "warning",
    }));
    assert.match(noMatches, /role="status"[^>]*>Bộ lọc: Cần chú ý\. 0 nhóm rủi ro/);
    assert.match(noMatches, /Không có mục nào trong bộ lọc này/);
    assert.doesNotMatch(noMatches, />task_alt</);
  } finally {
    await server.close();
  }
});
