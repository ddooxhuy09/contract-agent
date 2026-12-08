import test from "node:test";
import assert from "node:assert/strict";
import { completenessNotes } from "./riskDisplay.js";

test("supplemental notes omit checklist duplicates and retain distinct consequences and actions", () => {
  const risks = [{ impact: ["Nguy cơ tranh chấp.", "nguy cơ tranh chấp"], actions: ["Bổ sung nơi làm việc.", "Thống nhất thời hạn bổ sung."] }];
  assert.deepEqual(completenessNotes(risks, [{ con_thieu: ["Bổ sung nơi làm việc"] }]), {
    impact: ["Nguy cơ tranh chấp."],
    actions: ["Thống nhất thời hạn bổ sung."],
  });
});

test("no supplemental notes remain when all content is already in the checklist", () => {
  assert.deepEqual(completenessNotes([{ impact: ["Rủi ro tranh chấp"], actions: ["Bổ sung thông tin"] }], [
    { note: "Rủi ro tranh chấp.", con_thieu: ["Bổ sung thông tin."] },
  ]), { impact: [], actions: [] });
});
