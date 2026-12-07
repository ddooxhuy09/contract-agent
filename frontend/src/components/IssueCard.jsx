import { useMemo, useState } from "react";
import { diffWords, normalizeRiskView, severityLabel } from "../lib/riskDisplay";
import { clauseParagraphs, reportText } from "../lib/presentation";
import HighlightedClause from "./HighlightedClause";
import CiteBlock from "./CiteBlock";
import ProvisionGraph from "./ProvisionGraph";

const TONE_TEXT = { stamp: "text-stamp", caution: "text-caution", quiet: "text-quiet", ok: "text-ok", ink: "text-ink-muted" };

/** One block of an open card: a labelled band, optionally collapsible (then closed content is not mounted). */
function Section({ icon, tone = "ink", title, hint, children, collapsible = false, defaultOpen = true }) {
  const [open, setOpen] = useState(defaultOpen);
  const label = (
    <>
      <span className={`material-symbols-outlined !text-[1.125rem] ${TONE_TEXT[tone]}`} aria-hidden="true">
        {icon}
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-base font-semibold text-ink">{title}</span>
        {hint && <span className="block text-sm text-ink-faint leading-snug">{hint}</span>}
      </span>
    </>
  );
  return (
    <section className="px-4 sm:px-5 py-4">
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
      ) : (
        <h4 className="flex items-center gap-2.5">{label}</h4>
      )}
      {open && <div className="mt-3">{children}</div>}
    </section>
  );
}

