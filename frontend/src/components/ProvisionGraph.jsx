import { useEffect, useId, useMemo, useRef, useState } from "react";
import { formatDate } from "../lib/presentation";
import { fetchProvisionGraph } from "../api";
import { docLabel, relationStyle } from "../lib/legalGraph";

/**
 * Layered view of the cited provisions: one plane per hierarchy level (Văn bản … Điểm),
 * each document a column, drawn in SVG with a small hand-rolled 3D projection so it can rotate.
 */

const LEVELS = ["Văn bản", "Phần", "Chương", "Mục", "Tiểu mục", "Điều", "Khoản", "Điểm"];
const DOC_COLORS = ["#2563eb", "#d97706", "#0d9488", "#7c3aed", "#db2777", "#475569"];
const STRUCT = "#52708a";
const EXPIRED = "#dc2626";
const PARTIAL = "#b8872b";
const HIER = "#94a3b8";
const REF = "#7c3aed";
const REF_LABELS = { dan_chieu: "Dẫn chiếu", sua_doi: "Sửa đổi", bai_bo: "Bãi bỏ" };
const DEFAULT_VIEW = { yaw: -12, pitch: 24, zoom: 1 };
const W = 1000;
const SLOT = 135;
const GAP = 90;
const DEPTH = 100;
const FOCAL = 4000;

const statusColor = (status) =>
  ["Hết hiệu lực toàn bộ", "Không còn phù hợp"].includes(status)
    ? EXPIRED
    : ["Hết hiệu lực một phần", "Ngưng hiệu lực một phần"].includes(status)
      ? PARTIAL
      : STRUCT;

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

function projector({ yaw, pitch, zoom }, fit = { scale: 1, dx: 0, dy: 0, h: 0 }) {
  const [cy, sy] = [Math.cos((yaw * Math.PI) / 180), Math.sin((yaw * Math.PI) / 180)];
  const [cp, sp] = [Math.cos((pitch * Math.PI) / 180), Math.sin((pitch * Math.PI) / 180)];
  return (x, y, z) => {
    const x1 = x * cy - z * sy;
    const z1 = x * sy + z * cy;
    const y2 = y * cp - z1 * sp;
    const z2 = y * sp + z1 * cp;
    const s = (fit.scale * zoom * FOCAL) / (FOCAL + z2);
    return { x: W / 2 + fit.dx + x1 * s, y: fit.h / 2 + fit.dy + y2 * s, depth: z2 };
  };
}

