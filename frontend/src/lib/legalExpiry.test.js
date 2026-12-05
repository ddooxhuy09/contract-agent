import test from "node:test";
import assert from "node:assert/strict";
import { legalExpiryItems } from "./legalExpiry.js";

test("one warning includes upcoming sources once, with date and provision", () => {
  const item = { doc_num: "LAW", provision_location: "Điều 7", ngay_thay_doi: "2027-01-01", so_ngay: 30 };
  assert.deepEqual(legalExpiryItems([item, item, { ...item, so_ngay: -1 }, { ...item, so_ngay: 366 }]), [{ ...item, label: "LAW · Điều 7" }]);
  assert.deepEqual(legalExpiryItems(), []);
});
