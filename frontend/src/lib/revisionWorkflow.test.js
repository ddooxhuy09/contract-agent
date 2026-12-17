import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";
import { discussionQuestion } from "./collaboration.js";
import { previewWidth } from "./documentPreview.js";

const proposals = [
  { proposal_id: "p1", clause_number: "2", kind: "replace", original_text: "Điều 2 hiện tại.", revised_text: "Bản sửa Điều 2." },
  { proposal_id: "p2", clause_number: "4", kind: "replace", original_text: "Điều 4 hiện tại.", revised_text: "Bản sửa Điều 4." },
];
const reviewed = { version_id: "v1", proposals: [{ ...proposals[0], proposal_id: "checked-p1", source_proposal_id: "p1" }] };

test("requesting a redraft keeps the wording, feedback and open review beside the composer without sending automatically", async () => {
  const source = (await readFile(new URL("../components/ChatTab.jsx", import.meta.url), "utf8")).replaceAll("\r\n", "\n");
  const body = source.split("  const reviseFromReview = (proposal) => {\n")[1]?.split("\n  };\n")[0];
  assert.ok(body);
  const state = { panel: "proposals", proposalId: "p1" };
  const context = { discussionQuestion, setInput(value) { state.input = value; }, setProposalId(value) { state.proposalId = value; },
    setPanel(value) { state.panel = value; }, requestAnimationFrame(fn) { fn(); }, inputRef: { current: { focus() { state.focused = true; } } } };
  new Function(...Object.keys(context), `return proposal => {${body}\n};`)(...Object.values(context))({ clause_number: "4", revised_text: "Toàn văn bản nháp cần giữ nguyên.", review_answer: "Nhận xét và nguồn cần giữ nguyên." });
  const [question, attachment] = state.input.split("\n\nTrích đoạn đính kèm:\n");
  assert.match(question, /Đề xuất lại toàn bộ Điều 4/);
  assert.ok(attachment.includes("Toàn văn bản nháp cần giữ nguyên."));
  assert.ok(attachment.includes("Nhận xét và nguồn cần giữ nguyên."));
  assert.equal(state.panel, "proposals");
  assert.equal(state.proposalId, "p1");
  assert.equal(state.focused, true);
});

test("the review divider resizes with pointer capture and keyboard while preserving room for chat", async () => {
  const source = (await readFile(new URL("../components/ChatTab.jsx", import.meta.url), "utf8")).replaceAll("\r\n", "\n");
  const divider = source.split('className="chat-panel-resizer"')[1]?.split('    <aside id="chat-review-panel"')[0];
  assert.ok(divider);
  let width = 52;
  let bounds = { right: 1000, width: 1000 };
  const context = { previewWidth, splitLayout: { current: { getBoundingClientRect: () => bounds } },
    setPanelWidth(value) { width = typeof value === "function" ? value(width) : value; } };
  const handler = name => {
    const body = divider.match(new RegExp(`${name}=\\{event => \\{([\\s\\S]*?)\\n      \\}\\}`))?.[1];
    assert.ok(body, name);
    return new Function(...Object.keys(context), `return event => {${body}\n};`)(...Object.values(context));
  };
  const move = handler("onPointerMove");
  const pointer = (clientX, captured = true) => ({ clientX, pointerId: 1, currentTarget: { hasPointerCapture: () => captured } });
  move(pointer(400, false)); assert.equal(width, 52);
  move(pointer(400)); assert.equal(width, 60);
  move(pointer(-100)); assert.equal(width, 70);
  move(pointer(1200)); assert.equal(width, 30);
  bounds = { right: 0, width: 0 };
  move(pointer(0)); assert.equal(width, 30);
  const keydown = handler("onKeyDown");
  const key = value => ({ key: value, preventDefault() {}, stopPropagation() {} });
  keydown(key("End")); assert.equal(width, 70);
  keydown(key("ArrowRight")); assert.equal(width, 68);
  keydown(key("ArrowLeft")); assert.equal(width, 70);
  keydown(key("Home")); assert.equal(width, 30);
  keydown(key("ArrowRight")); assert.equal(width, 30);
  keydown(key("Enter")); assert.equal(width, 30);
});

