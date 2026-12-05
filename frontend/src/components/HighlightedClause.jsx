import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { locateFindings } from "../lib/contractHighlights";
import { formatDisplayText } from "../lib/presentation";

const TIP_WIDTH = 380;

/** Fixed position for the popover under (or, near the bottom of the screen, above) its highlight. */
function place(anchor) {
  const r = anchor.getBoundingClientRect();
  const width = Math.min(TIP_WIDTH, window.innerWidth - 16);
  const above = r.bottom + 280 > window.innerHeight && r.top > 280;
  return {
    width,
    above,
    left: Math.max(8, Math.min(r.left, window.innerWidth - width - 8)),
    top: above ? r.top - 6 : r.bottom + 6,
  };
}

/** Popover for one highlight: what is wrong and the law it breaks, with the article's wording. */
function Tip({ tip, risk, tipRef, onEnter, onLeave }) {
  return createPortal(
    <div
      ref={tipRef}
      role="dialog"
      aria-label="Điều luật bị vi phạm"
      onMouseEnter={onEnter}
      onMouseLeave={onLeave}
      style={{ left: tip.left, top: tip.top, width: tip.width, transform: tip.above ? "translateY(-100%)" : undefined }}
      className="fixed z-50 max-h-[min(24rem,60vh)] overflow-y-auto rounded-lg border border-rule bg-paper-raised shadow-xl p-3 space-y-3"
    >
      {tip.findings.map((finding, i) => {
        const critical = (finding.severity || risk.severity) === "critical";
        const cites = (finding.legal_citations?.length ? finding.legal_citations : risk.legal_citations || [])
          .filter((c) => c?.title)
          .slice(0, 3);
        return (
          <div key={i} className={i ? "pt-3 border-t border-rule" : ""}>
            <p className="flex items-start gap-1.5 text-[0.8125rem] font-semibold text-ink leading-snug">
              <span className={`mt-1.5 w-2 h-2 rounded-full shrink-0 ${critical ? "bg-stamp" : "bg-caution"}`} />
              <span>
                <span className={`mr-1 ${critical ? "text-stamp" : "text-caution"}`}>
                  {critical ? "Vi phạm:" : "Cần lưu ý:"}
                </span>
                {finding.title || risk.title}
              </span>
            </p>
            {cites.map((c, j) => (
              <div key={j} className="mt-2 rounded-md border border-quiet/30 bg-quiet-soft/40 p-2">
                <p className="flex items-start gap-1.5 text-[0.75rem] font-medium text-quiet leading-snug">
                  <span className="material-symbols-outlined !text-[1rem] shrink-0">menu_book</span>
                  {formatDisplayText(c.title)}
                </p>
                {(c.quote || c.summary) && (
                  <p className="mt-1 pl-5 text-[0.75rem] text-ink-muted leading-relaxed whitespace-pre-line line-clamp-5">
                    {formatDisplayText(c.quote || c.summary)}
                  </p>
                )}
              </div>
            ))}
          </div>
        );
      })}
    </div>,
    document.body,
  );
}

/** A contract clause with each violating sentence highlighted; hover, focus or tap one to see the law. */
export default function HighlightedClause({ text, risk }) {
  const clause = useMemo(() => String(text || "").normalize("NFC"), [text]);
  const spans = useMemo(() => locateFindings(clause, {
    ...risk,
    findings: risk.findings?.map(finding => ({ ...finding, violated_text: formatDisplayText(finding.violated_text) })),
  }), [clause, risk]);
  const [tip, setTip] = useState(null);
  const tipRef = useRef(null);
  const hideTimer = useRef(null);

  // The popover is fixed: follow its highlight on scroll, close once it is off-screen, on Escape,
  // or on a tap outside both the popover and the highlights.
  const tipOpen = Boolean(tip);
  useEffect(() => {
    if (!tipOpen) return undefined;
    const onScroll = (e) => {
      if (tipRef.current?.contains(e.target)) return;
      setTip((t) => {
        const r = t?.anchor.getBoundingClientRect();
        return r && r.bottom > 0 && r.top < window.innerHeight ? { ...t, ...place(t.anchor) } : null;
      });
    };
    const onDown = (e) => {
      if (!tipRef.current?.contains(e.target) && !e.target.closest?.("mark[data-hl]")) setTip(null);
    };
    const onKey = (e) => e.key === "Escape" && setTip(null);
    window.addEventListener("scroll", onScroll, true);
    document.addEventListener("pointerdown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("scroll", onScroll, true);
      document.removeEventListener("pointerdown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [tipOpen]);

  const show = (e, span) => {
    clearTimeout(hideTimer.current);
    setTip({ findings: span.findings, anchor: e.currentTarget, ...place(e.currentTarget) });
  };
  const hideSoon = () => {
    clearTimeout(hideTimer.current);
    hideTimer.current = setTimeout(() => setTip(null), 200);
  };
  const keepOpen = () => clearTimeout(hideTimer.current);

  const parts = [];
  let at = 0;
  spans.forEach((span, i) => {
    if (span.start > at) parts.push(clause.slice(at, span.start));
    const critical = span.findings.some((f) => (f.severity || risk.severity) === "critical");
    parts.push(
      <mark
        key={i}
        data-hl=""
        tabIndex={0}
        role="button"
        aria-label={`${critical ? "Vi phạm" : "Cần lưu ý"}: ${span.findings.map((f) => f.title).join("; ")}. Nhấn để xem điều luật.`}
        onMouseEnter={(e) => show(e, span)}
        onMouseLeave={hideSoon}
        onFocus={(e) => show(e, span)}
        onBlur={hideSoon}
        onClick={(e) => show(e, span)}
        className={`text-ink rounded-sm cursor-pointer transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-quiet ${
          critical
            ? "bg-yellow-200 hover:bg-yellow-300 underline decoration-stamp/70 decoration-2 underline-offset-4"
            : "bg-yellow-100 hover:bg-yellow-200"
        }`}
      >
        {clause.slice(span.start, span.end)}
      </mark>,
    );
    at = span.end;
  });
  if (at < clause.length) parts.push(clause.slice(at));

  return (
    <>
      <p className="ui-text text-ink whitespace-pre-wrap leading-[1.8]">{parts}</p>
      {spans.length > 0 && (
        <p className="mt-2 text-[0.75rem] text-ink-faint">Rê chuột hoặc chạm vào chỗ tô vàng để xem điều luật bị vi phạm.</p>
      )}
      {tip && <Tip tip={tip} risk={risk} tipRef={tipRef} onEnter={keepOpen} onLeave={hideSoon} />}
    </>
  );
}
