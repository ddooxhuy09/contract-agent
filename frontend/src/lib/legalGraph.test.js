import test from "node:test";
import assert from "node:assert/strict";
import { provisionFocus, zoomProvisionAt, provisionCardSize } from "./legalGraph.js";

test("selection lights direct relations and full ancestor paths, excluding other branches", () => {
  const nodes = [{ id: "doc" }, { id: "article", parent: "doc" }, { id: "clause", parent: "article" }, { id: "ref" }, { id: "other" }];
  const edges = [{ source: "clause", target: "ref" }, { source: "ref", target: "other" }];
  assert.deepEqual([...provisionFocus("clause", nodes, edges)].sort(), ["article", "clause", "doc", "ref"]);
  assert.deepEqual([...provisionFocus("ref", nodes, edges, false)].sort(), ["clause", "other", "ref"]);
  assert.equal(provisionFocus(null, nodes, edges).size, 0);
  assert.deepEqual([...provisionFocus("clause", nodes, [])].sort(), ["article", "clause", "doc"]);
});

test("malformed cyclic parents do not hang selection", () => {
  assert.deepEqual([...provisionFocus("a", [{ id: "a", parent: "b" }, { id: "b", parent: "a" }], [])], ["a", "b"]);
});

test("zoom keeps the point under the cursor fixed after panning and repeated zooms", () => {
  const anchor = { x: 820, y: 530 };
  const initial = { zoom: 1.5, panX: -210, panY: 45, yaw: 20 };
  const point = { x: (anchor.x - initial.panX) / initial.zoom, y: (anchor.y - initial.panY) / initial.zoom };
  let view = initial;
  for (const factor of [1.1, 1.1, 1 / 1.1, 100, 1.1, 0.001, 0.9]) {
    view = zoomProvisionAt(view, anchor, factor);
    assert.ok(Math.abs(point.x * view.zoom + view.panX - anchor.x) < 1e-9);
    assert.ok(Math.abs(point.y * view.zoom + view.panY - anchor.y) < 1e-9);
    assert.ok(view.zoom >= 0.4 && view.zoom <= 6);
    assert.equal(view.yaw, 20);
  }
});

test("provision cards reserve width for the full legal status, not only the short title", () => {
  const card = provisionCardSize("Khoản 1", "Hết hiệu lực một phần");
  assert.ok(card.width >= "Hết hiệu lực một phần".length * 6 + 44);
  assert.ok(card.width > provisionCardSize("Khoản 1", "Còn hiệu lực").width);
  assert.ok(provisionCardSize("Văn bản có tên rất dài để kiểm tra kích thước", "Còn hiệu lực", true).width > card.width);
});
