import test from "node:test";
import assert from "node:assert/strict";
import { createChatRequestGate, validateChatImages } from "./chatRequest.js";
import { historyMessages } from "./collaboration.js";

test("double click and Enter cannot start a second request before React renders", () => {
  const gate = createChatRequestGate(), first = gate.begin();
  assert.ok(first);
  assert.equal(gate.begin(), null);
  assert.equal(gate.owns(first), true);
  gate.finish(first);
  const next = gate.begin();
  gate.finish(first);
  assert.equal(gate.owns(next), true);
  assert.equal(gate.owns(first), false);
});

test("leaving a contract invalidates late events and cannot unlock a newer request", () => {
  const gate = createChatRequestGate(), old = gate.begin();
  gate.invalidate();
  assert.equal(old.signal.aborted, true);
  const next = gate.begin();
  assert.equal(gate.owns(old), false);
  gate.finish(old);
  assert.equal(gate.pending, true);
  gate.finish(next);
  assert.equal(gate.pending, false);
});

test("success, error and abort allow sending again", () => {
  for (const state of ["completed", "error", "cancelled"]) {
    const gate = createChatRequestGate(), request = gate.begin();
    if (state === "cancelled") gate.invalidate(); else gate.finish(request);
    assert.ok(gate.begin());
  }
});

test("image validation counts previous selections and checks every selected file", () => {
  const limits = { max_count: 4, max_bytes: 2_097_152, mime_types: ["image/png", "image/jpeg"] };
  const png = { size: 100, type: "image/png" };
  validateChatImages([png, png], 2, limits);
  assert.throws(() => validateChatImages([png, png], 3, limits), /4/);
  assert.throws(() => validateChatImages([png, { size: 1, type: "text/plain" }], 0, limits), /PNG/);
  assert.throws(() => validateChatImages([{ ...png, size: limits.max_bytes + 1 }], 0, limits), /2 MB/);
  assert.throws(() => validateChatImages([png], 0, null), /giới hạn/);
});

test("history restores all images on the matching question and retains answer identity", () => {
  const images = [{ name: "one.png", data_url: "data:image/png;base64,one" }, { name: "two.jpg", data_url: "data:image/jpeg;base64,two" }];
  const messages = historyMessages([{ message_id: "answer-id", question: "question", answer: "answer", images }]);
  assert.deepEqual(messages[0].images, images);
  assert.equal(messages[0].message_id, "answer-id:question");
  assert.equal(messages[1].message_id, "answer-id");
  assert.equal(messages[1].text, "answer");
});
