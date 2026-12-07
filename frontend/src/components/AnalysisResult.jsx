import { createPortal } from "react-dom";
import CiteBlock from "./CiteBlock";
import ProvisionGraph from "./ProvisionGraph";
import ReportVersions from "./ReportVersions";
import { fetchReportSnapshot } from "../api";
import { useCallback, useEffect, useMemo, useState } from "react";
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
import { riskKey, numberReportRisks, requiredCitations, isCompletenessSummary, normalizeRiskView } from "../lib/riskDisplay";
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
    <main className={`${mainClassName} ${activeTab === "chat" ? "h-dvh !min-h-0 !pb-0 flex flex-col overflow-hidden" : ""}`}>
      <header className="sticky top-11 md:top-0 z-30 shrink-0 bg-paper-raised/95 backdrop-blur-sm border-b border-rule">
        <div className="w-full page-pad !py-0 h-14 flex items-center gap-2.5">
          <button
            type="button"
            onClick={onGoList}
            aria-label="Quay lại danh sách hợp đồng"
            className="inline-flex items-center gap-1 text-[0.875rem] font-medium text-ink-muted hover:text-quiet transition-colors shrink-0"
          >
            <span className="material-symbols-outlined">arrow_back</span>
            <span className="hidden sm:inline">Hợp đồng</span>
          </button>
          <span className="text-rule-strong hidden sm:inline shrink-0">/</span>
          <span className="text-[1rem] font-semibold text-ink truncate min-w-0" title={filename}>
            {contractName(filename)}
          </span>
          <ReportActions reportId={analysis.report_id} contractId={contractId} filename={filename} onReanalyze={onReanalyze} disabled={Boolean(busyText) || versionBusy} />
        </div>
        {busyText && (
          <p role="status" className="px-4 md:px-6 lg:px-8 py-2 text-[0.8125rem] font-medium text-quiet bg-quiet-soft border-t border-rule flex items-center gap-2">
            <span className="w-2 h-2 rounded-full bg-quiet animate-pulse" />
            {busyText}
          </p>
        )}
        {error && (
          <p role="alert" className="px-4 md:px-6 lg:px-8 py-2 text-[0.8125rem] font-medium text-stamp bg-stamp-soft border-t border-rule">
            {error}
          </p>
        )}
        {versionError && <p role="alert" className="px-4 py-2 text-sm text-stamp">{versionError}</p>}
      </header>

      <div className={`page-pad w-full ${activeTab === "chat" ? "flex flex-1 min-h-0 flex-col !p-2 md:!p-4" : ""}`}>
        {activeTab === "report" && (
          <>
            {outlineTargets.map((target, index) => createPortal(<ClauseIndex
              onNavigate={onOutlineNavigate}
              risks={actionable}
              onOpenIssueKey={openIssue}
            />, target, `outline-${index}`))}
            <ReportVersions selectorTargets={versionTargets} contractId={contractId} reportId={analysis.report_id} onSelect={selectReport} disabled={Boolean(busyText) || versionBusy} onOpenConversation={(id) => { selectConversation(id); onTabChange?.("chat"); }} />
            <ExecutiveSummary
              onFilter={showFiltered}
              criticalCount={criticalCount}
              warningCount={warningCount}
              infoCount={infoCount}
              requiredCount={requiredAttention.length}
              uncheckedCount={uncheckedCount}
              clauseCount={clauseCount}
            />
            {expiryItems.length > 0 && <p role="status" className="mb-4 rounded-lg border border-caution/30 bg-caution-soft px-3 py-2 text-sm text-ink">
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
              risks={listedRisks}
              closedKeys={closed.keys}
              onToggle={toggleItem}
              clausesByNumber={clausesByNumber}
              onDiscuss={discuss}
            />
            {(analysis.required_content?.length > 0 || optionalAdditions.length > 0) && <section id="required-content" className="card p-4 sm:p-5 mb-section-gap scroll-mt-32" aria-labelledby="required-title">
              {completenessRisks.map(risk => <span key={risk.item_id || risk.title} id={risk.item_id ? `report-item-${risk.item_id}` : undefined} className="block scroll-mt-32" />)}
              <p className="meta-text text-quiet mb-1">NỘI DUNG BỔ SUNG</p>
              <div className="flex items-center gap-1 mb-4">
                <h2 id="required-title" className="section-title">Bắt buộc</h2>
                <ReportInfo label="Phạm vi kiểm tra thông tin"><p>Đây là kiểm tra sự có mặt của thông tin. Đã ghi đủ không có nghĩa là nội dung đó phù hợp pháp luật.</p></ReportInfo>
              </div>
              {requiredAttention.length > 0 ? <div className="space-y-3">{requiredAttention.map((item, index) => <RequiredItem key={item.item_id || item.key} item={item} number={index + 1} open={!closed.keys.has(item.item_id || item.key)} onToggle={() => toggleItem(item.item_id || item.key)} citations={requiredCitations(item, completenessCitations)} onDiscuss={discuss} />)}</div> : <p className="text-sm text-ok">{analysis.required_content?.length ? "Chưa phát hiện thông tin bắt buộc cần bổ sung hoặc xác minh." : "Báo cáo này chưa có checklist nội dung bắt buộc."}</p>}
              {[["co", "NỘI DUNG BẮT BUỘC ĐÃ CÓ"], ["khong_ap_dung", "Không áp dụng"]].map(([status, label]) => {
                const items = (analysis.required_content || []).filter(item => (item.status || item.trang_thai) === status);
                return items.length > 0 && <details key={status} open className="mt-4 border-t border-rule pt-3">
                  <summary className="cursor-pointer text-sm font-medium text-quiet min-h-11 py-3">{label} ({items.length})</summary>
                  <div className="space-y-3">{items.map((item, index) => <RequiredItem key={item.item_id || item.key} item={item} number={index + 1} open={!closed.keys.has(item.item_id || item.key)} onToggle={() => toggleItem(item.item_id || item.key)} citations={requiredCitations(item, completenessCitations)} onDiscuss={discuss} />)}</div>
                </details>;
              })}
              {completenessRisks.length > 0 && <CompletenessEvidence risks={completenessRisks} onDiscuss={discuss} />}
              {optionalAdditions.length > 0 && ["all", "info"].includes(filter) && <div className="mt-6 border-t border-rule pt-5">
                <h3 className="section-title mb-3">Cần bổ sung (không bắt buộc)</h3>
                <IssueList risks={optionalAdditions} closedKeys={closed.keys} onToggle={toggleItem} clausesByNumber={clausesByNumber} filter="all" onDiscuss={discuss} supplemental />
              </div>}
            </section>}

            <ContractProfile analysis={analysis} defaultOpen={false} />
            <details className="mb-section-gap rounded-xl border border-rule bg-paper-raised" id="contract-clauses">
              <summary className="min-h-11 cursor-pointer px-4 py-3 text-sm font-semibold text-ink">Nội dung hợp đồng ({clauseCount} điều khoản)</summary>
              <div className="divide-y divide-rule border-t border-rule">
                {(analysis.clauses || []).map((clause, index) => <details key={index} id={`contract-clause-${index}`} className="scroll-mt-32 px-4 py-2">
                  <summary className="min-h-11 cursor-pointer py-3 text-sm font-semibold text-ink">Điều {clause.clause_number} · {clause.title || "Nội dung điều khoản"}</summary>
                  <p className="pb-4 text-sm leading-relaxed whitespace-pre-line break-words text-ink-muted">{reportText(clause.summary) || "Chưa có nội dung điều khoản trong kết quả trích xuất."}</p>
                </details>)}
              </div>
            </details>

          </>
        )}

        {activeTab === "chat" && <ChatTab historyTargets={historyTargets} onHistoryNavigate={onOutlineNavigate} key={contractId} contractId={contractId} provider={provider} versionId={initialAnalysis.version_id} discussion={discussion} onClearDiscussion={clearDiscussion} initialConversationId={conversationId} onConversationChange={selectConversation} onOpenReport={({ report_id, item_id }) => selectReport(report_id, item_id)} onApplied={(result) => { setSnapshot(null); onResultChange?.(result); }} />}
      </div>
      {pendingDiscussion && <DiscussionPicker contractId={contractId} discussion={pendingDiscussion} onClose={() => setPendingDiscussion(null)} onOpen={(id, context) => {
        setDiscussions(items => ({ ...items, [id]: context })); selectConversation(id); setPendingDiscussion(null); onTabChange?.("chat");
      }} />}
    </main>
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
  return <article id={item.item_id ? `report-item-${item.item_id}` : undefined} className={`min-w-0 rounded-lg border p-4 scroll-mt-32 ${needsAttention ? "border-caution/25 bg-caution-soft/20" : "border-rule bg-paper/40"}`}>
    <button type="button" onClick={onToggle} aria-expanded={open} className="flex min-h-11 w-full items-start gap-3 text-left">
      <span className="min-w-0 flex-1">
        <span className="mb-2 inline-block rounded bg-paper px-2 py-0.5 text-xs font-semibold text-quiet">{needsAttention ? "Thông tin đối chiếu" : label} · {number}</span>
        <span className="block text-base font-semibold text-ink break-words">{reportText(item.label || item.noi_dung || item.title || item.key)}</span>
      </span>
      <span className="material-symbols-outlined shrink-0 text-ink-faint" aria-hidden="true">{open ? "expand_less" : "expand_more"}</span><span className="sr-only">{open ? "Thu gọn nhận xét" : "Mở nhận xét"}</span>
    </button>
    {open && <div className="mt-4 grid items-start gap-5 xl:grid-cols-2">
    <div className="min-w-0 space-y-3 text-sm">
      <p className="font-semibold text-ink">{needsAttention ? "Nội dung bổ sung" : "Nội dung đã đối chiếu"}</p>
      <p className="text-caution">{label}</p>
      {missing.length > 0 && <div>
        <ul className="mt-1 list-disc space-y-1 pl-5 text-ink">{missing.map((text, index) => <li key={index}>{reportText(text)}</li>)}</ul>
      </div>}
      {unverified.length > 0 && <div>
        <p className="font-medium text-caution">Cần đối chiếu bản gốc</p>
        <ul className="mt-1 list-disc space-y-1 pl-5 text-ink">{unverified.map((text, index) => <li key={index}>{reportText(text)}</li>)}</ul>
      </div>}
      {found.length > 0 && <p className="text-ink-muted"><span className="font-medium">Đã ghi nhận: </span>{found.map(text => reportText(text)).join("; ")}.</p>}
      {note && <p className="text-ink-muted leading-relaxed">{reportText(note)}</p>}
      {needsAttention && !missing.length && !unverified.length && !note && <p className="text-ink-muted">Kết quả này chưa chỉ rõ phần thông tin cần bổ sung. Cần đối chiếu mục trên với hợp đồng gốc.</p>}
      <button type="button" className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-rule bg-paper-raised px-3 text-sm font-medium text-quiet hover:border-quiet/40" title="Trao đổi về mục này" onClick={() => onDiscuss(item)}>
        <span className="material-symbols-outlined !text-base" aria-hidden="true">chat_bubble_outline</span>
        <span className="sr-only">{needsAttention ? "Trao đổi cách bổ sung" : "Trao đổi về mục này"}</span>
      </button>
    </div>
    <div className="min-w-0 space-y-3">
      <h4 className="text-sm font-semibold text-quiet">Đối chiếu với văn bản pháp luật</h4>
      {item.can_cu && <p className="text-sm text-ink-muted">Vị trí đối chiếu: {reportText(item.can_cu)}</p>}
      {citations.map((cite, index) => <CiteBlock key={index} cite={cite} defaultExpanded />)}
      {!citations.length && <p className="text-sm text-ink-muted">Chưa có trích đoạn nguồn tương ứng trong báo cáo này.</p>}
    </div>
    </div>}
  </article>;
}

