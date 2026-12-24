import test from "node:test";
import assert from "node:assert/strict";
import { tmpdir } from "node:os";
import { createServer } from "vite";

test("chat validation errors show useful messages without serializing detail objects", async (t) => {
  const server = await createServer({ configFile: false, envFile: false, cacheDir: `${tmpdir()}/contractlens-api-errors-cache`,
    server: { middlewareMode: true, hmr: false, watch: null } });
  try {
    const { streamChat } = await server.ssrLoadModule("/src/api.js");
    const cases = [
      { detail: [{ type: "string_too_long", loc: ["body", "question"], msg: "Too long", ctx: { max_length: 40000 } }],
        expected: "Câu hỏi và trích đoạn đính kèm quá dài (tối đa 40.000 ký tự)." },
      { detail: [{ loc: ["body", "images"], msg: "Ảnh đính kèm không hợp lệ." }], expected: "Ảnh đính kèm không hợp lệ." },
      { detail: "Câu hỏi chưa hợp lệ.", expected: "Câu hỏi chưa hợp lệ." },
      { detail: {}, expected: "Unprocessable Entity" },
    ];
    for (const item of cases) {
      await t.test(item.expected, async (subtest) => {
        subtest.mock.method(globalThis, "fetch", async () => new Response(JSON.stringify({ detail: item.detail, code: "fixture-validation" }),
          { status: 422, statusText: "Unprocessable Entity", headers: { "Content-Type": "application/json" } }));
        await assert.rejects(streamChat("fixture-contract", "Câu hỏi", "configured", () => {}),
          { message: item.expected, code: "fixture-validation" });
      });
    }
  } finally {
    await server.close();
  }
});