test("review notes expose short labels while keeping every qualification and source in expandable details", async () => {
  const server = await createServer({ server: { middlewareMode: true, hmr: false, watch: null } });
  try {
    const { default: ChatAnswer } = await server.ssrLoadModule("/src/components/ChatAnswer.jsx");
    const wording = "Khoản 3 cần sửa dẫn chiếu; nhận xét này không có nghĩa toàn bộ Điều đã đạt.";
    const text = `## Kết luận kiểm tra\nCòn điểm cần chỉnh.\n\n## Cần chỉnh sửa\n- **Khoản 3 — Dẫn chiếu:** ${wording}\n\n## Cần xác minh\n- **Điều 2 — Dữ kiện:** Cần đối chiếu thêm hồ sơ.\n\n## Lưu ý khi thực hiện\nKhông bắt buộc chép lại toàn bộ luật.`;
    const html = renderToStaticMarkup(createElement(ChatAnswer, { text, review: true }));
    assert.match(html, /Còn điểm cần chỉnh\./);
    assert.match(html, /<details class="review-feedback-item"><summary><mark[^>]*>Khoản 3<\/mark> — Dẫn chiếu<\/summary>/);
    assert.match(html, /<details class="review-feedback-item"><summary><mark[^>]*>Điều 2<\/mark> — Dữ kiện<\/summary>/);
    assert.ok(html.replace(/<[^>]*>/gu, "").includes(wording));
    assert.doesNotMatch(html, /<details open/);
    const legacy = renderToStaticMarkup(createElement(ChatAnswer, { text: `- **Điểm chưa phù hợp:** ${wording}\n- **Nghĩa vụ khi thực hiện:** Giữ đủ điều kiện và ngoại lệ.`, review: true }));
    assert.equal(legacy.split('class="review-feedback-item"').length - 1, 2);
    assert.ok(legacy.replace(/<[^>]*>/gu, "").includes(wording));
    assert.doesNotMatch(renderToStaticMarkup(createElement(ChatAnswer, { text })), /review-feedback-item/);
  } finally { await server.close(); }
});

test("chat shows each source once under its answer, keeps source numbers and only loads the graph on demand", async () => {
  const server = await createServer({ server: { middlewareMode: true, hmr: false, watch: null } });
  try {
    const { default: ChatAnswer } = await server.ssrLoadModule("/src/components/ChatAnswer.jsx");
    const href = "https://vbpl.vn/example#dieu_115";
    const quote = "Người lao động kết hôn được nghỉ 03 ngày.";
    const sources = [{ article: "115", doc_number: "45/2019/QH14", deep_link: href, quote, path: "123.D115" }];
    const html = renderToStaticMarkup(createElement(ChatAnswer, {
      text: `Được nghỉ theo luật [Đối chiếu nguồn 3](${href}).\n\n## Nguồn pháp luật đối chiếu\n\n**Nguồn 3 — Điều 115 văn bản số 45/2019/QH14** [Đối chiếu nguồn 3](${href})\n\n> ${quote}`,
      legalSources: sources,
    }));
    assert.equal(html.split(quote).length - 1, 1);
    assert.equal(html.split('class="chat-sources"').length - 1, 1);
    assert.match(html, /<details class="chat-sources"><summary>Xem căn cứ pháp luật/);
    assert.match(html, /aria-label="Mở nguồn 1 tại vị trí điều luật"/);
    assert.match(html, /class="chat-source-number">\[1\]/);
    assert.doesNotMatch(html, /\[3\]|<svg|Nguồn đối chiếu|Tra cứu căn cứ/);
    assert.match(html, /Tra cứu thêm: quan hệ giữa các căn cứ/);
    const fallback = renderToStaticMarkup(createElement(ChatAnswer, { text: "Câu trả lời cũ chưa có danh sách nguồn.", legalSources: sources }));
    assert.equal(fallback.split(quote).length - 1, 1);
    assert.match(fallback, /dieu_115/);
    assert.doesNotMatch(renderToStaticMarkup(createElement(ChatAnswer, { text: "Không có nguồn.", legalSources: null })), /Xem căn cứ pháp luật/);

    const { default: ChatTab } = await server.ssrLoadModule("/src/components/ChatTab.jsx");
    const chat = renderToStaticMarkup(createElement(ChatTab, { contractId: "fixture", initialConversationId: "chat" }));
    assert.match(chat, /Yêu cầu bản sửa/);
    assert.doesNotMatch(chat, /Căn cứ đối chiếu|Tra cứu căn cứ|review-panel-nav|Bản sửa<span/);
  } finally {
    await server.close();
  }
});

