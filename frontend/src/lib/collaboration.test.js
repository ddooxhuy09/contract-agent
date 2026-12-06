import test from "node:test";
import assert from "node:assert/strict";
import { historyMessages, sourcePaths } from "./collaboration.js";
import { riskKey } from "./riskDisplay.js";

test("saved version transitions remain between the correct historical turns", () => {
  const messages = historyMessages([
    { question: "old", answer: "a", created_at: "2026-12-01T01:00:00Z", version_id: "v1", legal_sources: [{ path: "law.a1" }] },
    { question: "new", answer: "b", created_at: "2026-12-01T03:00:00Z", version_id: "v2" },
  ], [{ report_id: "r2", version_id: "v2", created_at: "2026-12-01T02:00:00Z" }]);
  assert.deepEqual(messages.map((m) => m.role), ["user", "assistant", "system", "user", "assistant"]);
  assert.equal(messages[1].legal_sources[0].path, "law.a1");
  assert.equal(messages[2].report_id, "r2");
  assert.equal(messages[4].version_id, "v2");
});
test("report links survive filtering and sorting by using persisted item IDs", () => {
  const risk = { item_id: "stable-id", clause_ref: "Điều 1", severity: "warning" };
  assert.equal(riskKey(risk, 0), riskKey(risk, 99));
  assert.equal(riskKey(risk, 3), "stable-id");
});

test("aggregated sources graph the cited article and respect the graph API limit", () => {
  assert.equal(sourcePaths(Array.from({ length: 20 }, (_, i) => ({ path: `law.D${i}` }))).length, 12);
  assert.deepEqual(sourcePaths([{ path: "law.D127.K1", evidence_paths: ["law.D127.K1", "law.D127.K2"] }, { path: "law.D127.K2" }, {}]), ["law.D127", "law.D127.K2"]);
});
