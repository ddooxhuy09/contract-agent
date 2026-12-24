import test from "node:test";
import assert from "node:assert/strict";
import { createAnalysisProcess } from "./analysisProcess.js";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

function deferred() {
  let resolve, reject;
  const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
}

test("pause and continue preserve the same analysis; double clicks cannot start another run or control", async () => {
  const analysis = deferred(), command = deferred(), states = [], calls = [], commands = [];
  const process = createAnalysisProcess((...args) => { calls.push(args); return analysis.promise; },
    (...args) => { commands.push(args); return args[2] === "continue" ? Promise.resolve({ status: "running" }) : command.promise; }, state => states.push(state));
  const run = process.run("contract", "provider", true);
  await assert.rejects(process.run("other"), /đang được phân tích/);
  const pause = process.change("pause");
  await process.change("pause");
  assert.equal(commands.length, 1);
  command.resolve({ status: "paused" });
  await pause;
  assert.equal(states.at(-1).status, "paused");
  await process.change("continue");
  assert.equal(states.at(-1).status, "running");
  assert.equal(commands[1][1], calls[0][3]);
  assert.equal(calls.length, 1);
  assert.deepEqual(calls[0].slice(0, 3), ["contract", "provider", true]);
  analysis.resolve({ analysis: {}, risks: [] });
  assert.deepEqual(await run, { analysis: {}, risks: [] });
  assert.equal(states.at(-1), null);
  assert.equal(process.pending, false);
});

test("cancel waits for backend acknowledgement and suppresses only the cancellation error", async () => {
  const analysis = deferred(), states = [];
  const process = createAnalysisProcess(() => analysis.promise, async () => ({ status: "cancelling" }), state => states.push(state));
  const run = process.run("contract");
  await process.change("cancel");
  assert.equal(states.at(-1).status, "cancelling");
  assert.equal(process.pending, true);
  analysis.reject(Object.assign(new Error("cancelled"), { code: "analysis_cancelled" }));
  assert.equal(await run, null);
  assert.equal(process.pending, false);
  const failed = createAnalysisProcess(async () => { throw new Error("server failed"); }, () => {}, () => {});
  await assert.rejects(failed.run("contract"), /server failed/);
  assert.equal(failed.pending, false);
});

test("late controls cannot resurrect a completed run or change a newer run", async () => {
  const first = deferred(), second = deferred(), command = deferred(), states = [];
  let calls = 0;
  const process = createAnalysisProcess(() => ++calls === 1 ? first.promise : second.promise,
    () => command.promise, state => states.push(state));
  const run = process.run("first");
  const pause = process.change("pause");
  first.resolve({});
  await run;
  const next = process.run("second");
  command.resolve({ status: "paused" });
  await pause;
  assert.equal(states.at(-1).contractId, "second");
  assert.equal(states.at(-1).status, "running");
  second.resolve({});
  await next;
  assert.equal(states.at(-1), null);
});

test("failed controls keep the run available for retry", async () => {
  const analysis = deferred(), states = [];
  let attempts = 0;
  const process = createAnalysisProcess(() => analysis.promise, async () => {
    if (++attempts === 1) throw new Error("connection lost");
    return { status: "paused" };
  }, state => states.push(state));
  const run = process.run("contract");
  await process.change("pause");
  assert.equal(states.at(-1).status, "running");
  assert.equal(states.at(-1).error, "connection lost");
  assert.equal(states.at(-1).action, null);
  await process.change("pause");
  assert.equal(states.at(-1).status, "paused");
  assert.equal(states.at(-1).error, null);
  analysis.resolve({});
  await run;
});

test("analysis controls expose pause, continue and cancel with disabled pending states", async () => {
  const server = await createServer({ server: { middlewareMode: true, hmr: false, watch: null } });
  try {
    const { default: Controls } = await server.ssrLoadModule("/src/components/AnalysisControls.jsx");
    const render = process => renderToStaticMarkup(createElement(Controls, { process, onAction() {} }));
    assert.equal(render(null), "");
    assert.match(render({ status: "running" }), /Tạm dừng/);
    assert.match(render({ status: "running" }), /Hủy phân tích/);
    assert.match(render({ status: "paused" }), /Tiếp tục/);
    assert.match(render({ status: "paused" }), /tiếp tục từ phần đã phân tích/);
    assert.equal((render({ status: "running", action: "pause" }).match(/disabled=""/g) || []).length, 2);
    assert.equal((render({ status: "cancelling" }).match(/disabled=""/g) || []).length, 2);
    assert.match(render({ status: "running", error: "Mất kết nối" }), /role="alert"[^>]*>Mất kết nối/);
  } finally {
    await server.close();
  }
});
