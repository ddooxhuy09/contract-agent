import SelectField from "./SelectField";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { formatDate } from "../lib/presentation";
import { fetchProvisionGraph } from "../api";
import { docLabel, relationStyle, statusColor, STATUS_LEGEND, provisionFocus, zoomProvisionAt, provisionCardSize } from "../lib/legalGraph";

/**
 * Layered view of the cited provisions: one plane per hierarchy level (Văn bản … Điểm),
 * each document a column, drawn in SVG with a small hand-rolled 3D projection so it can rotate.
 */

const LEVELS = ["Văn bản", "Phần", "Chương", "Mục", "Tiểu mục", "Điều", "Khoản", "Điểm"];
const HIER = "#94a3b8";
const REF = "#7c3aed";
const REF_LABELS = { dan_chieu: "Dẫn chiếu", sua_doi: "Sửa đổi", bai_bo: "Bãi bỏ" };
const DEFAULT_VIEW = { yaw: 0, pitch: 0, zoom: 1, panX: 0, panY: 0 };
const W = 1000;
const SLOT = 190;
const GAP = 90;
const DEPTH = 100;
const FOCAL = 4000;

/** Tidy tree per document: leaves take consecutive slots, a parent sits over its children. */
function layout(docs, nodes) {
  const children = new Map();
  for (const n of nodes) children.set(n.parent, [...(children.get(n.parent) || []), n]);
  for (const list of children.values()) list.sort((a, b) => a.id.localeCompare(b.id, undefined, { numeric: true }));
  const slot = new Map();
  let next = 0;
  const place = (id) => {
    const kids = children.get(id) || [];
    if (!kids.length) slot.set(id, next++);
    else {
      const xs = kids.map((k) => place(k.id));
      slot.set(id, (xs[0] + xs.at(-1)) / 2);
    }
    return slot.get(id);
  };
  docs.forEach((d, i) => {
    if (i) next += 0.5;
    place(d.id);
  });
  const mid = (next - 1) / 2;
  const x = new Map([...slot].map(([id, s]) => [id, (s - mid) * SLOT]));
  return { x, half: (Math.max(next, 1) * SLOT) / 2 + SLOT * 0.4 };
}

function projector({ yaw, pitch }, fit = { scale: 1, dx: 0, dy: 0, h: 0 }) {
  const [cy, sy] = [Math.cos((yaw * Math.PI) / 180), Math.sin((yaw * Math.PI) / 180)];
  const [cp, sp] = [Math.cos((pitch * Math.PI) / 180), Math.sin((pitch * Math.PI) / 180)];
  return (x, y, z) => {
    const x1 = x * cy - z * sy;
    const z1 = x * sy + z * cy;
    const y2 = y * cp - z1 * sp;
    const z2 = y * sp + z1 * cp;
    const s = (fit.scale * FOCAL) / (FOCAL + z2);
    return { x: W / 2 + fit.dx + x1 * s, y: fit.h / 2 + fit.dy + y2 * s, depth: z2 };
  };
}

/** Where the segment from ``p`` to the centre of box ``b`` crosses the box edge. */
function clip(p, b) {
  const dx = p.x - b.x;
  const dy = p.y - b.y;
  if (!dx && !dy) return b;
  const t = Math.min(dx ? b.hw / Math.abs(dx) : Infinity, dy ? b.hh / Math.abs(dy) : Infinity);
  return t >= 1 ? b : { x: b.x + dx * t, y: b.y + dy * t };
}

