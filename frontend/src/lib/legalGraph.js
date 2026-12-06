/** Shared vocabulary of the legal graph screens. */

// Node colour = legal effect status (legal_documents.eff_flag). Anything else is "unknown".
export const STATUS_LEGEND = [
  ["#16804a", "Còn hiệu lực", ["Còn hiệu lực"]],
  ["#d97706", "Hết/ngưng một phần", ["Hết hiệu lực một phần", "Ngưng hiệu lực một phần"]],
  ["#dc2626", "Hết hiệu lực", ["Hết hiệu lực toàn bộ", "Không còn phù hợp"]],
  ["#2563eb", "Chưa có hiệu lực", ["Chưa có hiệu lực"]],
  ["#94a3b8", "Chưa xác định", []],
];

export const statusColor = (doc) =>
  (STATUS_LEGEND.find(([, , values]) => values.includes(doc.legal_status)) || STATUS_LEGEND.at(-1))[0];

// "Không số" (no number) is a placeholder in the corpus, so the title says more.
export const docLabel = (doc) => {
  const number = /^không số$/i.test(doc.document_number?.trim()) ? "" : doc.document_number;
  return String(number || doc.title || "Văn bản").slice(0, 60);
};

// In display order. [type, colour, label when the other document acts on this one, label when this one acts]
const RELATIONS = [
  ["SUPERSEDES", "#dc2626", "Bị thay thế bởi", "Thay thế cho"],
  ["REPEALS", "#dc2626", "Bị bãi bỏ bởi", "Bãi bỏ"],
  ["SUSPENDS", "#dc2626", "Bị ngưng/đình chỉ bởi", "Ngưng/đình chỉ"],
  ["AMENDS", "#d97706", "Được sửa đổi bởi", "Sửa đổi"],
  ["ADDS", "#d97706", "Được bổ sung bởi", "Bổ sung"],
  ["CORRECTS", "#d97706", "Được đính chính bởi", "Đính chính"],
  ["DETAILS", "#0d9488", "Được quy định chi tiết bởi", "Quy định chi tiết cho"],
  ["GUIDES", "#0d9488", "Được hướng dẫn bởi", "Hướng dẫn"],
  ["EXPLAINS", "#0d9488", "Được giải thích bởi", "Giải thích"],
  ["CONSOLIDATES", "#7c3aed", "Được hợp nhất tại", "Hợp nhất"],
  ["CITES", "#2563eb", "Được dẫn chiếu bởi", "Dẫn chiếu đến"],
  ["BASED_ON", "#64748b", "Là căn cứ ban hành của", "Căn cứ ban hành"],
  ["ANNOUNCES", "#7c3aed", "Được công bố bởi", "Công bố"],
  ["TRANSLATES", "#7c3aed", "Có bản dịch", "Bản dịch của"],
];

const order = (type) => {
  const index = RELATIONS.findIndex(([name]) => name === type);
  return index < 0 ? RELATIONS.length : index;
};

/** Colour and label of a relation, seen from the acting document (outgoing) or the affected one. */
export function relationStyle(type, outgoing) {
  const [, color = "#7c3aed", incoming = type, acting = type] = RELATIONS[order(type)] || [];
  return { color, label: outgoing ? acting : incoming };
}

/** Add key, label and colour to the API groups and sort the important ones first. */
export function describeGroups(groups) {
  return [...groups]
    .sort((a, b) => order(a.type) - order(b.type))
    .map((group) => ({
      ...group,
      key: `${group.type}:${group.direction}`,
      ...relationStyle(group.type, group.direction !== "incoming"),
    }));
}

/** Zoom around the middle of the canvas, not its top-left corner. */
export function zoomBy(cy, factor) {
  cy?.zoom({ level: cy.zoom() * factor, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } });
}

/** Keep direct relations and their ancestor paths visible when selecting a provision. */
export function provisionFocus(selected, nodes, edges, hierarchy = true) {
  const focused = new Set(selected ? [selected] : []);
  for (const edge of edges) {
    if (edge.source === selected) focused.add(edge.target);
    if (edge.target === selected) focused.add(edge.source);
  }
  const parents = new Map(nodes.map((node) => [node.id, node.parent]));
  for (const id of [...focused]) {
    const visited = new Set([id]);
    let parent = parents.get(id);
    while (hierarchy && parents.has(parent) && !visited.has(parent)) {
      focused.add(parent);
      visited.add(parent);
      parent = parents.get(parent);
    }
  }
  return focused;
}

/** Preserve the graph point under the cursor, including when already panned or zoomed. */
export function zoomProvisionAt(view, anchor, factor) {
  const zoom = Math.min(6, Math.max(0.4, view.zoom * factor));
  const ratio = zoom / view.zoom;
  return {
    ...view,
    zoom,
    panX: anchor.x - (anchor.x - view.panX) * ratio,
    panY: anchor.y - (anchor.y - view.panY) * ratio,
  };
}

/** Reserve space for both lines plus the status dot and padding. */
export function provisionCardSize(label, status, isDocument = false) {
  return {
    width: Math.max(138, label.length * (isDocument ? 8 : 7.5) + 32, status.length * 6 + 44),
    height: 54,
  };
}