test("proposal editor opens exactly the selected draft, defaults to the latest pending one and locks applied drafts", async () => {
  const server = await createServer({ server: { middlewareMode: true, hmr: false, watch: null } });
  try {
    const { default: ProposalReview } = await server.ssrLoadModule("/src/components/ProposalReview.jsx");
    const render = props => renderToStaticMarkup(createElement(ProposalReview, { proposals, onSelectProposal() {}, ...props }));
    const selected = render({ proposalId: "p1" });
    assert.match(selected, /Chọn bản sửa/);
    assert.match(selected, /<textarea[^>]*id="edit-p1"/);
    assert.match(selected, /Điều 2 hiện tại\./);
    assert.doesNotMatch(selected, /Điều 4 hiện tại\.|<textarea[^>]*id="edit-p2"/);
    assert.match(selected, /Kiểm tra bản sửa Điều 2/);
    assert.doesNotMatch(selected, /Áp dụng bản sửa Điều/);
    assert.match(render({}), /<textarea[^>]*id="edit-p2"/);
    assert.match(render({ proposalId: "removed" }), /<textarea[^>]*id="edit-p2"/);
    assert.match(render({ proposals: [proposals[0], { ...proposals[1], applied_version_id: "v2" }] }), /<textarea[^>]*id="edit-p1"/);
    const applied = render({ proposalId: "p2", proposals: [proposals[0], { ...proposals[1], applied_version_id: "v2" }] });
    assert.match(applied, /Câu chữ đã áp dụng Điều 4/);
    assert.doesNotMatch(applied, /<textarea|Kiểm tra bản sửa Điều 4|Áp dụng bản sửa Điều/);
    const emptyDraft = render({ proposals: [{ ...proposals[0], revised_text: "  " }] });
    assert.match(emptyDraft, /<button[^>]*disabled=""[^>]*>[\s\S]*?Kiểm tra bản sửa Điều 2/);
    assert.equal(render({ proposals: [] }), "");
  } finally {
    await server.close();
  }
});

test("a report initially expands clauses, profile, all checklist groups and nested evidence", async () => {
  const storage = Object.getOwnPropertyDescriptor(globalThis, "localStorage");
  Object.defineProperty(globalThis, "localStorage", { configurable: true, value: { getItem: () => null } });
  const server = await createServer({ server: { middlewareMode: true, hmr: false, watch: null } });
  try {
    const { default: AnalysisResult } = await server.ssrLoadModule("/src/components/AnalysisResult.jsx");
    const html = renderToStaticMarkup(createElement(AnalysisResult, {
      contractId: "fixture", filename: "Hợp đồng mẫu.docx", activeTab: "report",
      analysis: {
        report_id: "report-1", version_id: "v1", contract_type: "Hợp đồng mẫu",
        clauses: [{ clause_number: "2", title: "Công việc", summary: "Toàn văn Điều 2." }],
        required_content: [
          { key: "missing", label: "Nơi làm việc", status: "thieu", con_thieu: ["Địa điểm làm việc"] },
          { key: "found", label: "Tên công việc", status: "co", da_co: ["Công việc đã ghi"] },
          { key: "na", label: "Bảo hộ", status: "khong_ap_dung", note: "Không áp dụng cho công việc này" },
        ],
      },
      risks: [{ item_id: "risk-1", clause_ref: "Điều 2", severity: "warning", title: "Cần làm rõ", issue: "Cần ghi rõ thỏa thuận.", revised_clause: "Thỏa thuận đã sửa." }],
    }));
    const details = [...html.matchAll(/<details\b[^>]*>/g)].map(match => match[0]);
    assert.ok(details.length >= 6);
    for (const tag of details) assert.match(tag, /\bopen=""/, tag);
    for (const text of ["Toàn văn Điều 2.", "Công việc đã ghi", "Không áp dụng cho công việc này", "Thỏa thuận đã sửa."]) assert.ok(html.includes(text), text);
    assert.match(html, /aria-expanded="true"[^>]*>[\s\S]*?Hồ sơ hợp đồng/);
    assert.match(html, /aria-expanded="true"[^>]*>[\s\S]*?Hợp đồng &amp; căn cứ pháp luật/);
  } finally {
    await server.close();
    if (storage) Object.defineProperty(globalThis, "localStorage", storage);
    else delete globalThis.localStorage;
  }
});

