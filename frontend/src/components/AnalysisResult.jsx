import { createPortal } from "react-dom";
import CiteBlock from "./CiteBlock";
import ReportVersions from "./ReportVersions";
import DocumentPreview from "./DocumentPreview";
import { fetchReportSnapshot } from "../api";
import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from "react";
import ExecutiveSummary from "./ExecutiveSummary";
import IssueList from "./IssueList";
import ContractProfile from "./ContractProfile";
import ClauseIndex from "./ClauseIndex";
import ChatTab from "./ChatTab";
import ReportInfo from "./ReportInfo";
import ReportActions from "./ReportActions";
import DiscussionPicker from "./DiscussionPicker";
import { contractName, formatDate, reportText } from "../lib/presentation";
import { legalExpiryItems } from "../lib/legalExpiry";
import { safeChatHref } from "../lib/chatPresentation";
import { riskKey, numberReportRisks, requiredCitations, isCompletenessSummary, normalizeRiskView, completenessNotes, countRiskProblems } from "../lib/riskDisplay";
import { reportDiscussion } from "../lib/collaboration";


export default function AnalysisResult({
  contractId,
  filename,
  analysis: initialAnalysis,
  risks: initialRisks,
  provider,
  activeTab,
  onTabChange,
  onGoList,
  onReanalyze,
  busyText,
  error,
  mainClassName,
  onResultChange,
  outlineTargets = [],
  onOutlineNavigate,
  versionTargets = [],
  historyTargets = [],
}) {
  const [snapshot, setSnapshot] = useState(null);
  const [preview, setPreview] = useState(null);
  const previewTrigger = useRef(null);
  const openPreview = (event, value) => {
    previewTrigger.current = event.currentTarget;
    setPreview({ ...value, id: crypto.randomUUID() });
  };
  const closePreview = () => {
    setPreview(null);
    requestAnimationFrame(() => previewTrigger.current?.isConnected && previewTrigger.current.focus());
  };
  const [discussions, setDiscussions] = useState({});
  const [pendingDiscussion, setPendingDiscussion] = useState(null);
  const [conversationId, setConversationId] = useState(() => localStorage.getItem(`conversation:${contractId}`) || "");
  const [versionError, setVersionError] = useState("");
  const [versionBusy, setVersionBusy] = useState(false);
  const analysis = snapshot?.analysis || initialAnalysis;
  const risks = snapshot?.risks || initialRisks;
  const discussion = discussions[conversationId] || null;
  const clearDiscussion = () => setDiscussions(items => ({ ...items, [conversationId]: null }));
  const reportKey = analysis.report_id || analysis;
  const [closed, setClosed] = useState({ reportKey, keys: new Set() });
  if (closed.reportKey !== reportKey) setClosed({ reportKey, keys: new Set() });
  const toggleItem = key => setClosed(current => {
    const keys = new Set(current.keys);
    if (keys.has(key)) keys.delete(key); else keys.add(key);
    return { reportKey, keys };
  });
  const [seed, setSeed] = useState(initialAnalysis.report_id);
  if (seed !== initialAnalysis.report_id) { setSeed(initialAnalysis.report_id); setSnapshot(null); }
  const selectConversation = useCallback((id) => { setConversationId(id); localStorage.setItem(`conversation:${contractId}`, id); }, [contractId]);
  const selectReport = async (reportId, itemId) => {
    setVersionBusy(true); setVersionError("");
    try {
      const report = await fetchReportSnapshot(contractId, reportId);
      setSnapshot(report); onTabChange?.("report"); setFilter("all");
      if (itemId) {
        const risk = report.risks.find((r) => r.item_id === itemId);
        if (risk) setOpenKey(riskKey(risk, 0));
        setClosed(current => ({ reportKey: report.report_id, keys: new Set(current.reportKey === report.report_id ? [...current.keys].filter(key => key !== itemId) : []) }));
        requestAnimationFrame(() => {
          const target = document.getElementById(`report-item-${itemId}`);
          for (let parent = target?.parentElement; parent; parent = parent.parentElement) if (parent.tagName === "DETAILS") parent.open = true;
          target?.scrollIntoView({ block: "center", behavior: "smooth" });
        });
      }
    } catch (err) { setVersionError(err.message); } finally { setVersionBusy(false); }
  };
  const discuss = item => setPendingDiscussion(reportDiscussion(item, analysis));
  const [openKey, setOpenKey] = useState(null);
  const [filter, setFilter] = useState("all");
  const expiryItems = legalExpiryItems(analysis.legal_alerts || []);

  const completenessRisks = useMemo(
    () => analysis.required_content?.length ? (risks || []).filter(isCompletenessSummary) : [],
    [analysis.required_content, risks],
  );
  const displayRisks = useMemo(() => (risks || []).filter(risk => !completenessRisks.includes(risk)), [risks, completenessRisks]);

  const listedRisks = useMemo(() => numberReportRisks(displayRisks), [displayRisks]);
  const actionable = useMemo(() => listedRisks.filter(r => ["critical", "warning"].includes(r.severity)), [listedRisks]);
  const optionalAdditions = listedRisks.filter(r => r.optionalAddition);
  const infoCount = listedRisks.filter(r => r.severity === "info").length;

  const criticalCount = actionable.filter((r) => r.severity === "critical").length;
  const warningCount = actionable.filter((r) => r.severity === "warning").length;
  const clauseCount = analysis.clauses?.length || 0;
  // Clauses the judge could not assess are neither "ổn" nor flagged: count them apart.
  const uncheckedCount = analysis.coverage?.chua_kiem || 0;
  const requiredAttention = (analysis.required_content || []).filter(
    (item) => !["co", "khong_ap_dung"].includes(item.status || item.trang_thai),
  );

  const completenessCitations = [...new Map(completenessRisks.flatMap(risk => normalizeRiskView(risk).citations).map(cite => [JSON.stringify(cite), cite])).values()];

  const clausesByNumber = useMemo(() => {
    const map = new Map();
    for (const c of analysis.clauses || []) {
      map.set(String(c.clause_number), {
        summary: c.summary,
        title: c.title,
        text: c.summary,
      });
    }
    return map;
  }, [analysis.clauses]);

  useEffect(() => {
    if (!openKey) return;
    const el = document.getElementById(`report-item-${openKey}`) || document.getElementById(`issue-${openKey}`);
    if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [openKey, activeTab]);

  const openIssue = (key) => {
    onTabChange?.("report");
    setFilter("all");
    setOpenKey(key);
    setClosed(current => ({ reportKey, keys: new Set([...current.keys].filter(value => value !== key)) }));
    requestAnimationFrame(() => (document.getElementById(`report-item-${key}`) || document.getElementById(`issue-${key}`))?.scrollIntoView({ behavior: "smooth", block: "start" }));
  };

  const showFiltered = (severity) => {
    if (severity === "required") {
      setFilter("all");
      requestAnimationFrame(() => document.getElementById("required-content")?.scrollIntoView({ behavior: "smooth", block: "start" }));
      return;
    }
    setFilter(severity);
    setOpenKey(null);
    document.getElementById("issues")?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  return (
    <div className={`preview-workspace ${mainClassName}`}>
    <main className={`report-shell preview-primary ${activeTab === "chat" ? "h-dvh !min-h-0 !pb-0 flex flex-col overflow-hidden" : ""}`}>
      <header className="sticky top-11 md:top-0 z-30 shrink-0 bg-paper-raised/95 backdrop-blur-sm border-b border-rule">
        <div className="report-toolbar w-full page-pad !py-2">
          <div className="report-toolbar-identity">
          <button
            type="button"
            onClick={onGoList}
            aria-label="Quay lại danh sách hợp đồng"
            title="Danh sách hợp đồng"
            className="workspace-action is-ghost is-icon report-back"
          >
            <span className="material-symbols-outlined" aria-hidden="true">arrow_back</span>
          </button>
          <div className="report-toolbar-document">
            <p className="report-toolbar-caption">Hợp đồng</p>
            <p className="report-toolbar-name" title={filename}>{contractName(filename)}</p>
          </div>
          </div>
          <div className="report-toolbar-controls">
          <button type="button" className="workspace-action is-ghost report-view-action" aria-label="Xem hợp đồng" title="Xem hợp đồng" aria-expanded={preview?.kind === 'contract'} aria-controls="document-preview" onClick={event => preview?.kind === 'contract' ? closePreview() : openPreview(event, { kind: 'contract' })}><span className="material-symbols-outlined" aria-hidden="true">description</span><span className="report-view-label">Xem hợp đồng</span></button>
          <ReportActions reportId={analysis.report_id} contractId={contractId} filename={filename} hasRevisions={(risks || []).some(risk => Boolean(risk.revised_clause))} onReanalyze={onReanalyze} disabled={Boolean(busyText) || versionBusy} />
          </div>
        </div>
        {busyText && (
          <p role="status" className="px-4 md:px-6 lg:px-8 py-2 text-ui font-medium text-quiet bg-quiet-soft border-t border-rule flex items-center gap-2">
            <span className="w-2 h-2 rounded-full bg-quiet animate-pulse" />
            {busyText}
          </p>
        )}
        {error && (
          <p role="alert" className="px-4 md:px-6 lg:px-8 py-2 text-ui font-medium text-stamp bg-stamp-soft border-t border-rule">
            {error}
          </p>
        )}
        {versionError && <p role="alert" className="px-4 py-2 text-body text-stamp">{versionError}</p>}
      </header>

      <div className={`page-pad w-full ${activeTab === "chat" ? "flex flex-1 min-h-0 flex-col !p-0" : "report-content mx-auto max-w-[74rem]"}`}>
        {activeTab === "report" && (
          <Fragment key={analysis.report_id}>
            {outlineTargets.map((target, index) => createPortal(<ClauseIndex
              onNavigate={onOutlineNavigate}
              risks={actionable}
              onOpenIssueKey={openIssue}
            />, target, `outline-${index}`))}
            <ExecutiveSummary
              onFilter={showFiltered}
              criticalCount={criticalCount}
              problemCount={countRiskProblems(actionable)}
              warningCount={warningCount}
              infoCount={infoCount}
              requiredCount={requiredAttention.length}
              uncheckedCount={uncheckedCount}
              clauseCount={clauseCount}
            />
            <ReportVersions selectorTargets={versionTargets} contractId={contractId} reportId={analysis.report_id} onSelect={selectReport} disabled={Boolean(busyText) || versionBusy} onOpenConversation={(id) => { selectConversation(id); onTabChange?.("chat"); }} />
            {expiryItems.length > 0 && <p role="status" className="mb-4 rounded-lg border border-caution/30 bg-caution-soft px-3 py-2 text-body text-ink">
              <strong>Nguồn luật sắp thay đổi hiệu lực: </strong>
              {expiryItems.map((item, index) => <span key={`${item.label}|${item.ngay_thay_doi}`}>
                {index > 0 && "; "}
                {safeChatHref(item.source_url) ? <a href={safeChatHref(item.source_url)} target="_blank" rel="noopener noreferrer" className="underline text-quiet">{item.label}</a> : item.label}
                {` — ${formatDate(item.ngay_thay_doi)} (còn ${item.so_ngay} ngày)`}
              </span>)}.
            </p>}
            <IssueList
              filter={filter}
              onFilterChange={setFilter}
              requiredCount={requiredAttention.length}
              onRequiredClick={() => showFiltered("required")}
              risks={listedRisks}
              closedKeys={closed.keys}
              onToggle={toggleItem}
              clausesByNumber={clausesByNumber}
              onDiscuss={discuss}
            />
            {analysis.required_content?.length > 0 && <section id="required-content" className="mb-section-gap scroll-mt-32" aria-labelledby="required-title">
              {completenessRisks.map(risk => <span key={risk.item_id || risk.title} id={risk.item_id ? `report-item-${risk.item_id}` : undefined} className="block scroll-mt-32" />)}
              <div className="flex items-center gap-1 mb-4">
                <h2 id="required-title" className="text-section font-semibold text-ink">{requiredAttention.length > 0 ? "Cần bổ sung hoặc xác minh" : "Thông tin bắt buộc"}</h2>
                <ReportInfo label="Phạm vi kiểm tra thông tin"><p>Đây là kiểm tra sự có mặt của thông tin. Đã ghi đủ không có nghĩa là nội dung đó phù hợp pháp luật.</p></ReportInfo>
              </div>
              {requiredAttention.length > 0 ? <div className="space-y-3">{requiredAttention.map((item, index) => <RequiredItem key={item.item_id || item.key} item={item} number={index + 1} open={!closed.keys.has(item.item_id || item.key)} onToggle={() => toggleItem(item.item_id || item.key)} citations={requiredCitations(item, completenessCitations)} onDiscuss={discuss} />)}</div> : <p className="text-body text-ok">{analysis.required_content?.length ? "Chưa phát hiện thông tin bắt buộc cần bổ sung hoặc xác minh." : "Báo cáo này chưa có checklist nội dung bắt buộc."}</p>}
              {completenessRisks.length > 0 && <CompletenessEvidence risks={completenessRisks} items={analysis.required_content || []} onDiscuss={discuss} />}
              {[["co", "Nội dung bắt buộc đã có"], ["khong_ap_dung", "Không áp dụng"]].map(([status, label]) => {
                const items = (analysis.required_content || []).filter(item => (item.status || item.trang_thai) === status);
                return items.length > 0 && <details open key={status} className="content-group mt-3">
                  <summary>{label}<span className="text-xs font-normal tabular-nums text-ink-faint">({items.length})</span></summary>
                  <div className="space-y-3 pb-3">{items.map((item, index) => <RequiredItem key={item.item_id || item.key} item={item} number={index + 1} open={!closed.keys.has(item.item_id || item.key)} onToggle={() => toggleItem(item.item_id || item.key)} citations={requiredCitations(item, completenessCitations)} onDiscuss={discuss} />)}</div>
                </details>;
              })}
            </section>}
              {optionalAdditions.length > 0 && ["all", "info"].includes(filter) && <section className="mb-section-gap" aria-labelledby="optional-title">
                <h2 id="optional-title" className="section-title mb-2">Góp ý bổ sung không bắt buộc</h2>
                <p className="mb-4 text-body leading-[1.6] text-ink-muted">Các đề xuất để làm rõ thỏa thuận; không phải kết luận thiếu thông tin bắt buộc.</p>
                <IssueList risks={optionalAdditions} closedKeys={closed.keys} onToggle={toggleItem} clausesByNumber={clausesByNumber} filter="all" onDiscuss={discuss} supplemental />
              </section>}

            <ContractProfile analysis={analysis} />
            <details open className="mb-section-gap rounded-xl border border-rule bg-paper-raised" id="contract-clauses">
              <summary className="min-h-11 cursor-pointer px-4 py-3 text-section font-semibold text-ink">Nội dung hợp đồng ({clauseCount} điều khoản)</summary>
              <div className="divide-y divide-rule border-t border-rule">
                {(analysis.clauses || []).map((clause, index) => <details open key={index} id={`contract-clause-${index}`} className="scroll-mt-32 px-4 py-2">
                  <summary className="min-h-11 cursor-pointer py-3 text-body font-semibold text-ink">Điều {clause.clause_number} · {clause.title || "Nội dung điều khoản"}</summary>
                  <p className="pb-4 text-body leading-[1.6] whitespace-pre-line break-words text-ink-muted">{reportText(clause.summary) || "Chưa có nội dung điều khoản trong kết quả trích xuất."}</p>
                </details>)}
              </div>
            </details>

          </Fragment>
        )}

        {activeTab === "chat" && <ChatTab onOpenImages={(event, images, index) => openPreview(event, { kind: "images", images, index })} historyTargets={historyTargets} onHistoryNavigate={onOutlineNavigate} key={contractId} contractId={contractId} provider={provider} versionId={initialAnalysis.version_id} discussion={discussion} onClearDiscussion={clearDiscussion} initialConversationId={conversationId} onConversationChange={selectConversation} onOpenReport={({ report_id, item_id }) => selectReport(report_id, item_id)} onApplied={(result) => { setSnapshot(null); onResultChange?.(result); }} />}
      </div>
      {pendingDiscussion && <DiscussionPicker contractId={contractId} discussion={pendingDiscussion} onClose={() => setPendingDiscussion(null)} onOpen={(id, context) => {
        setDiscussions(items => ({ ...items, [id]: context })); selectConversation(id); setPendingDiscussion(null); onTabChange?.("chat");
      }} />}
    </main>
    {preview && <DocumentPreview key={`${preview.id}:${analysis.report_id}`} contractId={contractId} reportId={analysis.report_id} filename={filename} images={preview.images} initialIndex={preview.index} onClose={closePreview} />}
    </div>
  );
}

function RequiredItem({ item, number, open, onToggle, citations = [], onDiscuss }) {
  const status = item.status || item.trang_thai;
  const needsAttention = !["co", "khong_ap_dung"].includes(status);
  const label = { co: "Đã có", thieu: "Còn thiếu", chua_day_du: "Chưa đầy đủ", khong_ap_dung: "Không áp dụng", can_xac_minh: "Cần xác minh" }[status] || "Cần đối chiếu";
  const missing = item.con_thieu || [];
  const found = item.da_co || [];
  const unverified = item.can_xac_minh || [];
  const note = item.note || item.ghi_chu;
  const title = reportText(item.label || item.noi_dung || item.title || item.key);
  const shortTitle = title.split(" (")[0];
  return <article id={item.item_id ? `report-item-${item.item_id}` : undefined} className="review-item checklist-item min-w-0 scroll-mt-32 md:scroll-mt-24 overflow-hidden">
    <button type="button" onClick={onToggle} aria-expanded={open} className="report-item-trigger">
      <div className="min-w-0 flex-1">
        <div className="mb-1.5 flex flex-wrap items-center gap-x-2.5 gap-y-1.5">
          <span className={`report-item-badge ${needsAttention ? "bg-quiet-soft text-quiet" : "bg-ok-soft text-ok"}`}>
            <span className="material-symbols-outlined !text-[0.9375rem]" aria-hidden="true">{needsAttention ? "fact_check" : "task_alt"}</span>
            {label} · {number}
          </span>
        </div>
        <h3 className="text-body font-semibold leading-snug text-ink break-words">{shortTitle}</h3>
      </div>
      <span className="material-symbols-outlined shrink-0 mt-1 text-ink-faint" aria-hidden="true">{open ? "expand_less" : "expand_more"}</span><span className="sr-only">{open ? "Đóng nhận xét" : "Mở nhận xét"}</span>
    </button>
    {open && <div className="review-item-body">
    {needsAttention && <div className="px-4 pb-4 sm:px-5 space-y-3 text-base leading-[1.6]">
      {missing.length > 0 && <div>
        <ul className="mt-1 list-disc space-y-1 pl-5 text-ink">{missing.map((text, index) => <li key={index}>{reportText(text)}</li>)}</ul>
      </div>}
      {unverified.length > 0 && <div>
        <p className="font-semibold text-ink">Cần đối chiếu bản gốc</p>
        <ul className="mt-1 list-disc space-y-1 pl-5 text-ink">{unverified.map((text, index) => <li key={index}>{reportText(text)}</li>)}</ul>
      </div>}
      {needsAttention && !missing.length && !unverified.length && note && <p className="text-ink-muted leading-[1.6]">{reportText(note)}</p>}
      {needsAttention && !missing.length && !unverified.length && !note && <p className="text-ink-muted">Kết quả này chưa chỉ rõ phần thông tin cần bổ sung. Cần đối chiếu mục trên với hợp đồng gốc.</p>}
    </div>}
    <details open className="content-detail border-t border-rule px-4 py-3 sm:px-5">
    <summary>Căn cứ & thông tin đã ghi nhận</summary>
    <div className="grid grid-cols-1 items-start gap-4 xl:grid-cols-2">
      <div className="contract-excerpt min-w-0">
        <h4 className="mb-3 text-body font-semibold text-ink-muted">Trong hợp đồng</h4>
        <div className="space-y-2 text-body leading-[1.6] text-ink-muted">
        {shortTitle !== title && <p>{title}</p>}
        {found.length > 0 && <p><span className="font-medium">Đã ghi nhận: </span>{found.map(text => reportText(text)).join("; ")}.</p>}
        {note && !(needsAttention && !missing.length && !unverified.length) && <p>{reportText(note)}</p>}
        {!found.length && (!note || (needsAttention && !missing.length && !unverified.length)) && <p>Chưa có thông tin đã ghi nhận cho mục này trong báo cáo.</p>}
        </div>
      </div>
      <div className="min-w-0 space-y-3">
        <h4 className="text-body font-semibold text-quiet">Căn cứ pháp luật</h4>
        {citations.map((cite, index) => <CiteBlock key={index} cite={cite} defaultExpanded />)}
        {!citations.length && <p className="text-body text-ink-muted">{item.can_cu ? `Vị trí đối chiếu: ${reportText(item.can_cu)}. ` : ""}Chưa có trích đoạn nguồn tương ứng trong báo cáo này.</p>}
      </div>
    </div>
    </details>
    <footer className="border-t border-rule px-4 py-3 sm:px-5">
      <button type="button" className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-quiet-soft px-3 py-2 text-sm font-semibold text-quiet hover:bg-quiet-soft/70 transition-colors" title="Trao đổi về mục này" onClick={() => onDiscuss(item)}>
        <span className="material-symbols-outlined button-icon" aria-hidden="true">chat</span>
        <span className="action-label">{needsAttention ? "Trao đổi cách bổ sung" : "Trao đổi về mục này"}</span>
      </button>
    </footer>
    </div>}
  </article>;
}

function CompletenessEvidence({ risks, items, onDiscuss }) {
  const { impact, actions } = completenessNotes(risks, items);
  if (!impact.length && !actions.length) return null;
  return <details open className="content-group mt-3" aria-label="Hướng xử lý chung cho thông tin bắt buộc">
    <summary>Hướng xử lý chung</summary>
    <div className="content-group-body space-y-3">
      {actions.length > 0 && <ul className="max-w-prose list-disc pl-5 space-y-2 text-body leading-[1.6] text-ink">{actions.map(item => <li key={item}>{reportText(item)}</li>)}</ul>}
      {impact.length > 0 && <details open className="content-detail"><summary>Hậu quả nếu chưa bổ sung đầy đủ</summary><ul className="max-w-prose list-disc pl-5 space-y-2 text-body leading-[1.6] text-ink-muted">{impact.map(item => <li key={item}>{reportText(item)}</li>)}</ul></details>}
    </div>
    <footer className="pb-3 pl-6">
      <button type="button" className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-quiet-soft px-3 py-2 text-sm font-semibold text-quiet hover:bg-quiet-soft/70" onClick={() => onDiscuss(risks[0])}><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Trao đổi về các thông tin cần bổ sung">chat</span><span className="action-label">Trao đổi về thông tin cần bổ sung</span></button>
    </footer>
  </details>;
}
