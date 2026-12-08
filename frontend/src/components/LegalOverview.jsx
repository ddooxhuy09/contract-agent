import { useEffect, useRef, useState } from "react";
import cytoscape from "cytoscape";
import { fetchLegalRelationNetwork } from "../api";
import { docLabel, statusColor, zoomBy } from "../lib/legalGraph";

const PAGE_SIZE = 80;
const OVERVIEW_EDGES = 480;
const MAX_LABELS = 50;

const STYLE = [
  {
    selector: "node",
    style: {
      "background-color": "data(color)",
      color: "#1e293b",
      "text-valign": "bottom",
      "text-wrap": "ellipsis",
      "text-background-color": "#ffffff",
      "text-background-opacity": 0.9,
      opacity: 0.85,
    },
  },
  { selector: "edge", style: { "line-color": "#94a3b8", opacity: 0.22, "curve-style": "haystack" } },
  { selector: ".faded", style: { opacity: 0.06, "text-opacity": 0 } },
  { selector: "node.named", style: { label: "data(label)" } },
  { selector: "node.lit", style: { opacity: 1 } },
  { selector: "edge.lit", style: { opacity: 0.8, "line-color": "#2563eb" } },
];

/**
 * Keeps dots, lines and text the same size on screen at any zoom, so zooming in spreads them apart.
 * Names the best-connected documents first and skips any label that would overlap another.
 */
function restyle(cy, focus) {
  const px = 1 / cy.zoom();
  const rank = (node) => (node.id() === focus?.id() ? Infinity : node.degree());
  const candidates = (focus ? focus.closedNeighborhood().nodes() : cy.nodes()).toArray().sort((a, b) => rank(b) - rank(a));
  const taken = [];
  cy.batch(() => {
    cy.nodes().removeClass("named").forEach((node) => {
      const size = Math.min(24, 7 + 2 * Math.sqrt(node.degree())) * px;
      node.style({
        width: size,
        height: size,
        "font-size": 11 * px,
        "text-margin-y": 3 * px,
        "text-max-width": 120 * px,
        "text-background-padding": 2 * px,
      });
    });
    cy.edges().forEach((edge) => {
      edge.style("width", (edge.hasClass("lit") ? 1.6 : 0.6) * px);
    });
    for (const node of candidates) {
      if (taken.length >= MAX_LABELS) break;
      const { x, y } = node.renderedPosition();
      if (x < 0 || y < 0 || x > cy.width() || y > cy.height()) continue;
      if (taken.some((p) => Math.abs(p.x - x) < 135 && Math.abs(p.y - y) < 26)) continue;
      taken.push({ x, y });
      node.addClass("named");
    }
  });
}