async function reviewHandlers(overrides = {}) {
  // Exercise the actual request handlers, using the same approach as chatLifecycle.test.js.
  const source = (await readFile(new URL("../components/ProposalReview.jsx", import.meta.url), "utf8")).replaceAll("\r\n", "\n");
  const reviewExpression = source.split("  const currentReview = ")[1]?.split(";\n")[0];
  assert.ok(reviewExpression);
  const reviewFor = new Function("proposal", "review", `return ${reviewExpression};`);
  const state = { review: reviewed, operation: "checked-operation", feedback: {}, edits: { p1: "Nháp Điều 2.", p2: "Nháp Điều 4." }, busy: false, error: "", status: "", calls: [] };
  const context = {
    contractId: "contract", conversationId: "chat", provider: "standard", busy: false,
    edits: state.edits, currentReview: reviewFor(proposals[0], state.review), operation: "checked-operation",
    crypto: { randomUUID: () => "new-operation" },
    setReview(value) { state.review = value; }, setOperation(value) { state.operation = value; },
    setFeedback(update) { state.feedback = update(state.feedback); }, setElapsed() {},
    setEdits(update) { state.edits = update(state.edits); }, setBusy(value) { state.busy = value; },
    setError(value) { state.error = value; }, setStatus(value) { state.status = value; },
    async reviewProposals(_id, payload) { state.calls.push(payload); return { version_id: "v1", proposals: [{ ...proposals[1], proposal_id: "checked-p2", source_proposal_id: "p2" }] }; },
    async applyProposals(_id, payload) { state.calls.push(payload); return { applied_proposal_ids: ["checked-p1", "p1"], version_id: "v2" }; },
    onApplied(result) { state.applied = result; },
    ...overrides,
  };
  const handler = (signature, args) => {
    const body = source.split(`  const ${signature} => {\n`)[1]?.split("\n  };\n")[0];
    assert.ok(body, signature);
    return new Function(...Object.keys(context), `return async (${args}) => {${body}\n};`)(...Object.values(context));
  };
  return { state, reviewFor, checked: handler("checked = async (proposal)", "proposal"), apply: handler("apply = async ()", "") };
}

test("review results use their source proposal ID and cannot approve a different or already applied draft", async () => {
  const { reviewFor } = await reviewHandlers();
  assert.equal(reviewFor(proposals[0], reviewed), reviewed);
  assert.equal(reviewFor(proposals[1], reviewed), null);
  assert.equal(reviewFor({ ...proposals[0], applied_version_id: "v2" }, reviewed), null);
  assert.equal(reviewFor(proposals[0], null), null);
});

test("checking sends the selected edited text and invalidates previous approval even when the request fails", async () => {
  const { state, checked } = await reviewHandlers();
  await checked(proposals[1]);
  assert.deepEqual(state.calls[0].edits, [{ proposal_id: "p2", revised_text: "Nháp Điều 4." }]);
  assert.equal(state.operation, "new-operation");
  assert.equal(state.review.proposals[0].source_proposal_id, "p2");
  assert.equal(state.feedback.p2.source_proposal_id, "p2");
  assert.equal(state.busy, false);
  const failed = await reviewHandlers({ async reviewProposals() { throw new Error("Không kiểm tra được."); } });
  await failed.checked(proposals[1]);
  assert.equal(failed.state.review, null);
  assert.equal(failed.state.operation, null);
  assert.equal(failed.state.edits.p2, "Nháp Điều 4.");
  assert.equal(failed.state.error, "Không kiểm tra được.");
  assert.equal(failed.state.busy, false);
});

test("apply requires a current approval and keeps other drafts; failed apply preserves the retry operation", async () => {
  for (const overrides of [{ currentReview: null }, { operation: null }, { busy: true }]) {
    const { state, apply } = await reviewHandlers(overrides);
    await apply();
    assert.equal(state.calls.length, 0);
  }
  const { state, apply } = await reviewHandlers();
  await apply();
  assert.deepEqual(state.calls[0].proposal_ids, ["checked-p1"]);
  assert.equal(state.calls[0].operation_id, "checked-operation");
  assert.deepEqual(state.edits, { p2: "Nháp Điều 4." });
  assert.equal(state.review, null);
  assert.equal(state.operation, null);
  assert.equal(state.applied.version_id, "v2");
  const failed = await reviewHandlers({ async applyProposals() { throw new Error("Không áp dụng được."); } });
  await failed.apply();
  assert.equal(failed.state.operation, "checked-operation");
  assert.ok(failed.state.review);
  assert.equal(failed.state.edits.p1, "Nháp Điều 2.");
  assert.equal(failed.state.busy, false);
});
