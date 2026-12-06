import CiteBlock from "./CiteBlock";
import ProvisionGraph from "./ProvisionGraph";
import ReportVersions from "./ReportVersions";
import { fetchReportSnapshot } from "../api";
import { useEffect, useMemo, useState } from "react";
import ExecutiveSummary from "./ExecutiveSummary";
import IssueList from "./IssueList";
import ContractProfile from "./ContractProfile";
import ClauseIndex from "./ClauseIndex";
import ChatTab from "./ChatTab";
import AiDisclaimer from "./AiDisclaimer";
import ReportActions from "./ReportActions";
import { contractName, formatDate, reportText } from "../lib/presentation";
import { legalExpiryItems } from "../lib/legalExpiry";
import { safeChatHref } from "../lib/chatPresentation";
import { riskKey, sortRisks, dedupeRisks, isCompletenessSummary, normalizeRiskView } from "../lib/riskDisplay";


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
}) {
  const [snapshot, setSnapshot] = useState(null);
  const [discussion, setDiscussion] = useState(null);
  const [conversationId, setConversationId] = useState(() => localStorage.getItem(`conversation:${contractId}`) || "");
  const [versionError, setVersionError] = useState("");
  const [versionBusy, setVersionBusy] = useState(false);
  const analysis = snapshot?.analysis || initialAnalysis;
  const risks = snapshot?.risks || initialRisks;
  const [seed, setSeed] = useState(initialAnalysis.report_id);
  if (seed !== initialAnalysis.report_id) { setSeed(initialAnalysis.report_id); setSnapshot(null); }
  const selectConversation = (id) => { setConversationId(id); localStorage.setItem(`conversation:${contractId}`, id); };
  const selectReport = async (reportId, itemId) => {
    setVersionBusy(true); setVersionError("");
    try {
      const report = await fetchReportSnapshot(contractId, reportId);
      setSnapshot(report); onTabChange?.("report"); setFilter("all");
      if (itemId) {
        const risk = report.risks.find((r) => r.item_id === itemId);
        if (risk) setOpenKey(riskKey(risk, 0));
        requestAnimationFrame(() => document.getElementById(`report-item-${itemId}`)?.scrollIntoView({ block: "center", behavior: "smooth" }));
      }
    } catch (err) { setVersionError(err.message); } finally { setVersionBusy(false); }
  };
  const discuss = (item) => {
    setDiscussion({ report_id: analysis.report_id, version_id: analysis.version_id, item_id: item.item_id, title: item.title || item.label || item.noi_dung || item.clause_ref || "Nội dung bắt buộc", prompt: `Tôi muốn thảo luận và tìm phương án sửa cho ${item.clause_ref || item.label || item.noi_dung || item.title || "mục này"}.\n${item.issue || item.note || item.ghi_chu || ""}${item.revised_clause ? `\nGợi ý hiện tại: ${item.revised_clause}` : ""}` });
    onTabChange?.("chat");
  };
  const [openKey, setOpenKey] = useState(null);
  const [filter, setFilter] = useState("all");
  const expiryItems = legalExpiryItems(analysis.legal_alerts || []);

  const completenessRisks = useMemo(
    () => analysis.required_content?.length ? (risks || []).filter(isCompletenessSummary) : [],
    [analysis.required_content, risks],
  );
  const displayRisks = useMemo(() => (risks || []).filter(risk => !completenessRisks.includes(risk)), [risks, completenessRisks]);

  const actionable = useMemo(
    () =>
      dedupeRisks(
        sortRisks(displayRisks.filter((r) => r.clause_ref !== "Văn bản pháp luật áp dụng" && (r.severity === "critical" || r.severity === "warning"))),
      ),
    [displayRisks],
  );

  const criticalCount = actionable.filter((r) => r.severity === "critical").length;
  const warningCount = actionable.filter((r) => r.severity === "warning").length;
  const clauseCount = analysis.clauses?.length || 0;
  // Clauses the judge could not assess are neither "ổn" nor flagged: count them apart.
  const uncheckedCount = analysis.coverage?.chua_kiem || 0;
  const requiredAttention = (analysis.required_content || []).filter(
    (item) => !["co", "khong_ap_dung"].includes(item.status || item.trang_thai),
  );

  const keyedRisks = useMemo(
    () => actionable.map((r, idx) => ({ ...r, key: riskKey(r, idx) })),
    [actionable],
  );

  // "info" = drafting advice / unconfirmed keyword hits: listed under "Góp ý", not counted as risks.
  const listedRisks = useMemo(
    () => [
      ...keyedRisks,
      ...dedupeRisks(displayRisks.filter((r) => r.severity === "info" && r.clause_ref !== "Văn bản pháp luật áp dụng")).map((r, idx) => ({
        ...r,
        key: riskKey(r, keyedRisks.length + idx),
      })),
    ],
    [keyedRisks, displayRisks],
  );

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

  const risksByClause = useMemo(() => {
    const map = new Map();
    for (const r of keyedRisks) {
      const num = String(r.clause_ref || "").replace(/\D/g, "");
      if (!num) continue;
      const list = map.get(num) || [];
      list.push(r);
      map.set(num, list);
    }
    return map;
  }, [keyedRisks]);

  useEffect(() => {
    if (!openKey) return;
    const el = document.getElementById(`report-item-${openKey}`) || document.getElementById(`issue-${openKey}`);
    if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [openKey, activeTab]);

  const openIssue = (key) => {
    onTabChange?.("report");
    setFilter("all");
    setOpenKey(key);
  };

  const showFiltered = (severity) => {
    setFilter(severity);
    setOpenKey(null);
    document.getElementById("issues")?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  return (
    <main className={`${mainClassName} ${activeTab === "chat" ? "h-dvh !min-h-0 !pb-0 flex flex-col overflow-hidden" : ""}`}>
      <header className="sticky top-11 md:top-0 z-30 shrink-0 bg-paper-raised/95 backdrop-blur-sm border-b border-rule">
        <div className={`${activeTab === "chat" ? "" : "max-w-content mx-auto"} w-full page-pad !py-0 h-14 flex items-center gap-2.5`}>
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

      <div className={`page-pad mx-auto w-full ${activeTab === "chat" ? "flex flex-1 min-h-0 flex-col !p-2 md:!p-4" : "max-w-content"}`}>
        {activeTab === "report" && (
          <>
            <ExecutiveSummary
              onFilter={showFiltered}
              criticalCount={criticalCount}
              warningCount={warningCount}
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
              openKey={openKey}
              onOpenKeyChange={setOpenKey}
              clausesByNumber={clausesByNumber}
              onDiscuss={discuss}
            />
            {analysis.required_content?.length > 0 && <section id="required-content" className="card p-4 sm:p-5 mb-section-gap scroll-mt-32" aria-labelledby="required-title">
              {completenessRisks.map(risk => <span key={risk.item_id || risk.title} id={risk.item_id ? `report-item-${risk.item_id}` : undefined} className="block scroll-mt-32" />)}
              <p className="meta-text text-quiet mb-1">Kiểm tra thông tin còn thiếu</p>
              <h2 id="required-title" className="section-title">Hợp đồng đã ghi đủ những gì cần có chưa?</h2>
              <p className="text-sm text-ink-muted mt-2 mb-4">Đây là kiểm tra sự có mặt của thông tin. Đã ghi đủ không có nghĩa là nội dung đó phù hợp pháp luật.</p>
              {requiredAttention.length > 0 ? <div className="divide-y divide-rule">{requiredAttention.map((item) => <RequiredItem key={item.item_id || item.key} item={item} onDiscuss={discuss} />)}</div> : <p className="text-sm text-ok">Chưa phát hiện thông tin bắt buộc cần bổ sung hoặc xác minh.</p>}
              {analysis.required_content.length > requiredAttention.length && <details className="mt-4 border-t border-rule pt-3">
                <summary className="cursor-pointer text-sm font-medium text-quiet min-h-11 py-3">Xem {analysis.required_content.length - requiredAttention.length} mục đã có hoặc không áp dụng</summary>
                <div className="divide-y divide-rule">{analysis.required_content.filter((item) => ["co", "khong_ap_dung"].includes(item.status || item.trang_thai)).map((item) => <RequiredItem key={item.item_id || item.key} item={item} onDiscuss={discuss} />)}</div>
              </details>}
              {completenessRisks.length > 0 && <CompletenessEvidence risks={completenessRisks} onDiscuss={discuss} />}
            </section>}
            <div className="mb-3 mt-8">
              <h2 className="section-title">Thông tin để tra cứu thêm</h2>
              <p className="text-sm text-ink-muted mt-1">Mở khi cần xem bối cảnh hợp đồng, từng điều khoản hoặc so sánh các lần phân tích.</p>
            </div>
            <ContractProfile analysis={analysis} defaultOpen={false} />
            <ClauseIndex
              clauses={analysis.clauses || []}
              risksByClause={risksByClause}
              onOpenIssueKey={openIssue}
              defaultOpen={false}
            />
            <ReportVersions contractId={contractId} reportId={analysis.report_id} onSelect={selectReport} disabled={Boolean(busyText) || versionBusy} onOpenConversation={(id) => { selectConversation(id); setDiscussion(null); onTabChange?.("chat"); }} />
            <AiDisclaimer className="mt-4" />
          </>
        )}

        {activeTab === "chat" && <ChatTab key={contractId} contractId={contractId} provider={provider} versionId={initialAnalysis.version_id} discussion={discussion} onClearDiscussion={() => setDiscussion(null)} initialConversationId={conversationId} onConversationChange={selectConversation} onOpenReport={({ report_id, item_id }) => selectReport(report_id, item_id)} onApplied={(result) => { setSnapshot(null); onResultChange?.(result); }} />}
      </div>
    </main>
  );
}

function RequiredItem({ item, onDiscuss }) {
  const status = item.status || item.trang_thai;
  const label = { co: "Đã có", thieu: "Còn thiếu", chua_day_du: "Chưa đầy đủ", khong_ap_dung: "Không áp dụng", can_xac_minh: "Cần xác minh" }[status] || "Cần đối chiếu";
  return <div id={`report-item-${item.item_id}`} className="py-3 flex flex-col sm:flex-row gap-2 sm:items-start sm:justify-between scroll-mt-32">
    <div className="min-w-0">
      <span className={`text-xs font-semibold ${["co", "khong_ap_dung"].includes(status) ? "text-ink-muted" : "text-caution"}`}>{label}</span>
      <h3 className="text-sm font-semibold mt-1">{reportText(item.label || item.noi_dung || item.title || item.key)}</h3>
      {(item.note || item.ghi_chu) && <details className="mt-1">
        <summary className="cursor-pointer text-sm text-quiet py-3">Xem ghi chú đối chiếu</summary>
        <p className="text-sm text-ink-muted leading-relaxed">{reportText(item.note || item.ghi_chu)}</p>
      </details>}
    </div>
    <button type="button" className="text-sm text-quiet underline min-h-11 shrink-0 text-left" onClick={() => onDiscuss(item)}>Trao đổi về mục này</button>
  </div>;
}

function CompletenessEvidence({ risks, onDiscuss }) {
  const views = risks.map(risk => normalizeRiskView(risk));
  const citations = [...new Map(views.flatMap(view => view.citations).map(cite => [JSON.stringify(cite), cite])).values()];
  const paths = [...new Set(citations.map(cite => cite.evidencePath).filter(Boolean))].slice(0, 12);
  const impact = [...new Set(views.flatMap(view => view.impact))];
  const actions = [...new Set(views.flatMap(view => view.actions))];
  return <details className="mt-4 border-t border-rule pt-3">
    <summary className="cursor-pointer min-h-11 py-3 text-base font-semibold text-quiet">Căn cứ, hậu quả và đề xuất bổ sung</summary>
    <div className="space-y-5 pt-2">
      {citations.length > 0 && <div><h3 className="mb-3 text-base font-semibold">Căn cứ pháp luật</h3><div className="space-y-2">{citations.map((cite, index) => <CiteBlock key={index} cite={cite} />)}</div></div>}
      {paths.length > 0 && <details><summary className="min-h-11 cursor-pointer py-3 text-base font-medium text-quiet">Graph · Quan hệ giữa các căn cứ pháp luật</summary><ProvisionGraph paths={paths} /></details>}
      {impact.length > 0 && <div><h3 className="mb-2 text-base font-semibold">Hậu quả nếu không sửa</h3><ul className="list-disc pl-5 space-y-2 text-base text-ink-muted">{impact.map(item => <li key={item}>{reportText(item)}</li>)}</ul></div>}
      {actions.length > 0 && <div><h3 className="mb-2 text-base font-semibold">Đề xuất</h3><ul className="list-disc pl-5 space-y-2 text-base text-ink-muted">{actions.map(item => <li key={item}>{reportText(item)}</li>)}</ul></div>}
      <button type="button" className="min-h-11 text-base font-medium text-quiet underline" onClick={() => onDiscuss(risks[0])}>Trao đổi về các thông tin cần bổ sung</button>
    </div>
  </details>;
}
