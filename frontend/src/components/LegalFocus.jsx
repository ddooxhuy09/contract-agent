import { useEffect, useRef, useState } from "react";
import { formatDate } from "../lib/presentation";
import cytoscape from "cytoscape";
import { fetchLegalNeighborhood } from "../api";
import { describeGroups, docLabel, statusColor, zoomBy } from "../lib/legalGraph";

const ROW = 42;
const GROUP_GAP = 26;
const OPEN_BY_DEFAULT = ["SUPERSEDES", "REPEALS", "SUSPENDS", "AMENDS", "ADDS"];

const STYLE = [
  {
    selector: "node",
    style: {
      shape: "round-rectangle",
      width: 190,
      height: 32,
      label: "data(label)",
      "text-valign": "center",
      "text-halign": "center",
      "text-wrap": "ellipsis",
      "text-max-width": 176,
      "font-size": 12,
      color: "#1e293b",
      "background-color": "#ffffff",
      "border-width": 2,
      "border-color": "data(color)",
    },
  },
  {
    selector: "node[kind = 'center']",
    style: {
      width: 210,
      height: 50,
      "font-size": 14,
      "font-weight": "bold",
      color: "#ffffff",
      "background-color": "#1e3a5f",
      "border-width": 4,
    },
  },
  {
    selector: "node[kind = 'group']",
    style: {
      width: 215,
      height: 34,
      "text-max-width": 205,
      "font-weight": "bold",
      color: "#ffffff",
      "background-color": "data(color)",
      "border-width": 0,
    },
  },
  { selector: "node[kind = 'more']", style: { "border-style": "dashed", color: "#64748b" } },
  { selector: "node:active", style: { "overlay-opacity": 0.08 } },
  {
    selector: "edge",
    style: {
      width: 1.4,
      "line-color": "data(color)",
      "target-arrow-color": "data(color)",
      "curve-style": "taxi",
      "taxi-direction": "horizontal",
      "line-opacity": 0.55,
    },
  },
  { selector: "edge[arrow = 1]", style: { "target-arrow-shape": "triangle" } },
];

/** Left column = documents acting on this one, right column = documents it acts on. */
function layout(doc, groups) {
  const elements = [
    {
      data: { id: "center", kind: "center", label: docLabel(doc), color: statusColor(doc), doc },
      position: { x: 0, y: 0 },
    },
  ];
  for (const [direction, side] of [["incoming", -1], ["outgoing", 1]]) {
    const mine = groups.filter((g) => g.direction === direction);
    if (!mine.length) continue;
    const shown = mine.length > 3 ? 3 : 6;
    const rows = mine.map((g) => Math.min(g.total, shown) + (g.total > shown ? 1 : 0));
    let y = -(rows.reduce((a, b) => a + b, 0) * ROW + (mine.length - 1) * GROUP_GAP) / 2 + ROW / 2;
    mine.forEach((group, index) => {
      const hub = `group:${group.key}`;
      const incoming = direction === "incoming";
      elements.push({
        data: { id: hub, kind: "group", label: `${group.label} · ${group.total}`, color: group.color, group: group.key },
        position: { x: side * 250, y: y + ((rows[index] - 1) * ROW) / 2 },
      });
      // Arrows always point from the acting document to the affected one.
      elements.push({
        data: {
          id: `e:${hub}`,
          source: incoming ? hub : "center",
          target: incoming ? "center" : hub,
          color: group.color,
          arrow: incoming ? 1 : 0,
        },
      });
      const leaves = group.documents.slice(0, shown).map((item) => ({
        kind: "doc",
        label: docLabel(item),
        color: statusColor(item),
        doc: item,
      }));
      if (group.total > shown)
        leaves.push({ kind: "more", label: `+${group.total - shown} văn bản khác`, color: "#cbd5e1", group: group.key });
      leaves.forEach((data, i) => {
        const id = `${group.key}:${i}`;
        elements.push({ data: { id, ...data }, position: { x: side * 490, y: y + i * ROW } });
        elements.push({
          data: {
            id: `e:${id}`,
            source: incoming ? id : hub,
            target: incoming ? hub : id,
            color: group.color,
            arrow: incoming ? 0 : 1,
          },
        });
      });
      y += rows[index] * ROW + GROUP_GAP;
    });
  }
  return elements;
}

