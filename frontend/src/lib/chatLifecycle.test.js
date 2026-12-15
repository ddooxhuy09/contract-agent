import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { setImmediate as nextTurn } from "node:timers/promises";
import { createServer } from "vite";
import { createChatRequestGate } from "./chatRequest.js";

function deferred() {
  let resolve, reject;
  const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
}

async function sendHarness(refresh) {
  // Exercise the actual inline handler without adding DOM/test-only exports or dependencies.
  const source = (await readFile(new URL("../components/ChatTab.jsx", import.meta.url), "utf8")).replaceAll("\r\n", "\n");
  const body = source.split("  const send = async () => {\n")[1]?.split("\n  };\n")[0];
  assert.ok(body, "ChatTab send handler must be found");
  const state = { busy: false, status: "", error: "", notice: "", messages: [], conversations: [] };
  const requests = createChatRequestGate(), historyEpoch = { current: 1 };
  const context = {
    input: "Điều khoản nào cần ưu tiên sửa?", images: [], busy: false, loading: false,
    selectingImages: { current: false }, deleting: null, conversationId: "current-chat", loadedConversationId: "current-chat",
    requests, historyEpoch, requestRef: { current: null }, discussion: null, contractId: "contract", provider: "standard", versionId: "v1",
    crypto: { randomUUID: () => "question-id" }, discussionQuestion: text => text,
    setExpandedInput() {}, setInput() {}, setImages() {},
    setBusy(value) { state.busy = value; }, setStatus(value) { state.status = value; },
    setError(value) { state.error = value; }, setNotice(value) { state.notice = value; },
    setMessages(update) { state.messages = update(state.messages); },
    setConversations(value) { state.conversations = value; }, fetchConversations: () => refresh.promise,
    async streamChat(_contract, _question, _provider, onEvent) {
      onEvent("step", { label: "Đang kiểm chứng…" });
      onEvent("done", { answer: "Câu trả lời đã kiểm chứng.", message_id: "answer-id" });
    },
  };
  const send = new Function(...Object.keys(context), `return async () => {${body}\n};`)(...Object.values(context));
  return { state, requests, historyEpoch, send };
}

test("visible verified answer is not kept busy by a slow conversation-list refresh", async () => {
  const refresh = deferred();
  const { state, requests, send } = await sendHarness(refresh);
  const sending = send();
  try {
    await nextTurn();
    assert.equal(state.messages.at(-1)?.role, "assistant");
    assert.equal(state.busy, false);
    assert.equal(state.status, "");
    assert.equal(requests.pending, false);
  } finally {
    refresh.resolve({ conversations: [{ conversation_id: "current-chat" }] });
    await sending;
  }
});

test("refresh failure after a successful answer is a notice, not a failed chat", async () => {
  const refresh = deferred();
  const { state, send } = await sendHarness(refresh);
  const sending = send();
  await nextTurn();
  refresh.reject(new Error("Không tải được danh sách hội thoại."));
  await sending;
  await nextTurn();
  assert.equal(state.messages.at(-1)?.text, "Câu trả lời đã kiểm chứng.");
  assert.equal(state.busy, false);
  assert.equal(state.error, "");
  assert.match(state.notice, /Không tải được danh sách hội thoại/);
});

test("a late list refresh cannot overwrite a newer conversation or request", async () => {
  const refresh = deferred();
  const { state, historyEpoch, send } = await sendHarness(refresh);
  const sending = send();
  await nextTurn();
  historyEpoch.current++;
  refresh.resolve({ conversations: [{ conversation_id: "old-chat" }] });
  await sending;
  await nextTurn();
  assert.deepEqual(state.conversations, []);
});

test("done is terminal even when the server keeps the transport open or sends trailing frames", async t => {
  const server = await createServer({ server: { middlewareMode: true, hmr: false, watch: null } });
  const eof = deferred(), cancellation = deferred(), events = [];
  let reads = 0, cancelled = false, released = false, settled = false;
  const reader = {
    read() {
      if (++reads === 1) return Promise.resolve({ done: false, value: new TextEncoder().encode(
        'event: step\ndata: {"label":"Kiểm chứng"}\n\nevent: done\ndata: {"answer":"Đã kiểm"}\n\nevent: step\ndata: {"label":"Không được xử lý tiếp"}\n\n') });
      return eof.promise;
    },
    async cancel() { cancelled = true; eof.resolve({ done: true }); await cancellation.promise; },
    releaseLock() { released = true; },
  };
  t.mock.method(globalThis, "fetch", async () => ({ ok: true, body: { getReader: () => reader } }));
  let running;
  try {
    const { streamChat } = await server.ssrLoadModule("/src/api.js");
    running = streamChat("c", "q", "standard", (event, data) => events.push({ event, data })).then(() => { settled = true; });
    await nextTurn();
    assert.deepEqual(events.map(row => row.event), ["step", "done"]);
    assert.equal(settled, true);
    assert.equal(reads, 1);
    assert.equal(cancelled, true);
    assert.equal(released, true);
  } finally {
    cancellation.resolve();
    eof.resolve({ done: true });
    await running;
    await server.close();
  }
});

test("EOF before a terminal event stays an error and releases the reader", async t => {
  const server = await createServer({ server: { middlewareMode: true, hmr: false, watch: null } });
  let cancelled = false, released = false;
  const reader = {
    async read() { return { done: true }; },
    async cancel() { cancelled = true; },
    releaseLock() { released = true; },
  };
  t.mock.method(globalThis, "fetch", async () => ({ ok: true, body: { getReader: () => reader } }));
  try {
    const { streamChat } = await server.ssrLoadModule("/src/api.js");
    await assert.rejects(streamChat("c", "q", "standard", () => assert.fail("no answer was received")), /Kết nối bị ngắt/);
    assert.equal(cancelled, true);
    assert.equal(released, true);
  } finally { await server.close(); }
});