const levelY = (level) => (level - 3.5) * GAP;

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
  const drag = useRef(null);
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
      setView((v) => ({ ...v, zoom: Math.min(3, Math.max(0.4, v.zoom * (e.deltaY < 0 ? 1.1 : 0.9))) }));
    };
    svg.addEventListener("wheel", onWheel, { passive: false });
    return () => svg.removeEventListener("wheel", onWheel);
  }, [data]);

  const docColor = useMemo(
    () => new Map((data?.documents || []).map((d, i) => [d.id, DOC_COLORS[i % DOC_COLORS.length]])),
    [data],
  );

  const graph = useMemo(() => {
    if (!data) return null;
    const docs = data.documents.filter((d) => docFilter === "all" || d.id === docFilter);
    const docIds = new Set(docs.map((d) => d.id));
    const nodes = data.nodes.filter((n) => docIds.has(`doc:${n.document_id}`));
    const { x, half } = layout(docs, nodes);
    // Fit the default view into the canvas once per layout so rotating does not rescale it.
    const probe = projector(DEFAULT_VIEW);
    const corners = [0, 7].flatMap((l) =>
      [-half, half].flatMap((px) => [-DEPTH, DEPTH].map((pz) => probe(px, levelY(l), pz))),
    );
    const [minX, maxX] = [Math.min(...corners.map((c) => c.x)), Math.max(...corners.map((c) => c.x))];
    const [minY, maxY] = [Math.min(...corners.map((c) => c.y)), Math.max(...corners.map((c) => c.y))];
    // Width decides the scale; the canvas height follows the content (70 above for relation arcs).
    const scale = Math.min((W - 150) / (maxX - minX), 1.15);
    const h = (maxY - minY) * scale + 95;
    const fit = { scale, h, dx: 55 - ((minX + maxX) / 2 - W / 2) * scale, dy: 70 - h / 2 - minY * scale };
    const items = [
      ...docs.map((d) => ({ ...d, level: 0, isDoc: true })),
      ...nodes,
    ].map((n) => ({ ...n, x: x.get(n.id) ?? 0 }));
    const ids = new Set(items.map((n) => n.id));
    const edges = data.edges.filter((e) => ids.has(e.source) && ids.has(e.target));
    return { docs, items, edges, half, fit };
  }, [data, docFilter]);

  if (error) return <p className="ui-text text-ink-faint italic mt-3">Không tải được đồ thị: {error}</p>;
  if (!data) return <p className="ui-text text-ink-faint mt-3">Đang tải đồ thị điều khoản…</p>;
  if (!data.nodes.length && data.documents.length < 2) return null;

  const project = projector(view, graph.fit);
  const zoom = view.zoom * Math.min(1.2, Math.max(0.9, graph.fit.scale));
  const docEdgeOf = (doc) => data.edges.find((e) => e.kind === "document" && (e.source === doc.id || e.target === doc.id));
  const boxes = new Map(
    graph.items.map((n) => {
      const p = project(n.x, levelY(n.level), 0);
      const sub = n.isDoc
        ? n.cited
          ? "Văn bản được trích dẫn"
          : (() => {
              const e = docEdgeOf(n);
              return e ? relationStyle(e.relation_type, e.source === n.id).label : "";
            })()
        : "";
      const label = n.isDoc ? docLabel(n) : n.title;
      const chars = Math.max(label.length * (n.isDoc ? 7.4 : 6.6), sub.length * 5.6);
      const hw = ((chars + 18) / 2) * zoom;
      const hh = (n.isDoc ? 19 : 11) * zoom;
      const fill = n.isDoc ? docColor.get(n.id) : statusColor(n.legal_status);
      return [n.id, { ...p, hw, hh, node: n, label, sub, fill }];
    }),
  );

  const arrowColors = [...new Set([HIER, REF, ...graph.edges.map((e) => relationStyle(e.relation_type, true).color)])];
  const marker = (color) => (show.arrows ? `url(#${uid}-a${arrowColors.indexOf(color)})` : undefined);

  const planes = LEVELS.map((name, level) => {
    const y = levelY(level);
    const pts = [
      [-graph.half, -DEPTH],
      [graph.half, -DEPTH],
      [graph.half, DEPTH],
      [-graph.half, DEPTH],
    ].map(([px, pz]) => project(px, y, pz));
    // Label level with the nodes (z = 0), not at the plane's front corner.
    return { name, pts, left: project(-graph.half, y, 0) };
  });

  const pairCount = new Map();
  const edgeEls = graph.edges.flatMap((e, i) => {
    const s = boxes.get(e.source);
    const t = boxes.get(e.target);
    if (e.kind === "reference") {
      if (!show.refs) return [];
      const [a, b] = [clip(t, s), clip(s, t)];
      return [
        <line key={i} x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke={REF} strokeWidth={1.6} strokeDasharray="5 4" markerEnd={marker(REF)}>
          <title>{`${REF_LABELS[e.relation_type] || e.relation_type}: ${s.label} → ${t.label}`}</title>
        </line>,
      ];
    }
    if (!show.docs) return [];
    const pair = [e.source, e.target].sort().join("|");
    const k = pairCount.get(pair) || 0;
    pairCount.set(pair, k + 1);
    const c = { x: (s.x + t.x) / 2, y: Math.min(s.y, t.y) - (45 + 28 * k) * zoom };
    const [a, b] = [clip(c, s), clip(c, t)];
    const { color, label } = relationStyle(e.relation_type, true);
    // Label near the acting document: curves into one target would stack their labels at the middle.
    const at = (t, k) => (1 - t) ** 2 * a[k] + 2 * t * (1 - t) * c[k] + t ** 2 * b[k];
    const mid = { x: at(0.3, "x"), y: at(0.3, "y") };
    return [
      <g key={i}>
        <path d={`M${a.x},${a.y} Q${c.x},${c.y} ${b.x},${b.y}`} fill="none" stroke={color} strokeWidth={2} markerEnd={marker(color)} />
        <text x={mid.x} y={mid.y - 4} textAnchor="middle" fontSize={Math.max(10.5, 11 * zoom)} fontWeight="600" fill={color} stroke="#fff" strokeWidth={3} paintOrder="stroke">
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
          return <line key={n.id} x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke={HIER} strokeWidth={1.3} markerEnd={marker(HIER)} />;
        })
    : [];

  const onPointerDown = (e) => {
    drag.current = { x: e.clientX, y: e.clientY, moved: false };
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
    drag.current = { ...d, x: e.clientX, y: e.clientY };
    setView((v) => ({ ...v, yaw: v.yaw + dx * 0.4, pitch: Math.min(80, Math.max(0, v.pitch + dy * 0.3)) }));
  };
  const onPointerUp = () => {
    setTimeout(() => (drag.current = null), 0);
  };
  const pick = (id) => {
    if (!drag.current?.moved) setSelected((cur) => (cur === id ? null : id));
  };

  const sel = selected && boxes.get(selected)?.node;
  const selDoc = sel && data.documents.find((d) => d.id === (sel.isDoc ? sel.id : `doc:${sel.document_id}`));

  return (
    <div className="mt-3 rounded-md border border-rule bg-paper overflow-hidden">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 px-3 py-2 border-b border-rule text-[0.8125rem] text-ink-muted">
        <label className="flex items-center gap-2">
          Văn bản
          <select
            className="rounded border border-rule bg-paper-raised px-2 py-1 text-ink"
            value={docFilter}
            onChange={(e) => setDocFilter(e.target.value)}
          >
            <option value="all">Tất cả</option>
            {data.documents.map((d) => (
              <option key={d.id} value={d.id}>
                {docLabel(d)}
              </option>
            ))}
          </select>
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
          Góc nhìn mặc định
        </button>
      </div>

      <svg
        ref={svgRef}
        viewBox={`0 0 ${W} ${graph.fit.h}`}
        className="w-full h-auto block select-none touch-none cursor-grab active:cursor-grabbing"
        role="img"
        aria-label="Đồ thị vị trí điều khoản được trích dẫn theo tầng văn bản"
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
      >
        <defs>
          {arrowColors.map((color, i) => (
            <marker key={color} id={`${uid}-a${i}`} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
              <path d="M0,0 L10,5 L0,10 z" fill={color} />
            </marker>
          ))}
        </defs>
        {planes.map(({ name, pts, left }) => (
          <g key={name}>
            <polygon points={pts.map((p) => `${p.x},${p.y}`).join(" ")} fill="#94a3b81a" stroke="#cbd5e1" strokeWidth={1} />
            <text x={left.x - 10} y={left.y + 4} textAnchor="end" fontSize={12} fill="#6B7489">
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
                className="cursor-pointer focus:outline-none"
                onClick={() => pick(n.id)}
                onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && setSelected(n.id)}
              >
                <rect
                  x={b.x - b.hw}
                  y={b.y - b.hh}
                  width={b.hw * 2}
                  height={b.hh * 2}
                  rx={4 * zoom}
                  fill={b.fill}
                  stroke={active ? "#161B26" : n.cited ? "#161B26" : "#ffffff"}
                  strokeWidth={active ? 3 : n.cited ? 2.5 : 1}
                />
                <text
                  x={b.x}
                  y={b.sub ? b.y - 2 * zoom : b.y + 4 * zoom}
                  textAnchor="middle"
                  fontSize={(n.isDoc ? 12.5 : 11) * zoom}
                  fontWeight="700"
                  fill="#fff"
                >
                  {b.label}
                </text>
                {b.sub && (
                  <text x={b.x} y={b.y + 11 * zoom} textAnchor="middle" fontSize={9 * zoom} fill="#ffffffd9">
                    {b.sub}
                  </text>
                )}
              </g>
            );
          })}
      </svg>

      <p className="px-3 pb-1 text-[0.75rem] text-ink-faint">Kéo chuột để xoay · Cuộn để thu phóng · Chọn node để xem thuộc tính</p>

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

      <ul className="flex flex-wrap gap-x-4 gap-y-1 px-3 py-2 border-t border-rule text-[0.75rem] text-ink-muted">
        {data.documents.map((d) => (
          <li key={d.id} className="flex items-center gap-1.5">
            <i className="inline-block w-2.5 h-2.5 rounded-full" style={{ background: docColor.get(d.id) }} />
            {docLabel(d)}
          </li>
        ))}
        {[
          [STRUCT, "Node cấu trúc"],
          [EXPIRED, "Hết hiệu lực"],
          [PARTIAL, "Hết hiệu lực một phần"],
        ].map(([color, label]) => (
          <li key={label} className="flex items-center gap-1.5">
            <i className="inline-block w-2.5 h-2.5 rounded-full" style={{ background: color }} />
            {label}
          </li>
        ))}
        <li className="flex items-center gap-1.5">
          <i className="inline-block w-3 h-2.5 rounded-sm border-2 border-ink" />
          Đang được trích dẫn
        </li>
        <li className="flex items-center gap-1.5">
          <i className="inline-block w-4 border-t-2 border-dashed" style={{ borderColor: REF }} />
          Tham chiếu điều khoản
        </li>
      </ul>
    </div>
  );
}
