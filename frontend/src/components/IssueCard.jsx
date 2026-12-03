import { useMemo, useState } from "react";
import { citationBody, diffWords, normalizeRiskView, severityLabel } from "../lib/riskDisplay";
import HighlightedClause from "./HighlightedClause";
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
        <span className="block text-[0.875rem] font-semibold text-ink">{title}</span>
        {hint && <span className="block text-[0.75rem] text-ink-faint leading-snug">{hint}</span>}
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
    <p className="ui-text text-ink whitespace-pre-wrap break-words leading-[1.8]">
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

function CiteBlock({ cite }) {
  const [full, setFull] = useState(false);
  const body = citationBody(cite);
  if (!cite) return null;
  const heading = cite.article && cite.docNumber ? `${cite.article} · ${cite.docNumber}` : cite.title;
  const meta =
    [cite.title?.includes("—") ? cite.title.split("—").slice(1).join("—").trim() : null, cite.status]
      .filter(Boolean)
      .join(" · ") || "Còn hiệu lực";
  const long = (body.text || "").length > 260;
  return (
    <div className="rounded-lg border border-quiet/25 bg-quiet-soft/30 p-3 min-w-0">
      <p className="flex items-start gap-2 text-[0.8125rem] font-semibold text-ink leading-snug">
        <span className="material-symbols-outlined text-quiet !text-[1rem] shrink-0 mt-px" aria-hidden="true">
          menu_book
        </span>
        <span className="min-w-0 break-words">{heading}</span>
      </p>
      <p className="mt-0.5 pl-6 text-[0.75rem] text-ink-faint break-words">{meta}</p>
      {body.gist && <p className="mt-2 pl-6 text-[0.8125rem] text-ink-muted leading-relaxed">{body.gist}</p>}
      {body.text ? (
        <div className="mt-2 pl-6">
          <blockquote
            className={`border-l-2 border-quiet/40 pl-2.5 text-[0.8125rem] leading-relaxed text-ink whitespace-pre-wrap break-words ${
              long && !full ? "line-clamp-4" : ""
            }`}
          >
            {body.text}
          </blockquote>
          {long && (
            <button
              type="button"
              onClick={() => setFull((v) => !v)}
              className="mt-1 text-[0.75rem] font-medium text-quiet hover:underline"
            >
              {full ? "Thu gọn" : body.kind === "verbatim" ? "Xem toàn bộ nguyên văn" : "Xem thêm"}
            </button>
          )}
        </div>
      ) : (
        <p className="mt-2 pl-6 ui-text text-ink-faint italic">Chưa lấy được nội dung điều luật.</p>
      )}
      {(cite.deepLink || cite.sourceUrl) && (
        <a
          href={cite.deepLink || cite.sourceUrl}
          target="_blank"
          rel="noreferrer"
          className="mt-2.5 ml-6 inline-flex items-center gap-1 text-[0.8125rem] font-medium text-quiet hover:text-ink"
        >
          <span className="material-symbols-outlined !text-[0.875rem]" aria-hidden="true">open_in_new</span>
          {cite.deepLink ? "Mở đúng vị trí điều luật" : "Mở văn bản nguồn"}
        </a>
      )}
    </div>
  );
}