export default function ProvisionGraph({ paths }) {
  const uid = useId().replace(/:/g, "");
  const svgRef = useRef(null);
  const dialogRef = useRef(null);
  const expandButtonRef = useRef(null);
  const drag = useRef(null);
  const [expanded, setExpanded] = useState(false);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [view, setView] = useState(DEFAULT_VIEW);
  const [docFilter, setDocFilter] = useState("all");
  const [show, setShow] = useState({ hier: true, docs: true, refs: true, arrows: true });
  const [selected, setSelected] = useState(null);
  const key = paths.join("|");

  useEffect(() => {
    const task = new AbortController();
    fetchProvisionGraph(key.split("|"), { signal: task.signal })
      .then((d) => !task.signal.aborted && setData(d))
      .catch((e) => !task.signal.aborted && setError(e.message || "Không tải được đồ thị."));
    return () => task.abort();
  }, [key]);

  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return undefined;
    const onWheel = (e) => {
      e.preventDefault();
      const matrix = svg.getScreenCTM();
      if (!matrix) return;
      const point = svg.createSVGPoint();
      point.x = e.clientX;
      point.y = e.clientY;
      const anchor = point.matrixTransform(matrix.inverse());
      setView((v) => zoomProvisionAt(v, anchor, e.deltaY < 0 ? 1.1 : 1 / 1.1));
    };
    svg.addEventListener("wheel", onWheel, { passive: false });
    return () => svg.removeEventListener("wheel", onWheel);
  }, [data, expanded]);

  useEffect(() => {
    if (!expanded) return;
    const dialog = dialogRef.current;
    const previousOverflow = document.body.style.overflow;
    dialog.showModal();
    document.body.style.overflow = "hidden";
    return () => {
      dialog.close();
      document.body.style.overflow = previousOverflow;
    };
  }, [expanded]);

  const graph = useMemo(() => {
    if (!data) return null;
    const docs = data.documents.filter((d) => docFilter === "all" || d.id === docFilter);
    const docIds = new Set(docs.map((d) => d.id));
    const nodes = data.nodes.filter((n) => docIds.has(`doc:${n.document_id}`));
    const { x, half } = layout(docs, nodes);
    const levels = [...new Set([0, ...nodes.map((n) => n.level)])].sort((a, b) => a - b);
    const y = new Map(levels.map((level, i) => [level, (i - (levels.length - 1) / 2) * GAP]));
    // Fit the default view into the canvas once per layout so rotating does not rescale it.
    const probe = projector(DEFAULT_VIEW);
    const corners = [levels[0], levels.at(-1)].flatMap((l) =>
      [-half, half].flatMap((px) => [-DEPTH, DEPTH].map((pz) => probe(px, y.get(l), pz))),
    );
    const [minX, maxX] = [Math.min(...corners.map((c) => c.x)), Math.max(...corners.map((c) => c.x))];
    const [minY, maxY] = [Math.min(...corners.map((c) => c.y)), Math.max(...corners.map((c) => c.y))];
    // Width decides the scale; the canvas height follows the content (70 above for relation arcs).
    const scale = Math.min((W - 150) / (maxX - minX), 1.15);
    const arcSpace = 100 + data.edges.filter((e) => e.kind === "document").length * 18;
    const h = (maxY - minY) * scale + arcSpace + 35;
    const fit = { scale, h, dx: 55 - ((minX + maxX) / 2 - W / 2) * scale, dy: arcSpace - h / 2 - minY * scale };
    const items = [
      ...docs.map((d) => ({ ...d, level: 0, isDoc: true })),
      ...nodes,
    ].map((n) => ({ ...n, x: x.get(n.id) ?? 0 }));
    const ids = new Set(items.map((n) => n.id));
    const edges = data.edges.filter((e) => ids.has(e.source) && ids.has(e.target));
    return { docs, items, edges, half, fit, y };
  }, [data, docFilter]);

  if (error) return <p className="ui-text text-ink-faint italic mt-3">Không tải được đồ thị: {error}</p>;
  if (!data) return <p className="ui-text text-ink-faint mt-3">Đang tải đồ thị điều khoản…</p>;
  if (!data.nodes.length && data.documents.length < 2) return null;

  const project = projector(view, graph.fit);
  const zoom = graph.fit.scale;
  const boxes = new Map(
    graph.items.map((n) => {
      const p = project(n.x, graph.y.get(n.level), 0);
      const sub = "";
      const label = n.isDoc ? docLabel(n) : n.title;
      const status = n.legal_status || "Chưa xác định hiệu lực";
      const { width, height } = provisionCardSize(label, status, n.isDoc);
      const hw = width * zoom / 2;
      const hh = height * zoom / 2;
      const fill = statusColor(n);
      return [n.id, { ...p, hw, hh, node: n, label, sub, fill, status }];
    }),
  );

  const arrowColors = [...new Set([HIER, REF, ...graph.edges.map((e) => relationStyle(e.relation_type, true).color)])];
  const marker = (color) => (show.arrows ? `url(#${uid}-a${arrowColors.indexOf(color)})` : undefined);

  const planes = LEVELS.flatMap((name, level) => {
    if (!graph.items.some((n) => n.level === level)) return [];
    const y = graph.y.get(level);
    const pts = [
      [-graph.half, -DEPTH],
      [graph.half, -DEPTH],
      [graph.half, DEPTH],
      [-graph.half, DEPTH],
    ].map(([px, pz]) => project(px, y, pz));
    // Label level with the nodes (z = 0), not at the plane's front corner.
    return [{ name, pts, left: project(-graph.half, y, 0) }];
  });

  const visibleEdges = graph.edges.filter((e) => e.kind === "reference" ? show.refs : show.docs);
  const focused = provisionFocus(selected, graph.items, visibleEdges, show.hier);
  const edgeActive = (e) => !selected || e.source === selected || e.target === selected;
  const relationText = (e) => e.kind === "reference" ? REF_LABELS[e.relation_type] || e.relation_type : relationStyle(e.relation_type, true).label;
  const pairCount = new Map();
  const edgeEls = graph.edges.flatMap((e, i) => {
    const s = boxes.get(e.source);
    const t = boxes.get(e.target);
    if (e.kind === "reference") {
      if (!show.refs) return [];
      const [a, b] = [clip(t, s), clip(s, t)];
      return [
        <line key={i} x1={a.x} y1={a.y} x2={b.x} y2={b.y} opacity={edgeActive(e) ? 1 : 0.12} stroke={REF} strokeWidth={(selected && edgeActive(e) ? 2 : 1.25) / view.zoom} strokeDasharray={`${5 / view.zoom} ${4 / view.zoom}`} markerEnd={marker(REF)}>
          <title>{`${REF_LABELS[e.relation_type] || e.relation_type}: ${s.label} → ${t.label}`}</title>
        </line>,
      ];
    }
    if (!show.docs) return [];
    const pair = [e.source, e.target].sort().join("|");
    const k = pairCount.get(pair) || 0;
    pairCount.set(pair, k + 1);
    const c = { x: (s.x + t.x) / 2, y: Math.min(s.y, t.y) - (65 + 24 * i + 20 * k) * zoom };
    const [a, b] = [clip(c, s), clip(c, t)];
    const { color, label } = relationStyle(e.relation_type, true);
    // Label near the acting document: curves into one target would stack their labels at the middle.
    const at = (t, k) => (1 - t) ** 2 * a[k] + 2 * t * (1 - t) * c[k] + t ** 2 * b[k];
    const mid = { x: at(0.22, "x"), y: at(0.22, "y") };
    return [
      <g key={i} opacity={edgeActive(e) ? 1 : 0.12}>
        <title>{`${s.label} → ${label} → ${t.label}`}</title>
        <path d={`M${a.x},${a.y} Q${c.x},${c.y} ${b.x},${b.y}`} fill="none" stroke={color} strokeWidth={(selected && edgeActive(e) ? 2 : 1.3) / view.zoom} markerEnd={marker(color)} />
        <text x={mid.x} y={mid.y - 7 * zoom} textAnchor="middle" fontSize={11 * zoom} fontWeight="500" fill={color} stroke="#fff" strokeWidth={3 * zoom} paintOrder="stroke">
          {label}
        </text>
      </g>,
    ];
  });

  const hierEls = show.hier
    ? graph.items
        .filter((n) => !n.isDoc && boxes.has(n.parent))
        .map((n) => {
          const [c, p] = [boxes.get(n.id), boxes.get(n.parent)];
          const [a, b] = [clip(p, c), clip(c, p)];
          return <line key={n.id} x1={a.x} y1={a.y} x2={b.x} y2={b.y} opacity={!selected || (focused.has(n.id) && focused.has(n.parent)) ? 1 : 0.12} stroke={HIER} strokeWidth={(selected && focused.has(n.id) && focused.has(n.parent) ? 1.6 : 1) / view.zoom} markerEnd={marker(HIER)} />;
        })
    : [];

  const onPointerDown = (e) => {
    drag.current = { x: e.clientX, y: e.clientY, moved: false, rotate: e.shiftKey };
  };
  const onPointerMove = (e) => {
    const d = drag.current;
    if (!d) return;
    const [dx, dy] = [e.clientX - d.x, e.clientY - d.y];
    // Capture only once it is a drag: capturing on pointerdown would steal the click from the node.
    if (!d.moved && Math.abs(dx) + Math.abs(dy) > 3) {
      d.moved = true;
      e.currentTarget.setPointerCapture(e.pointerId);
    }
    if (!d.moved) return;
    drag.current = { ...d, x: e.clientX, y: e.clientY };
    const matrix = e.currentTarget.getScreenCTM();
    if (!matrix) return;
    const inverse = matrix.inverse();
    setView((v) => d.rotate
      ? { ...v, yaw: v.yaw + dx * 0.4, pitch: Math.min(80, Math.max(0, v.pitch + dy * 0.3)) }
      : { ...v, panX: v.panX + inverse.a * dx + inverse.c * dy, panY: v.panY + inverse.b * dx + inverse.d * dy });
  };
  const onPointerUp = () => {
    setTimeout(() => (drag.current = null), 0);
  };
  const pick = (id) => {
    if (!drag.current?.moved) {
      setSelected((cur) => (cur === id ? null : id));
      setExpanded(true);
    }
  };
  const closeExpanded = () => {
    setExpanded(false);
    requestAnimationFrame(() => expandButtonRef.current?.focus());
  };

  const sel = selected && boxes.get(selected)?.node;
  const selDoc = sel && data.documents.find((d) => d.id === (sel.isDoc ? sel.id : `doc:${sel.document_id}`));

  const content = (
    <div className="mt-3 rounded-md border border-rule bg-paper overflow-hidden">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 px-3 py-2 border-b border-rule text-[0.8125rem] text-ink-muted">
        <label className="flex items-center gap-2">
          Văn bản
          <SelectField aria-label="Văn bản"
            className="w-56"
            value={docFilter}
            onChange={(e) => { setDocFilter(e.target.value); setSelected(null); setView(DEFAULT_VIEW); }}
          >
            <option value="all">Tất cả</option>
            {data.documents.map((d) => (
              <option key={d.id} value={d.id}>
                {docLabel(d)}
              </option>
            ))}
          </SelectField>
        </label>
        {[
          ["hier", "Thuộc (cấp trên)"],
          ["docs", "Quan hệ văn bản"],
          ["refs", "Tham chiếu điều khoản"],
          ["arrows", "Hướng cạnh"],
        ].map(([k, label]) => (
          <label key={k} className="flex items-center gap-1.5">
            <input type="checkbox" checked={show[k]} onChange={(e) => setShow((s) => ({ ...s, [k]: e.target.checked }))} />
            {label}
          </label>
        ))}
        <button
          type="button"
          className="rounded border border-rule bg-paper-raised px-2.5 py-1 text-ink hover:bg-quiet-soft/40"
          onClick={() => setView(DEFAULT_VIEW)}
        >
          Đặt lại góc nhìn
        </button>
        {selected && <button type="button" className="underline" onClick={() => setSelected(null)}><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Bỏ chọn">deselect</span><span className="sr-only">Bỏ chọn</span></button>}
        {!expanded && <button ref={expandButtonRef} type="button" aria-haspopup="dialog" onClick={() => setExpanded(true)} className="ml-auto inline-flex min-h-11 items-center gap-1.5 rounded border border-rule px-3 text-ink hover:bg-quiet-soft/40">
          <span className="material-symbols-outlined button-icon" aria-hidden="true">open_in_full</span>
          Phóng to
        </button>}
      </div>

      <svg
        ref={svgRef}
        viewBox={`0 0 ${W} ${graph.fit.h}`}
        className={`w-full block select-none touch-none ${expanded ? "h-[60dvh] min-h-80 cursor-grab active:cursor-grabbing" : "h-auto cursor-zoom-in"}`}
        role="group"
        aria-label="Đồ thị vị trí điều khoản được trích dẫn theo tầng văn bản"
        onClick={(e) => {
          if (drag.current?.moved) return;
          if (e.target === e.currentTarget) setSelected(null);
          setExpanded(true);
        }}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
      >
        <defs>
          {arrowColors.map((color, i) => (
            <marker key={color} id={`${uid}-a${i}`} viewBox="0 0 10 10" refX="9" refY="5" markerUnits="userSpaceOnUse" markerWidth={6 / view.zoom} markerHeight={6 / view.zoom} orient="auto-start-reverse">
              <path d="M0,0 L10,5 L0,10 z" fill={color} />
            </marker>
          ))}
        </defs>
        <g transform={`translate(${view.panX} ${view.panY}) scale(${view.zoom})`}>
        {planes.map(({ name, pts, left }) => (
          <g key={name}>
            <line x1={pts[0].x} y1={left.y} x2={pts[1].x} y2={left.y} stroke="#e2e8f0" strokeWidth={0.6 / view.zoom} />
            <text x={left.x - 14 * zoom} y={left.y} dominantBaseline="middle" textAnchor="end" fontSize={13 * zoom} fontWeight="500" fill="#6B7489">
              {name}
            </text>
          </g>
        ))}
        {hierEls}
        {edgeEls}
        {[...boxes.values()]
          .sort((a, b) => b.depth - a.depth)
          .map((b) => {
            const n = b.node;
            const active = selected === n.id;
            return (
              <g
                key={n.id}
                role="button"
                tabIndex={0}
                aria-label={`${b.label}${b.sub ? ` — ${b.sub}` : ""}`}
                className="cursor-pointer focus:outline-none focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-blue-600"
                opacity={!selected || focused.has(n.id) ? 1 : 0.2}
                aria-pressed={active}
                onClick={() => pick(n.id)}
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(n.id); } if (e.key === "Escape") setSelected(null); }}
              >
                <title>{`${b.label} — ${b.status}${n.cited ? " — Nguồn đang được trích dẫn" : ""}`}</title>
                <rect
                  x={b.x - b.hw}
                  y={b.y - b.hh}
                  width={b.hw * 2}
                  height={b.hh * 2}
                  rx={7 * zoom}
                  fill="#ffffff"
                  stroke={active ? "#2563eb" : n.cited ? "#475569" : "#cbd5e1"}
                  strokeWidth={(active ? 2 : 1) / view.zoom}
                  strokeDasharray={!active && n.cited ? `${4 / view.zoom} ${3 / view.zoom}` : undefined}
                />
                <text x={b.x} y={b.y - 5 * zoom} textAnchor="middle"
                  fontSize={(n.isDoc ? 13 : 12.5) * zoom} fontWeight="600" fill="#1e293b">
                  {b.label}
                </text>
                <circle cx={b.x - b.hw + 15 * zoom} cy={b.y + 12 * zoom} r={3 * zoom} fill={b.fill} />
                <text x={b.x - b.hw + 23 * zoom} y={b.y + 15 * zoom}
                  fontSize={9 * zoom} fill="#475569">{b.status}</text>
              </g>
            );
          })}
        </g>
      </svg>

      <p className="px-3 pb-1 text-[0.75rem] text-ink-faint">{!expanded && "Bấm vào đồ thị để mở khung lớn · "}Cuộn tại vị trí cần xem để phóng to · Kéo để di chuyển · Bấm một ô để làm nổi bật các đường liên quan</p>

      {sel && (
        <div className="mx-3 mb-2 rounded-md border border-rule bg-paper-raised p-2.5 text-[0.8125rem] text-ink">
          <p className="font-semibold">
            {sel.isDoc ? docLabel(sel) : sel.title}
            {sel.cited && <span className="ml-2 text-[0.75rem] font-medium text-stamp">Đang được trích dẫn</span>}
          </p>
          <p className="text-ink-muted mt-0.5">
            {[
              `Cấp: ${LEVELS[sel.level]}`,
              selDoc && `Văn bản: ${selDoc.title}`,
              `Hiệu lực: ${sel.legal_status || "Chưa xác định"}`,
              sel.effective_date && `Từ ${formatDate(sel.effective_date)}`,
              sel.expiry_date && `đến ${formatDate(sel.expiry_date)}`,
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
          <ul className="mt-2 space-y-1" aria-label="Quan hệ của nút được chọn">
            {visibleEdges.filter((e) => e.source === selected || e.target === selected).map((e, i) => (
              <li key={i}>{boxes.get(e.source).label} → <strong>{relationText(e)}</strong> → {boxes.get(e.target).label}</li>
            ))}
          </ul>
          <div className="flex flex-wrap gap-3 mt-1">
            {selDoc?.source_url && (
              <a href={selDoc.source_url} target="_blank" rel="noreferrer" className="font-medium text-quiet hover:text-ink">
                Mở trên vbpl.vn
              </a>
            )}
            {selDoc?.document_number && (
              <a
                href={`/legal-graph?q=${encodeURIComponent(selDoc.document_number)}`}
                target="_blank"
                rel="noreferrer"
                className="font-medium text-quiet hover:text-ink"
              >
                Xem quan hệ của văn bản
              </a>
            )}
          </div>
        </div>
      )}

      <div className="border-t border-rule bg-white p-4 text-[0.8125rem] text-ink-muted">
        <div className="grid gap-5 md:grid-cols-2">
          <section aria-label="Chú thích hiệu lực">
            <h4 className="font-semibold text-ink mb-2">Trạng thái của văn bản / điều khoản</h4>
            <ul className="grid gap-2 sm:grid-cols-2">
              {STATUS_LEGEND.map(([color, label]) => (
                <li key={label} className="flex items-center gap-2">
                  <i className="inline-block w-2.5 h-2.5 rounded-full shrink-0" style={{ background: color }} />
                  {label === "Hết/ngưng một phần" ? "Hết hoặc ngưng hiệu lực một phần" : label}
                </li>
              ))}
            </ul>
            <div className="flex flex-wrap gap-3 mt-3 text-[0.75rem]">
              <span className="rounded border border-dashed border-slate-600 px-2 py-1">Nguồn đang được trích dẫn</span>
              <span className="rounded border-2 border-blue-600 px-2 py-1">Ô bạn đang chọn</span>
            </div>
          </section>
          <section aria-label="Chú thích đường nối">
            <h4 className="font-semibold text-ink mb-2">Đường nối nói gì?</h4>
            <ul className="space-y-2">
              {[...new Map(visibleEdges.map((e) => [e.kind + e.relation_type, e])).values()].map((e) => (
                <li key={e.kind + e.relation_type} className="flex items-center gap-2">
                  <svg width="48" height="14" viewBox="0 0 48 14" className="shrink-0" aria-hidden="true">
                    <path d="M1 7 H41" fill="none" stroke={e.kind === "reference" ? REF : relationStyle(e.relation_type, true).color} strokeWidth="1.5" strokeDasharray={e.kind === "reference" ? "5 3" : undefined} />
                    <path d="M40 3 L46 7 L40 11" fill="none" stroke={e.kind === "reference" ? REF : relationStyle(e.relation_type, true).color} strokeWidth="1.5" />
                  </svg>
                  <span>{relationText(e)}{e.kind === "reference" ? " (giữa các điều khoản)" : " (giữa các văn bản)"}</span>
                </li>
              ))}
              {show.hier && <li className="flex items-center gap-2">
                <svg width="48" height="14" viewBox="0 0 48 14" className="shrink-0" aria-hidden="true"><path d="M1 7 H41 M40 3 L46 7 L40 11" fill="none" stroke={HIER} strokeWidth="1.5" /></svg>
                <span>Thuộc cấp trên — ví dụ: Khoản 1 → Điều 62</span>
              </li>}
            </ul>
            <p className="mt-3 text-[0.75rem]">Đọc theo mũi tên: A → B nghĩa là A sửa đổi, bổ sung hoặc dẫn chiếu đến B, theo nhãn trên đường.</p>
          </section>
        </div>
        <p className="mt-4 pt-3 border-t border-rule text-[0.75rem]">Hiệu lực lấy từ dữ liệu trong kho. “Sửa đổi / bổ sung” là quan hệ giữa văn bản, không tự xác định hiệu lực của từng điều khoản. Giữ Shift và kéo nếu muốn xoay sơ đồ.</p>
      </div>
    </div>
  );

  return expanded ? (
    <dialog ref={dialogRef} aria-labelledby={`${uid}-expanded-title`} onCancel={(event) => { event.preventDefault(); closeExpanded(); }} className="m-auto h-[calc(100dvh_-_2rem)] max-h-none w-[calc(100%_-_2rem)] max-w-none rounded-xl border border-rule bg-paper-raised p-3 text-ink shadow-soft backdrop:bg-ink/40 sm:p-5">
      <div className="flex h-full min-h-0 flex-col">
        <header className="flex shrink-0 items-center justify-between gap-3">
          <h2 id={`${uid}-expanded-title`} className="text-base font-semibold">Quan hệ giữa các căn cứ pháp luật</h2>
          <button type="button" autoFocus aria-label="Đóng đồ thị phóng to" onClick={closeExpanded} className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg hover:bg-quiet-soft/40">
            <span className="material-symbols-outlined" aria-hidden="true">close</span>
          </button>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto">{content}</div>
      </div>
    </dialog>
  ) : content;
}
