import { useCallback, useEffect, useRef, useState } from "react";
import { searchLegalGraph } from "../api";
import { STATUS_LEGEND, docLabel, statusColor } from "../lib/legalGraph";
import LegalFocus from "./LegalFocus";
import LegalOverview from "./LegalOverview";
import "./LegalGraph.css";

// Documents a contract reviewer reaches for most often.
const QUICK_PICKS = [
  ["Bộ luật Lao động", "45/2019/QH14"],
  ["Bộ luật Dân sự", "91/2015/QH13"],
  ["NĐ 145/2020 về lao động", "145/2020/NĐ-CP"],
  ["Luật BHXH 2024", "41/2024/QH15"],
];

export default function LegalGraph({ mainClassName, initialQuery }) {
  const searchTask = useRef(null);
  // Documents opened so far; the last one is on screen, an empty list shows the overview.
  const [trail, setTrail] = useState([]);
  const [overviewSeen, setOverviewSeen] = useState(!initialQuery);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState(null);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState("");
  const current = trail.at(-1);

  const open = useCallback((doc) => {
    setResults(null);
    setError("");
    setTrail((prev) => (prev.at(-1)?.id === doc.id ? prev : [...prev, doc]));
  }, []);

  const goTo = (length) => {
    setTrail((prev) => prev.slice(0, length));
    setResults(null);
    if (!length) setOverviewSeen(true);
  };

  /** Open straight away on an exact document number, otherwise let the user choose. */
  const runSearch = useCallback(
    async (text) => {
      searchTask.current?.abort();
      const task = new AbortController();
      searchTask.current = task;
      setSearching(true);
      setError("");
      try {
        const data = await searchLegalGraph(text, 20, { signal: task.signal });
        if (task.signal.aborted) return;
        const matches = data.results || [];
        const exact = matches.filter((d) => d.document_number?.toLowerCase() === text.toLowerCase());
        if (exact.length === 1) open(exact[0]);
        else if (matches.length) setResults(exact.length ? exact : matches);
        else {
          setResults(null);
          setError(`Không tìm thấy văn bản khớp “${text}”.`);
        }
      } catch (err) {
        if (!task.signal.aborted) setError(err.message || "Tìm kiếm thất bại.");
      } finally {
        if (!task.signal.aborted) setSearching(false);
      }
    },
    [open],
  );

  useEffect(() => {
    if (!initialQuery) return;
    const timer = setTimeout(() => runSearch(initialQuery), 0);
    return () => clearTimeout(timer);
  }, [initialQuery, runSearch]);

  useEffect(() => () => searchTask.current?.abort(), []);

  const submit = (event) => {
    event.preventDefault();
    if (query.trim()) runSearch(query.trim());
  };

  return (
    <main className={`${mainClassName} lkg-page`}>
      <header className="lkg-heading">
        <div>
          <h1>Bản đồ tri thức pháp luật</h1>
          <p>Tra một văn bản để biết nó còn hiệu lực không, bị ai sửa đổi và liên quan đến đâu</p>
        </div>
        <form className="lkg-search" onSubmit={submit} onKeyDown={(e) => e.key === "Escape" && setResults(null)}>
          <input
            aria-label="Tìm văn bản pháp luật"
            placeholder="Nhập số hiệu (45/2019/QH14) hoặc tên văn bản…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <button type="submit" className="lkg-primary" disabled={searching}>
            {searching ? "Đang tìm…" : "Tìm"}
          </button>
          {results && (
            <div className="lkg-results">
              <p>
                <span>{results.length} kết quả</span>
                <button type="button" aria-label="Đóng kết quả" onClick={() => setResults(null)}>
                  <span className="material-symbols-outlined" aria-hidden="true">close</span>
                </button>
              </p>
              {results.map((doc) => (
                <button type="button" key={doc.id} onClick={() => open(doc)}>
                  <i style={{ background: statusColor(doc) }} />
                  <span>
                    <strong>{docLabel(doc)}</strong>
                    <small>{doc.title}</small>
                  </span>
                </button>
              ))}
            </div>
          )}
        </form>
      </header>

      <div className="lkg-bar">
        {current ? (
          <nav className="lkg-trail" aria-label="Đường dẫn đã xem">
            <button type="button" onClick={() => goTo(0)}>
              Tổng quan
            </button>
            {trail.slice(-4).map((doc, i) => {
              const index = trail.length - Math.min(trail.length, 4) + i;
              return (
                <button
                  type="button"
                  key={`${doc.id}-${index}`}
                  aria-current={index === trail.length - 1 ? "page" : undefined}
                  onClick={() => goTo(index + 1)}
                >
                  {docLabel(doc)}
                </button>
              );
            })}
          </nav>
        ) : (
          <div className="lkg-quick">
            <span>Tra nhanh:</span>
            {QUICK_PICKS.map(([label, number]) => (
              <button type="button" key={number} onClick={() => runSearch(number)}>
                {label}
              </button>
            ))}
          </div>
        )}
        <ul className="lkg-legend" aria-label="Chú giải màu theo hiệu lực">
          {STATUS_LEGEND.map(([color, label]) => (
            <li key={label}>
              <i style={{ background: color }} />
              {label}
            </li>
          ))}
        </ul>
      </div>

      {error && (
        <div className="lkg-error" role="alert">
          {error}
          <button type="button" aria-label="Đóng thông báo" onClick={() => setError("")}>
            <span className="material-symbols-outlined" aria-hidden="true">close</span>
          </button>
        </div>
      )}

      <div className="lkg-body">
        {/* The overview stays mounted behind the focus view so going back is instant. */}
        {/* Opened from a report: load the network only if there is no single document to show. */}
        {(overviewSeen || (!current && (results || error))) && (
          <LegalOverview hidden={Boolean(current)} onOpen={open} />
        )}
        {current && <LegalFocus key={current.id} doc={current} onOpen={open} />}
      </div>
    </main>
  );
}