export default function IssueCard({ risk, open, onToggle, cardId, clauseFallback }) {
  const view = useMemo(() => normalizeRiskView(risk, clauseFallback), [risk, clauseFallback]);
  const [copied, setCopied] = useState(false);
  const [showChanges, setShowChanges] = useState(true);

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
  const heading = titleIsTopicList ? `${topics.length} vi phạm trong điều này` : view.title;
  const chips = titleIsTopicList ? topics : topics.filter((t) => t !== view.title);
  const reasons = view.reasons.filter((r) => r !== view.title);

  // Cited provision paths, for the layered graph.
  const graphPaths = useMemo(
    () => [...new Set(view.citations.map((c) => c.evidencePath).filter(Boolean))].slice(0, 12),
    [view.citations],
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
            <span className={`inline-flex items-center gap-1 px-2 py-0.5 text-[0.75rem] font-semibold rounded-full ${badge}`}>
              <span className="material-symbols-outlined !text-[0.9375rem]" style={{ fontVariationSettings: "'FILL' 1" }} aria-hidden="true">
                {isCritical ? "error" : isInfo ? "info" : "warning"}
              </span>
              {severityLabel(risk.severity)}
            </span>
            <h3 className="text-[0.875rem] font-semibold text-ink-muted">{risk.clause_ref || "Điều khoản"}</h3>
            {typeof view.confidence === "number" && (
              <span className="text-[0.75rem] text-ink-faint tabular-nums">· Tin cậy {Math.round(view.confidence * 100)}%</span>
            )}
          </div>
          <p className="text-[1rem] font-semibold text-ink leading-snug break-words">{heading}</p>
          {chips.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-1.5">
              {chips.map((t) => (
                <span
                  key={t}
                  className="inline-flex items-center px-2 py-0.5 rounded-full bg-paper border border-rule text-[0.75rem] font-medium text-ink-muted break-words"
                >
                  {t}
                </span>
              ))}
            </div>
          )}
          {!open && view.description && view.description !== view.title && !chips.length && (
            <p className="mt-1.5 text-[0.875rem] text-ink-muted leading-relaxed line-clamp-2">{view.description}</p>
          )}
        </div>
        <span className="material-symbols-outlined text-ink-faint shrink-0 mt-1" aria-hidden="true">
          {open ? "expand_less" : "expand_more"}
        </span>
      </button>

      {open && (
        <div className="border-t border-rule divide-y divide-rule">
          {reasons.length > 0 && (
            <Section icon="help" tone={isCritical ? "stamp" : "caution"} title="Vì sao sai">
              <ul className="space-y-1.5">
                {reasons.map((r, i) => (
                  <li key={i} className="flex gap-2.5 items-start ui-text text-ink leading-relaxed">
                    <span className="shrink-0 mt-2.5 w-1.5 h-1.5 rounded-full bg-rule-strong" aria-hidden="true" />
                    <span>{r}</span>
                  </li>
                ))}
              </ul>
            </Section>
          )}

          {(view.originalClause || view.citations.length > 0) && (
            <Section icon="compare_arrows" tone="quiet" title="Đối chiếu" hint="Câu tô vàng trong hợp đồng ↔ điều luật bị vi phạm">
              <div className={`grid grid-cols-1 items-start gap-3 ${view.originalClause ? "lg:grid-cols-2" : ""}`}>
                {view.originalClause && (
                  <div className="min-w-0 rounded-lg border border-rule bg-paper p-3">
                    <p className="meta-text text-ink-faint uppercase mb-1.5">Trong hợp đồng</p>
                    <HighlightedClause text={view.originalClause} risk={risk} />
                  </div>
                )}
                <div className="min-w-0 space-y-2">
                  <p className="meta-text text-quiet uppercase">Căn cứ pháp luật</p>
                  {view.citations.length > 0 ? (
                    view.citations.map((c, i) => <CiteBlock key={i} cite={c} />)
                  ) : (
                    <p className="ui-text text-ink-faint italic">Chưa có căn cứ đã gắn.</p>
                  )}
                </div>
              </div>
            </Section>
          )}

          {(view.revisedClause || view.actions.length > 0) && (
            <Section
              icon="edit_note"
              tone="ok"
              title="Đề xuất sửa"
              hint={view.revisedClause ? "Bản sửa gộp mọi lỗi của điều này" : undefined}
            >
              {view.actions.length > 0 && (
                <ul className="space-y-1.5 mb-3">
                  {view.actions.map((a, i) => (
                    <li key={i} className="flex gap-2 ui-text text-ink">
                      <span className="material-symbols-outlined text-ok !text-[1.125rem] shrink-0" aria-hidden="true">
                        check_circle
                      </span>
                      <span>{a}</span>
                    </li>
                  ))}
                </ul>
              )}
              {view.revisedClause && (
                <>
                  <div className="rounded-lg border border-ok/30 bg-paper-raised p-3">
                    <DiffText runs={showChanges ? revisedRuns : [{ t: "same", v: view.revisedClause }]} />
                  </div>
                  <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2">
                    <button
                      type="button"
                      onClick={copyRevised}
                      className="inline-flex items-center gap-1.5 min-h-11 px-3.5 rounded-lg bg-quiet text-white text-[0.8125rem] font-semibold hover:bg-quiet/90 transition-colors"
                    >
                      <span className="material-symbols-outlined !text-[1rem]" aria-hidden="true">
                        {copied ? "check" : "content_copy"}
                      </span>
                      {copied ? "Đã sao chép" : "Sao chép bản sửa"}
                    </button>
                    {hasChanges && (
                      <>
                        <button
                          type="button"
                          onClick={() => setShowChanges((v) => !v)}
                          aria-pressed={showChanges}
                          className="inline-flex items-center gap-1.5 min-h-11 px-3 rounded-lg border border-rule text-[0.8125rem] font-medium text-ink-muted hover:border-quiet/40 hover:text-quiet transition-colors"
                        >
                          <span className="material-symbols-outlined !text-[1rem]" aria-hidden="true">
                            {showChanges ? "visibility_off" : "difference"}
                          </span>
                          {showChanges ? "Xem bản sạch" : "Xem thay đổi"}
                        </button>
                        {showChanges && (
                          <span className="flex items-center gap-3 text-[0.75rem] text-ink-muted">
                            <span><del className="text-stamp bg-stamp-soft rounded-sm px-1">đã bỏ</del></span>
                            <span><ins className="no-underline text-ok font-medium bg-ok-soft rounded-sm px-1">thêm mới</ins></span>
                          </span>
                        )}
                      </>
                    )}
                  </div>
                </>
              )}
            </Section>
          )}

          {view.impact.length > 0 && (
            <Section icon="report" tone="stamp" title="Hệ quả nếu giữ nguyên" hint="Rủi ro pháp lý / thực tế" collapsible defaultOpen={false}>
              <ul className="space-y-2 ui-text text-ink">
                {view.impact.map((item, i) => (
                  <li key={i} className="flex gap-2">
                    <span className="material-symbols-outlined text-stamp !text-[1rem] shrink-0 mt-0.5" aria-hidden="true">
                      report
                    </span>
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </Section>
          )}

          {graphPaths.length > 0 && (
            <Section
              icon="hub"
              tone="quiet"
              title="Vị trí điều luật trong hệ thống văn bản"
              hint="Đồ thị các điều được trích dẫn và văn bản sửa đổi liên quan"
              collapsible
              defaultOpen={false}
            >
              <ProvisionGraph paths={graphPaths} />
            </Section>
          )}
        </div>
      )}
    </article>
  );
}