/** The whole network at a glance; picking a node hands it to the focus view. */
export default function LegalOverview({ hidden, onOpen }) {
  const canvasRef = useRef(null);
  const cyRef = useRef(null);
  const [status, setStatus] = useState({ loading: true, message: "Đang tải mạng lưới…" });
  const [hover, setHover] = useState(null);

  useEffect(() => {
    const task = new AbortController();
    const cy = cytoscape({ container: canvasRef.current, style: STYLE, minZoom: 0.05, maxZoom: 4 });
    cyRef.current = cy;
    cy.on("tap", "node", (e) => onOpen(e.target.data("doc")));
    cy.on("mouseover", "node", (e) => {
      const node = e.target;
      canvasRef.current.style.cursor = "pointer";
      cy.batch(() => {
        cy.elements().addClass("faded");
        node.closedNeighborhood().removeClass("faded").addClass("lit");
      });
      restyle(cy, node);
      const point = node.renderedPosition();
      setHover({
        doc: node.data("doc"),
        x: Math.max(8, Math.min(point.x + 16, cy.width() - 292)),
        y: Math.max(8, Math.min(point.y + 16, cy.height() - 110)),
      });
    });
    cy.on("mouseout", "node", () => {
      canvasRef.current.style.cursor = "";
      cy.elements().removeClass("faded lit");
      restyle(cy);
      setHover(null);
    });
    cy.on("pan zoom", () => setHover(null));
    let timer;
    cy.on("viewport", () => {
      clearTimeout(timer);
      timer = setTimeout(() => restyle(cy), 80);
    });
    const observer = new ResizeObserver(() => cy.resize());
    observer.observe(canvasRef.current);

    const load = async () => {
      const nodes = new Map();
      const edges = new Map();
      try {
        let more = true;
        for (let offset = 0; more && offset < OVERVIEW_EDGES; offset += PAGE_SIZE) {
          const data = await fetchLegalRelationNetwork({ limit: PAGE_SIZE, offset }, { signal: task.signal });
          if (task.signal.aborted) return;
          data.nodes.forEach((doc) => nodes.set(doc.id, doc));
          data.edges.forEach((edge) => edges.set(edge.id, edge));
          more = data.has_more;
          setStatus({ loading: true, message: `Đang tải mạng lưới… ${edges.size} liên kết` });
        }
        // golden-angle spiral as the starting point of the force layout
        const placed = [...nodes.values()].map((doc, i) => ({
          group: "nodes",
          data: { id: doc.id, label: docLabel(doc), color: statusColor(doc), doc },
          position: { x: Math.cos(i * 2.399963) * 25 * Math.sqrt(i + 1), y: Math.sin(i * 2.399963) * 25 * Math.sqrt(i + 1) },
        }));
        cy.add([
          ...placed,
          ...[...edges.values()]
            .filter((e) => nodes.has(e.source) && nodes.has(e.target))
            .map((e) => ({ group: "edges", data: { id: e.id, source: e.source, target: e.target } })),
        ]);
        cy.layout({ name: "cose", animate: false, randomize: false, numIter: 220, nodeRepulsion: 14000, idealEdgeLength: 120 }).run();
        cy.fit(undefined, 40);
        restyle(cy);
        setStatus({ loading: false, empty: cy.nodes().length === 0, message: `${cy.nodes().length} văn bản · ${cy.edges().length} liên kết (một phần của kho dữ liệu)` });
      } catch (error) {
        if (!task.signal.aborted) setStatus({ loading: false, error: error.message || "Không tải được đồ thị." });
      }
    };
    load();

    return () => {
      task.abort();
      clearTimeout(timer);
      observer.disconnect();
      cy.destroy();
      cyRef.current = null;
    };
  }, [onOpen]);

  return (
    <section className={`lkg-stage lkg-overview ${hidden ? "lkg-hidden" : ""}`} aria-label="Mạng lưới văn bản" aria-busy={status.loading}>
      <div className="lkg-canvas" ref={canvasRef} />
      {(status.loading || status.empty || status.error) && <div className="lkg-empty" role={status.error ? "alert" : "status"}>
        <span className="material-symbols-outlined" aria-hidden="true">{status.error ? "cloud_off" : "hub"}</span>
        <h2>{status.loading ? "Đang tải mạng lưới pháp luật…" : status.error ? "Chưa tải được mạng lưới" : "Chưa có văn bản trong mạng lưới"}</h2>
        <p>{status.error || (status.loading ? "Các văn bản và quan hệ sẽ xuất hiện tại đây." : "Thử tìm một văn bản theo số hiệu hoặc tên ở phía trên.")}</p>
      </div>}
      <p className="lkg-hint" role="status">
        {status.error || status.message} · Rê chuột để xem, bấm để mở, cuộn để phóng to
      </p>
      {hover && (
        <div className="lkg-hover" style={{ left: hover.x, top: hover.y }}>
          <strong>{hover.doc.title}</strong>
          <p>{[hover.doc.document_number, hover.doc.legal_status].filter(Boolean).join(" · ")}</p>
        </div>
      )}
      <div className="lkg-zoom">
        <button type="button" onClick={() => cyRef.current?.fit(undefined, 40)}><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Vừa khung">fit_screen</span><span className="sr-only">Vừa khung</span></button>
        <button type="button" aria-label="Phóng to" onClick={() => zoomBy(cyRef.current, 1.25)}>
          <span className="material-symbols-outlined" aria-hidden="true">add</span>
        </button>
        <button type="button" aria-label="Thu nhỏ" onClick={() => zoomBy(cyRef.current, 0.8)}>
          <span className="material-symbols-outlined" aria-hidden="true">remove</span>
        </button>
      </div>
    </section>
  );
}