export default function LegalFocus({ doc, onOpen }) {
  const canvasRef = useRef(null);
  const cyRef = useRef(null);
  const listRefs = useRef({});
  const [state, setState] = useState({});
  const [openGroups, setOpenGroups] = useState({});
  const [hover, setHover] = useState(null);

  useEffect(() => {
    const task = new AbortController();
    fetchLegalNeighborhood(doc.id, { signal: task.signal })
      .then((data) => setState({ id: doc.id, groups: describeGroups(data.groups) }))
      .catch((error) => {
        if (!task.signal.aborted) setState({ id: doc.id, error: error.message });
      });
    return () => task.abort();
  }, [doc.id]);

  const { groups, error } = state.id === doc.id ? state : {};

  const showGroup = (key) => {
    setOpenGroups((prev) => ({ ...prev, [key]: true }));
    listRefs.current[key]?.scrollIntoView({ block: "start", behavior: "smooth" });
  };

  const fit = () => {
    const cy = cyRef.current;
    if (!cy) return;
    // Always fit the width; a tall diagram stays readable (75%) and is panned vertically.
    const box = cy.elements().boundingBox();
    const byWidth = (cy.width() - 40) / box.w;
    const byHeight = (cy.height() - 60) / box.h;
    cy.zoom(Math.max(0.4, Math.min(1.1, byWidth, Math.max(byHeight, 0.75))));
    cy.center();
  };

  useEffect(() => {
    if (!groups) return;
    const cy = cytoscape({
      container: canvasRef.current,
      elements: layout(doc, groups),
      layout: { name: "preset" },
      style: STYLE,
      minZoom: 0.2,
      maxZoom: 2.5,
      autoungrabify: true,
    });
    cyRef.current = cy;
    fit();
    cy.on("tap", "node[kind = 'doc']", (e) => onOpen(e.target.data("doc")));
    cy.on("tap", "node[kind = 'more'], node[kind = 'group']", (e) => showGroup(e.target.data("group")));
    cy.on("mouseover", "node", (e) => {
      const target = e.target;
      canvasRef.current.style.cursor = target.data("kind") === "center" ? "default" : "pointer";
      const item = target.data("doc");
      if (!item) return;
      const point = target.renderedPosition();
      setHover({
        doc: item,
        x: Math.max(8, Math.min(point.x - 140, cy.width() - 292)),
        y: point.y + (target.renderedHeight() / 2 + 8),
      });
    });
    cy.on("mouseout", "node", () => {
      canvasRef.current.style.cursor = "";
      setHover(null);
    });
    cy.on("viewport", () => setHover(null));
    const observer = new ResizeObserver(() => cy.resize());
    observer.observe(canvasRef.current);
    return () => {
      observer.disconnect();
      cy.destroy();
      cyRef.current = null;
      setHover(null);
    };
  }, [doc, groups, onOpen]);

  const sourceUrl = /^https?:\/\//i.test(doc.source_url) ? doc.source_url : null;
  const replacedBy = (groups || []).filter(
    (g) => g.direction === "incoming" && ["SUPERSEDES", "REPEALS"].includes(g.type),
  );

  return (
    <div className="lkg-focus">
      <aside className="lkg-panel">
        <div className="lkg-card">
          <span className="lkg-badge" style={{ color: statusColor(doc), borderColor: statusColor(doc) }}>
            {doc.legal_status || "Chưa xác định hiệu lực"}
          </span>
          <h2>{docLabel(doc)}</h2>
          {doc.title && doc.title !== doc.document_number && <p>{doc.title}</p>}
          <p className="lkg-meta">{[doc.issuer, doc.issued_date && `Ban hành ${formatDate(doc.issued_date)}`].filter(Boolean).join(" · ")}</p>
          {sourceUrl ? (
            <a className="lkg-primary" href={sourceUrl} target="_blank" rel="noreferrer">
              Đọc toàn văn trên vbpl.vn ↗
            </a>
          ) : (
            <p className="lkg-meta">Kho chưa có link vbpl.vn cho văn bản này.</p>
          )}
        </div>
        {replacedBy.length > 0 && (
          <div className="lkg-warning" role="alert">
            <strong>Lưu ý: văn bản đã bị thay thế hoặc bãi bỏ (toàn bộ hoặc một phần)</strong>
            {replacedBy
              .flatMap((g) => g.documents)
              .slice(0, 3)
              .map((item) => (
                <button type="button" key={item.id} onClick={() => onOpen(item)}>
                  → {docLabel(item)}
                </button>
              ))}
          </div>
        )}
        {!groups && !error && <p role="status">Đang tải văn bản liên quan…</p>}
        {error && <p role="alert">{error}</p>}
        {groups?.length === 0 && <p>Dữ liệu chưa ghi nhận quan hệ nào cho văn bản này.</p>}
        {(groups || []).map((group) => {
          const open = openGroups[group.key] ?? OPEN_BY_DEFAULT.includes(group.type);
          return (
            <section key={group.key} ref={(el) => (listRefs.current[group.key] = el)}>
              <button
                type="button"
                className="lkg-group"
                aria-expanded={open}
                onClick={() => setOpenGroups((prev) => ({ ...prev, [group.key]: !open }))}
              >
                <i style={{ background: group.color }} />
                <span>{group.label}</span>
                <b>{group.total}</b>
                <span className="material-symbols-outlined" aria-hidden="true">{open ? "expand_less" : "expand_more"}</span>
              </button>
              {open && (
                <ul>
                  {group.documents.map((item) => (
                    <li key={item.id}>
                      <button type="button" onClick={() => onOpen(item)}>
                        <i style={{ background: statusColor(item) }} title={item.legal_status || "Chưa xác định"} />
                        <span>
                          <strong>{docLabel(item)}</strong>
                          <small>{item.title}</small>
                        </span>
                      </button>
                    </li>
                  ))}
                  {group.total > group.documents.length && (
                    <li className="lkg-meta">Chỉ liệt kê {group.documents.length} văn bản mới nhất.</li>
                  )}
                </ul>
              )}
            </section>
          );
        })}
        {groups && <p className="lkg-meta">Quan hệ lấy từ kho dữ liệu hiện có, có thể chưa đầy đủ.</p>}
      </aside>
      <section className="lkg-stage" aria-label="Sơ đồ quan hệ của văn bản">
        <div className="lkg-canvas" ref={canvasRef} />
        <p className="lkg-hint">Bên trái: văn bản tác động lên · Bên phải: văn bản bị tác động · Bấm để mở, kéo để di chuyển</p>
        {hover && (
          <div className="lkg-hover" style={{ left: hover.x, top: hover.y }}>
            <strong>{hover.doc.title}</strong>
            <p>{[hover.doc.document_number, hover.doc.legal_status].filter(Boolean).join(" · ")}</p>
          </div>
        )}
        <div className="lkg-zoom">
          <button type="button" onClick={fit}><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Vừa khung">fit_screen</span><span className="sr-only">Vừa khung</span></button>
          <button type="button" aria-label="Phóng to" onClick={() => zoomBy(cyRef.current, 1.25)}>
            <span className="material-symbols-outlined" aria-hidden="true">add</span>
          </button>
          <button type="button" aria-label="Thu nhỏ" onClick={() => zoomBy(cyRef.current, 0.8)}>
            <span className="material-symbols-outlined" aria-hidden="true">remove</span>
          </button>
        </div>
      </section>
    </div>
  );
}