function CompletenessEvidence({ risks, onDiscuss }) {
  const views = risks.map(risk => normalizeRiskView(risk));
  const citations = [...new Map(views.flatMap(view => view.citations).map(cite => [JSON.stringify(cite), cite])).values()];
  const paths = [...new Set(citations.map(cite => cite.evidencePath).filter(Boolean))].slice(0, 12);
  const impact = [...new Set(views.flatMap(view => view.impact))];
  const actions = [...new Set(views.flatMap(view => view.actions))];
  return <details open className="mt-4 border-t border-rule pt-3">
    <summary className="cursor-pointer min-h-11 py-3 text-base font-semibold text-quiet">Đối chiếu, hậu quả và đề xuất bổ sung</summary>
    <div className="space-y-5 pt-2">
      {citations.length > 0 && <div><h3 className="mb-3 text-base font-semibold">Đối chiếu pháp luật</h3><div className="space-y-2">{citations.map((cite, index) => <CiteBlock key={index} cite={cite} defaultExpanded />)}</div></div>}
      {paths.length > 0 && <details><summary className="min-h-11 cursor-pointer py-3 text-base font-medium text-quiet">Graph · Quan hệ giữa các căn cứ pháp luật</summary><ProvisionGraph paths={paths} /></details>}
      {impact.length > 0 && <div><h3 className="mb-2 text-base font-semibold">Hậu quả nếu không sửa</h3><ul className="list-disc pl-5 space-y-2 text-base text-ink-muted">{impact.map(item => <li key={item}>{reportText(item)}</li>)}</ul></div>}
      {actions.length > 0 && <div><h3 className="mb-2 text-base font-semibold">Đề xuất</h3><ul className="list-disc pl-5 space-y-2 text-base text-ink-muted">{actions.map(item => <li key={item}>{reportText(item)}</li>)}</ul></div>}
      <button type="button" className="min-h-11 text-base font-medium text-quiet underline" onClick={() => onDiscuss(risks[0])}><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Trao đổi về các thông tin cần bổ sung">chat</span><span className="sr-only">Trao đổi về các thông tin cần bổ sung</span></button>
    </div>
  </details>;
}
