import { useMemo, useState } from "react";
import { diffWords, normalizeRiskView, severityLabel } from "../lib/riskDisplay";
import { clauseParagraphs, reportText } from "../lib/presentation";
import HighlightedClause from "./HighlightedClause";
import CiteBlock from "./CiteBlock";
import ProvisionGraph from "./ProvisionGraph";

const TONE_TEXT = { stamp: "text-stamp", caution: "text-caution", quiet: "text-quiet", ok: "text-ok", ink: "text-ink-muted" };

/** One block of an open card: a labelled band, optionally collapsible (then closed content is not mounted). */
export function Section({ icon, tone = "ink", title, hint, children, collapsible = false, defaultOpen = true }) {
  const [open, setOpen] = useState(defaultOpen);
  const label = (
    <>
      <span className={`material-symbols-outlined !text-[1.125rem] ${TONE_TEXT[tone]}`} aria-hidden="true">
        {icon}
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-sm font-semibold text-ink">{title}</span>
        {hint && <span className="block text-sm text-ink-faint leading-snug">{hint}</span>}
      </span>
    </>
  );
  return (
    <section className="report-item-section px-4 sm:px-5 py-3">
      {collapsible ? (
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          className="-mx-2 -my-1.5 px-2 py-1.5 min-h-11 w-[calc(100%+1rem)] flex items-center gap-2.5 text-left rounded-lg hover:bg-quiet-soft/40 transition-colors"
        >
          {label}
          <span className="material-symbols-outlined text-ink-faint" aria-hidden="true">
            {open ? "expand_less" : "expand_more"}
          </span>
        </button>
      ) : title ? (
        <h4 className="flex items-center gap-2.5">{label}</h4>
      ) : null}
      {(!collapsible || open) && <div className={title ? "mt-3" : undefined}>{children}</div>}
    </section>
  );
}

/** Rewrite shown as tracked changes: removed words struck in red, new words in green. */
function DiffText({ runs }) {
  return (
    <p className="text-sm leading-[1.6] text-ink whitespace-pre-wrap break-words leading-[1.6]">
      {runs.map((r, i) => {
        const word = r.v.trimEnd();
        const space = r.v.slice(word.length);
        if (r.t === "del") {
          return (
            <span key={i}>
              <del className="text-stamp bg-stamp-soft rounded-sm decoration-stamp/70">{word}</del>
              {space}
            </span>
          );
        }
        if (r.t === "add") {
          return (
            <span key={i}>
              <ins className="no-underline text-ok font-medium bg-ok-soft rounded-sm">{word}</ins>
              {space}
            </span>
          );
        }
        return <span key={i}>{r.v}</span>;
      })}
    </p>
  );
}

function ClauseText({ text }) {
  return <div className="space-y-2 text-sm leading-[1.6] text-ink leading-[1.6]">
    {clauseParagraphs(text).map((paragraph, index) => <p key={index}>{paragraph}</p>)}
  </div>;
}