/** Rewrite shown as tracked changes: removed words struck in red, new words in green. */
function DiffText({ runs }) {
  return (
    <p className="text-base leading-relaxed text-ink whitespace-pre-wrap break-words leading-[1.8]">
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
  return <div className="space-y-2 text-base leading-relaxed text-ink leading-[1.8]">
    {clauseParagraphs(text).map((paragraph, index) => <p key={index}>{paragraph}</p>)}
  </div>;
}


export default function IssueCard({ risk, open, onToggle, cardId, clauseFallback, onDiscuss }) {
  const view = useMemo(() => normalizeRiskView(risk, clauseFallback), [risk, clauseFallback]);
  const [copied, setCopied] = useState(false);
  const [showChanges, setShowChanges] = useState(false);

  const isCritical = risk.severity === "critical";
  const isInfo = risk.severity === "info";
  const rail = isCritical ? "border-l-stamp" : isInfo ? "border-l-rule-strong" : "border-l-caution";
  const badge = isCritical
    ? "bg-stamp-soft text-stamp"
    : isInfo
      ? "bg-surface-container text-ink-muted"
      : "bg-caution-soft text-caution";

  // A multi-finding Điều gets a title that just joins the topics: show the count and list them as chips
  // instead; a single topic equal to the title is not repeated.
  const topics = view.summaryTopics;
  const titleIsTopicList = topics.length > 1 && view.title.includes(" · ");
  const heading = titleIsTopicList ? `${topics.length} vấn đề cần xem trong điều này` : view.title;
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
      className={`card border-l-4 ${rail} scroll-mt-32 md:scroll-mt-24 overflow-hidden ${open ? "ring-1 ring-quiet/20" : ""}`}
    >
      <button
        type="button"
        onClick={onToggle}
        className="w-full text-left px-4 sm:px-5 py-4 flex items-start gap-3 hover:bg-quiet-soft/30 transition-colors"
        aria-expanded={open}
      >
        <div className="flex-1 min-w-0">
          <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1.5 mb-1.5">
            <span className={`inline-flex items-center gap-1 px-2 py-0.5 text-sm font-semibold rounded-full ${badge}`}>
              <span className="material-symbols-outlined !text-[0.9375rem]" style={{ fontVariationSettings: "'FILL' 1" }} aria-hidden="true">
                {isCritical ? "error" : isInfo ? "info" : "warning"}
              </span>
              {severityLabel(risk.severity)}{risk.number ? ` · ${risk.number}` : ""}
            </span>
            <h3 className="text-base font-semibold text-ink-muted">{risk.clause_ref || "Điều khoản"}</h3>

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
            <p className="mt-1.5 text-base text-ink-muted leading-relaxed line-clamp-2">{reportText(view.description)}</p>
          )}
        </div>
        <span className="material-symbols-outlined text-ink-faint shrink-0 mt-1" aria-hidden="true">
          {open ? "expand_less" : "expand_more"}
        </span>
        <span className="sr-only">{open ? "Đóng nhận xét" : "Mở nhận xét"}</span>
      </button>

      {open && (
        <div className="border-t border-rule divide-y divide-rule">
          {view.findings.length > 0 ? (
            <Section icon="help" tone={isCritical ? "stamp" : "caution"} title="Vấn đề">
              <div className="space-y-4">
                {view.findings.map((finding, index) => <div key={finding.key || index} className="rounded-lg border border-rule p-3 sm:p-4">
                  <h4 className="text-base font-semibold text-ink">{index + 1}. {reportText(finding.title)}</h4>
                  <p className="text-base leading-relaxed text-ink-muted mt-2">{reportText(finding.description)}</p>
                </div>)}
              </div>
            </Section>
          ) : reasons.length > 0 ? (
            <Section icon="help" tone={isCritical ? "stamp" : "caution"} title="Vấn đề">
              <ul className="space-y-1.5">
                {reasons.map((r, i) => (
                  <li key={i} className="flex gap-2.5 items-start text-base leading-relaxed text-ink leading-relaxed">
                    <span className="shrink-0 mt-2.5 w-1.5 h-1.5 rounded-full bg-rule-strong" aria-hidden="true" />
                    <span>{reportText(r)}</span>
                  </li>
                ))}
              </ul>
            </Section>
          ) : view.description && <Section icon="help" title="Vấn đề"><p className="text-base leading-relaxed text-ink">{reportText(view.description)}</p></Section>}

          {(risk.optionalAddition || view.originalClause || citations.length > 0 || graphPaths.length > 0) && (
            <Section icon="balance" tone="quiet" title="Đối chiếu">
              <div className={`grid grid-cols-1 items-start gap-4 ${view.originalClause || risk.optionalAddition ? "xl:grid-cols-2" : ""}`}>
                {risk.optionalAddition ? <div className="min-w-0 rounded-lg border border-rule bg-paper p-4">
                  <h5 className="mb-3 text-sm font-semibold text-ink-muted">Nội dung bổ sung</h5>
                  <ul className="list-disc pl-5 space-y-2 text-base leading-relaxed">{view.actions.map((action, index) => <li key={index}>{reportText(action)}</li>)}</ul>
                  {view.originalClause && <div className="mt-4 border-t border-rule pt-3"><h5 className="mb-2 text-sm font-semibold text-ink-muted">Trong hợp đồng</h5><HighlightedClause text={view.originalClause} risk={risk} /></div>}
                </div> : view.originalClause && <div className="min-w-0 rounded-lg border border-rule bg-paper p-4">
                  <h5 className="mb-3 text-sm font-semibold text-ink-muted">Trong hợp đồng</h5>
                  <HighlightedClause text={view.originalClause} risk={risk} />
                </div>}
                <div className="min-w-0 space-y-3">
                  <h5 className="text-sm font-semibold text-quiet">Đối chiếu với văn bản pháp luật</h5>
                  {citations.length > 0 ? citations.map((cite, index) => <CiteBlock key={index} cite={cite} defaultExpanded />)
                    : <p className="text-base text-ink-muted">Chưa có nguồn đối chiếu đã gắn.</p>}
                </div>
              </div>
              {graphPaths.length > 0 && <details className="mt-4 border-t border-rule pt-2">
                <summary className="min-h-11 cursor-pointer py-3 text-base font-medium text-quiet">Graph · Quan hệ giữa các căn cứ pháp luật</summary>
                <ProvisionGraph paths={graphPaths} />
              </details>}
            </Section>
          )}

          {view.impact.length > 0 && (
            <Section icon="warning_amber" tone="stamp" title="Hậu quả nếu không sửa" hint={view.findings.length > 1 ? "Tổng hợp ảnh hưởng của các vấn đề trong điều khoản này." : undefined}>
              <ul className="list-disc pl-5 space-y-2 text-base leading-relaxed text-ink">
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
              hint="Các việc cần trao đổi để sửa điều khoản này."
            >
              {view.actions.length > 0 && !risk.optionalAddition && (
                <ul className="space-y-1.5 mb-3">
                  {view.actions.map((a, i) => (
                    <li key={i} className="flex gap-2 text-base leading-relaxed text-ink">
                      <span className="material-symbols-outlined text-ok !text-[1.125rem] shrink-0" aria-hidden="true">
                        check_circle
                      </span>
                      <span>{reportText(a)}</span>
                    </li>
                  ))}
                </ul>
              )}
              {onDiscuss && <button type="button" className="inline-flex items-center gap-2 min-h-11 px-3 py-2 mb-3 rounded-lg bg-quiet-soft text-sm font-semibold text-quiet" title="Hỏi thêm / trao đổi cách sửa" onClick={() => onDiscuss(risk)}><span className="material-symbols-outlined" aria-hidden="true">chat</span><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Hỏi thêm / trao đổi cách sửa">chat</span><span className="sr-only">Hỏi thêm / trao đổi cách sửa</span></button>}
              {view.revisedClause && (
                <>
                  <details open className="rounded-lg border border-ok/30 bg-paper-raised p-3">
                    <summary className="cursor-pointer text-sm font-semibold text-quiet min-h-11 py-3">Xem câu chữ đề xuất và sao chép</summary>
                    <p className="text-sm text-ink-muted mb-3">Bản gợi ý để trao đổi; kiểm tra lại trước khi đưa vào hợp đồng.</p>
                  <div>
                    {showChanges ? <DiffText runs={revisedRuns} /> : <ClauseText text={view.revisedClause} />}
                  </div>
                  <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2">
                    <button
                      type="button"
                      title={copied ? "Đã sao chép" : "Sao chép bản sửa"}
                      onClick={copyRevised}
                      className="inline-flex items-center gap-1.5 min-h-11 px-3.5 rounded-lg bg-quiet text-white text-base font-semibold hover:bg-quiet/90 transition-colors"
                    >
                      <span className="material-symbols-outlined !text-[1rem]" aria-hidden="true">
                        {copied ? "check" : "content_copy"}
                      </span>
                      <span className="sr-only">{copied ? "Đã sao chép" : "Sao chép bản sửa"}</span>
                    </button>
                    {hasChanges && (
                      <>
                        <button
                          type="button"
                          onClick={() => setShowChanges((v) => !v)}
                          aria-pressed={showChanges} title={showChanges ? "Xem bản sạch" : "Xem thay đổi"}
                          className="inline-flex items-center gap-1.5 min-h-11 px-3 rounded-lg border border-rule text-base font-medium text-ink-muted hover:border-quiet/40 hover:text-quiet transition-colors"
                        >
                          <span className="material-symbols-outlined !text-[1rem]" aria-hidden="true">
                            {showChanges ? "visibility_off" : "difference"}
                          </span>
                          <span className="sr-only">{showChanges ? "Xem bản sạch" : "Xem thay đổi"}</span>
                        </button>
                        {showChanges && (
                          <span className="flex items-center gap-3 text-sm text-ink-muted">
                            <span><del className="text-stamp bg-stamp-soft rounded-sm px-1">đã bỏ</del></span>
                            <span><ins className="no-underline text-ok font-medium bg-ok-soft rounded-sm px-1">thêm mới</ins></span>
                          </span>
                        )}
                      </>
                    )}
                  </div>
                  </details>
                </>
              )}
            </Section>
          )}


        </div>
      )}
      {onDiscuss && !(open && (view.revisedClause || view.actions.length > 0)) && <div className="px-4 sm:px-5 pb-3"><button type="button" className="text-sm text-quiet underline min-h-11 text-left" title="Hỏi thêm / trao đổi cách sửa" onClick={() => onDiscuss(risk)}><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Hỏi thêm / trao đổi cách sửa">chat</span><span className="sr-only">Hỏi thêm / trao đổi cách sửa</span></button></div>}
    </article>
  );
}