export default function IssueCard({ risk, open, onToggle, cardId, clauseFallback, onDiscuss }) {
  const view = useMemo(() => normalizeRiskView(risk, clauseFallback), [risk, clauseFallback]);
  const [copied, setCopied] = useState(false);
  const [showChanges, setShowChanges] = useState(false);

  const isCritical = risk.severity === "critical";
  const isInfo = risk.severity === "info";
  const tone = isCritical ? "stamp" : isInfo ? "ink" : "caution";
  const badge = isCritical
    ? "bg-stamp-soft text-stamp"
    : isInfo
      ? "bg-surface-container text-ink-muted"
      : "bg-caution-soft text-caution";

  // A multi-finding Điều gets a title that just joins the topics: show the count and list them as chips
  // instead; a single topic equal to the title is not repeated.
  const topics = view.summaryTopics;
  const titleIsTopicList = topics.length > 1 && view.title.includes(" · ");
  const heading = view.title;
  const chips = titleIsTopicList ? topics : topics.filter((t) => t !== view.title);
  const reasons = view.reasons.filter((r) => r !== view.title);

  const citations = useMemo(() => {
    const sources = [...view.citations, ...view.findings.flatMap(finding => finding.citations)];
    return [...new Map(sources.map(cite => [JSON.stringify(cite), cite])).values()];
  }, [view]);
  const graphPaths = useMemo(
    () => [...new Set(citations.map(c => c.evidencePath).filter(Boolean))].slice(0, 12),
    [citations],
  );

  const revisedRuns = useMemo(
    () =>
      view.originalClause ? diffWords(view.originalClause, view.revisedClause) : [{ t: "same", v: view.revisedClause || "" }],
    [view.originalClause, view.revisedClause],
  );
  const hasChanges = revisedRuns.some((r) => r.t !== "same");

  const copyRevised = async () => {
    if (!view.revisedClause) return;
    try {
      await navigator.clipboard.writeText(view.revisedClause);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* ignore */
    }
  };

  return (
    <article
      id={cardId}
      className="review-item scroll-mt-32 md:scroll-mt-24 overflow-hidden"
    >
      <button
        type="button"
        onClick={onToggle}
        className="report-item-trigger"
        aria-expanded={open}
      >
        <div className="flex-1 min-w-0">
          <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1.5 mb-1.5">
            <span className={`report-item-badge ${badge}`}>
              <span className="material-symbols-outlined !text-[0.9375rem]" style={{ fontVariationSettings: "'FILL' 1" }} aria-hidden="true">
                {isCritical ? "error" : isInfo ? "info" : "warning"}
              </span>
              {severityLabel(risk.severity)}{risk.number ? ` · ${risk.number}` : ""}
            </span>
            <h3 className="text-sm font-semibold text-ink-muted">{risk.clause_ref || "Điều khoản"}</h3>

          </div>
          <p className="text-[1rem] font-semibold text-ink leading-snug break-words first-letter:uppercase">{reportText(heading)}</p>
          {!open && chips.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-1.5">
              {chips.map((t) => (
                <span
                  key={t}
                  className="inline-flex items-center px-2 py-0.5 rounded-full bg-paper border border-rule text-sm font-medium text-ink-muted break-words"
                >
                  {reportText(t)}
                </span>
              ))}
            </div>
          )}
          {!open && view.description && view.description !== view.title && !chips.length && (
            <p className="mt-1.5 text-sm text-ink-muted leading-[1.6] break-words">{reportText(view.description)}</p>
          )}
        </div>
        <span className="material-symbols-outlined text-ink-faint shrink-0 mt-1" aria-hidden="true">
          {open ? "expand_less" : "expand_more"}
        </span>
        <span className="sr-only">{open ? "Đóng nhận xét" : "Mở nhận xét"}</span>
      </button>

      {open && (
        <div className="review-item-body">
          {view.findings.length > 0 ? (
            <Section>
              <div className="space-y-3">
                {view.findings.map((finding, index) => <div key={finding.key || index} className="space-y-0.5">
                  {(view.findings.length > 1 || finding.title !== view.title) && <h4 className="text-base leading-snug font-semibold text-ink">{view.findings.length > 1 ? `${index + 1}. ` : ""}{reportText(finding.title)}</h4>}
                  <p className="text-sm leading-normal text-ink-muted">{reportText(finding.description)}</p>
                </div>)}
              </div>
            </Section>
          ) : reasons.length > 0 ? (
            <Section>
              <ul className="space-y-1.5">
                {reasons.map((r, i) => (
                  <li key={i} className="flex gap-2.5 items-start text-sm leading-[1.6] text-ink leading-[1.6]">
                    <span className="shrink-0 mt-2.5 w-1.5 h-1.5 rounded-full bg-rule-strong" aria-hidden="true" />
                    <span>{reportText(r)}</span>
                  </li>
                ))}
              </ul>
            </Section>
          ) : view.description && view.description !== view.title && <Section><p className="text-base leading-[1.6] text-ink">{reportText(view.description)}</p></Section>}

          {(risk.optionalAddition || view.originalClause || citations.length > 0 || graphPaths.length > 0) && (
            <Section icon="balance" tone="quiet" title="Hợp đồng & căn cứ pháp luật" collapsible defaultOpen={false}>
              <div className={`grid grid-cols-1 items-start gap-4 ${view.originalClause ? "xl:grid-cols-2" : ""}`}>
                {view.originalClause && <div className="contract-excerpt min-w-0">
                  <h5 className="mb-3 text-sm font-semibold text-ink-muted">Trong hợp đồng</h5>
                  <HighlightedClause text={view.originalClause} risk={risk} />
                </div>}
                <div className="min-w-0 space-y-3">
                  <h5 className="text-sm font-semibold text-quiet">Đối chiếu với văn bản pháp luật</h5>
                  {citations.length > 0 ? citations.map((cite, index) => <CiteBlock key={index} cite={cite} defaultExpanded />)
                    : <p className="text-sm text-ink-muted">Chưa có nguồn đối chiếu đã gắn.</p>}
                </div>
              </div>
              {graphPaths.length > 0 && <details className="content-detail mt-3">
                <summary>Quan hệ giữa các căn cứ pháp luật</summary>
                <ProvisionGraph paths={graphPaths} />
              </details>}
            </Section>
          )}

          {view.impact.length > 0 && (
            <Section icon="warning_amber" tone={tone} title="Hậu quả nếu không sửa" collapsible defaultOpen={false} hint={view.findings.length > 1 ? "Tổng hợp ảnh hưởng của các vấn đề trong điều khoản này." : undefined}>
              <ul className="list-disc pl-5 space-y-2 text-sm leading-[1.6] text-ink">
                {view.impact.map((item, i) => (
                  <li key={i}>{reportText(item)}</li>
                ))}
              </ul>
            </Section>
          )}



          {(view.revisedClause || view.actions.length > 0) && (
            <Section
              icon="edit_note"
              tone="ok"
              title={risk.optionalAddition ? "Nội dung bổ sung" : "Đề xuất"}
            >
              {view.actions.length > 0 && (
                <ul className="space-y-1.5 mb-3">
                  {view.actions.map((a, i) => (
                    <li key={i} className="flex gap-2 text-sm leading-[1.6] text-ink">
                      <span className="material-symbols-outlined text-ok !text-[1.125rem] shrink-0" aria-hidden="true">
                        check_circle
                      </span>
                      <span>{reportText(a)}</span>
                    </li>
                  ))}
                </ul>
              )}
              {view.revisedClause && (
                <div className="overflow-hidden rounded-lg border border-rule">
                  <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 border-b border-rule bg-paper px-3 py-1.5">
                    <h5 className="text-sm font-semibold text-ink">Câu chữ đề xuất</h5>
                    <div className="flex flex-wrap items-center gap-1">
                      {hasChanges && (
                        <button
                          type="button"
                          onClick={() => setShowChanges((v) => !v)}
                          aria-pressed={showChanges}
                          className="inline-flex min-h-11 items-center gap-1.5 rounded-md px-2 text-sm font-medium text-ink-muted hover:bg-quiet-soft hover:text-quiet transition-colors"
                        >
                          <span className="material-symbols-outlined !text-[1rem]" aria-hidden="true">{showChanges ? "visibility_off" : "difference"}</span>
                          {showChanges ? "Xem bản sạch" : "Xem thay đổi"}
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={copyRevised}
                        aria-label={copied ? "Đã sao chép câu chữ đề xuất" : "Sao chép câu chữ đề xuất"}
                        className="inline-flex min-h-11 items-center gap-1.5 rounded-md px-2 text-sm font-semibold text-quiet hover:bg-quiet-soft transition-colors"
                      >
                        <span className="material-symbols-outlined !text-[1rem]" aria-hidden="true">{copied ? "check" : "content_copy"}</span>
                        {copied ? "Đã sao chép" : "Sao chép"}
                      </button>
                    </div>
                  </div>
                  <div className="p-3 break-words">
                    {showChanges && (
                      <div className="mb-2 flex flex-wrap items-center gap-3 text-xs text-ink-muted">
                        <del className="rounded-sm bg-stamp-soft px-1 text-stamp">Đã bỏ</del>
                        <ins className="rounded-sm bg-ok-soft px-1 text-ok no-underline">Thêm mới</ins>
                      </div>
                    )}
                    {showChanges ? <DiffText runs={revisedRuns} /> : <ClauseText text={view.revisedClause} />}
                  </div>
                </div>
              )}
              {view.revisedClause && <p className="mt-2 text-xs leading-relaxed text-ink-faint">Bản gợi ý; cần rà soát trước khi đưa vào hợp đồng.</p>}
            </Section>
          )}


        </div>
      )}
      {onDiscuss && <footer className="flex justify-end border-t border-rule px-4 py-2 sm:px-5">
        <button type="button" className="inline-flex items-center gap-2 min-h-11 px-3 py-2 rounded-lg bg-quiet-soft text-sm font-semibold text-quiet hover:bg-quiet-soft/70 transition-colors" title="Hỏi thêm về nhận xét, căn cứ pháp luật, hậu quả hoặc hướng xử lý của mục này" onClick={() => onDiscuss(risk)}>
          <span className="material-symbols-outlined button-icon" aria-hidden="true">chat</span>
          <span className="action-label">Hỏi thêm về vấn đề này</span>
        </button>
      </footer>}
    </article>
  );
}
