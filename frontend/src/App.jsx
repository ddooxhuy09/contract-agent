import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from "react";
import UploadScreen from "./components/UploadScreen";
import AnalysisResult from "./components/AnalysisResult";
import LoginScreen from "./components/LoginScreen";
import ContractListScreen from "./components/ContractListScreen";
import { dedupeRisks, isCompletenessSummary } from "./lib/riskDisplay";
import Sidebar from "./components/Sidebar";
import AnalysisControls from "./components/AnalysisControls";
import { createAnalysisProcess } from "./lib/analysisProcess";
import { shellMainClass, useSidebarCollapsed } from "./lib/sidebarShell";
import { uploadContract, analyzeContract, controlAnalysis, listContracts } from "./api";
import { useAuth } from "./useAuth";

// Loaded on demand: cytoscape is large and only the graph screen needs it.
const LegalGraph = lazy(() => import("./components/LegalGraph"));

export default function App() {
  const { session, loading, signOut } = useAuth();
  const [statusText, setStatusText] = useState(null);
  const [phase, setPhase] = useState(null); // "upload" | "analyze" while a new contract is processed
  const [process, setProcess] = useState(null);
  const [analysisProcess] = useState(() => createAnalysisProcess(analyzeContract, controlAnalysis, setProcess));
  const [notice, setNotice] = useState(null);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);
  const [view, setView] = useState("list");
  const [analysisTab, setAnalysisTab] = useState("report");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [desktopOutline, setDesktopOutline] = useState(null);
  const [mobileOutline, setMobileOutline] = useState(null);
  const [desktopVersion, setDesktopVersion] = useState(null);
  const [mobileVersion, setMobileVersion] = useState(null);
  const [desktopHistory, setDesktopHistory] = useState(null);
  const [mobileHistory, setMobileHistory] = useState(null);
  // Switch to the report tab whenever a different analysis result is shown
  // (state adjusted during render instead of in an effect).
  const [seenContractId, setSeenContractId] = useState(undefined);
  if (seenContractId !== result?.contractId) {
    setSeenContractId(result?.contractId);
    if (result) setAnalysisTab("report");
  }
  const [contracts, setContracts] = useState([]);
  const [contractsLoading, setContractsLoading] = useState(true);
  const [contractsError, setContractsError] = useState(null);
  const [sidebarCollapsed, setSidebarCollapsed] = useSidebarCollapsed(false);

  const refreshContracts = useCallback(async () => {
    setContractsLoading(true);
    try {
      const res = await listContracts();
      setContracts(res.contracts || []);
      setContractsError(null);
    } catch (err) {
      setContractsError(err.message || "Không tải được danh sách hợp đồng.");
    } finally {
      setContractsLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!session) return;
    let cancelled = false;
    listContracts()
      .then((res) => {
        if (cancelled) return;
        setContracts(res.contracts || []);
        setContractsError(null);
      })
      .catch((err) => {
        if (!cancelled) setContractsError(err.message || "Không tải được danh sách hợp đồng.");
      })
      .finally(() => {
        if (!cancelled) setContractsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [session]);

  const handleSubmit = async (file, provider) => {
    if (analysisProcess.pending || statusText) return;
    setError(null);
    setNotice(null);
    try {
      setPhase("upload");
      setStatusText("Đang tải file lên...");
      const upload = await uploadContract(file);

      setPhase("analyze");
      setStatusText("Đang chạy AI phân tích rủi ro & sai luật...");
      const analyzed = await analysisProcess.run(upload.contract_id, provider);
      if (!analyzed) {
        setNotice("Đã hủy phân tích. Tệp hợp đồng vẫn được giữ để phân tích lại.");
        refreshContracts();
        return;
      }

      setContracts((prev) => [
        {
          contract_id: upload.contract_id,
          filename: upload.filename,
          status: "analyzed",
          chunk_count: upload.chunk_count,
          created_at: new Date().toISOString(),
        },
        ...prev,
      ]);
      setResult({
        contractId: upload.contract_id,
        filename: upload.filename,
        analysis: analyzed.analysis,
        risks: analyzed.risks,
        provider,
      });
      setView("list");
    } catch (err) {
      setError(err.message || "Đã xảy ra lỗi khi phân tích hợp đồng.");
      refreshContracts(); // the file may already be stored even though the analysis failed
    } finally {
      setStatusText(null);
      setPhase(null);
    }
  };

  const handleReanalyze = async () => {
    if (!result || analysisProcess.pending || statusText) return;
    setError(null);
    setNotice(null);
    setStatusText("AI đang phân tích lại hợp đồng (khoảng 30–90 giây)...");
    try {
      const analyzed = await analysisProcess.run(result.contractId, result.provider, true);
      if (!analyzed) {
        setNotice("Đã hủy phân tích lại. Báo cáo trước đó vẫn được giữ.");
        return;
      }
      setResult((prev) => ({ ...prev, analysis: analyzed.analysis, risks: analyzed.risks }));
    } catch (err) {
      setError(err.message || "Không phân tích lại được hợp đồng này.");
    } finally {
      setStatusText(null);
    }
  };

  const handleOpenContract = async (contract) => {
    if (analysisProcess.pending || statusText) return;
    setError(null);
    setNotice(null);
    setStatusText("Đang mở kết quả. Nếu kết quả cũ chưa đầy đủ, AI sẽ phân tích lại (có thể mất ~1 phút)...");
    try {
      const analyzed = await analysisProcess.run(contract.contract_id);
      if (!analyzed) {
        setNotice("Đã hủy phân tích hợp đồng.");
        return;
      }
      setResult({
        contractId: contract.contract_id,
        filename: contract.filename,
        analysis: analyzed.analysis,
        risks: analyzed.risks,
      });
    } catch (err) {
      setError(err.message || "Không mở được hợp đồng này.");
    } finally {
      setStatusText(null);
    }
  };

  const goList = () => {
    setResult(null);
    setError(null);
    setView("list");
    refreshContracts();
  };

  const goUpload = () => {
    setResult(null);
    setError(null);
    setView("upload");
  };

  const issueCount = useMemo(() => {
    if (!result?.risks) return 0;
    return dedupeRisks(result.risks.filter(r => (r.severity === "critical" || r.severity === "warning")
      && r.clause_ref !== "Văn bản pháp luật áp dụng"
      && !(result.analysis?.required_content?.length && isCompletenessSummary(r)))).length;
  }, [result]);

  if (loading) {
    return <div className="min-h-screen bg-paper" />;
  }

  if (!session) {
    return <LoginScreen />;
  }

  const goGraph = () => {
    setResult(null);
    setError(null);
    setView("graph");
  };

  // Graph focused on one cited document, opened from the report in a new tab.
  if (window.location.pathname === "/legal-graph") {
    return (
      <Suspense fallback={null}>
        <LegalGraph initialQuery={new URLSearchParams(window.location.search).get("q")} mainClassName="" />
      </Suspense>
    );
  }

  const activeNav = result ? "analysis" : view;
  const mainClass = shellMainClass(sidebarCollapsed);

  return (
    <div className="min-h-screen bg-paper text-ink flex">
      <Sidebar
        mobileOpen={mobileMenuOpen}
        onMobileOpenChange={setMobileMenuOpen}
        onDesktopOutline={setDesktopOutline}
        onMobileOutline={setMobileOutline}
        onDesktopVersion={setDesktopVersion}
        onDesktopHistory={setDesktopHistory}
        onMobileHistory={setMobileHistory}
        onMobileVersion={setMobileVersion}
        activeNav={activeNav}
        analysisTab={analysisTab}
        hasAnalysis={Boolean(result)}
        issueCount={issueCount}
        onGoList={goList}
        onGoUpload={goUpload}
        onGoGraph={goGraph}
        onAnalysisTab={(tab) => {
          if (!result) return;
          setAnalysisTab(tab);
        }}
        onSignOut={signOut}
        collapsed={sidebarCollapsed}
        onCollapsedChange={setSidebarCollapsed}
      />

      <AnalysisControls process={process} onAction={analysisProcess.change} />
      {notice && <div role="status" className="fixed bottom-4 left-4 right-4 sm:left-auto sm:max-w-md z-50 rounded-xl border border-rule bg-paper-raised shadow-lg p-4 text-ui text-ink flex items-start gap-3"><span>{notice}</span><button type="button" className="workspace-action is-ghost is-icon shrink-0" aria-label="Đóng thông báo" onClick={() => setNotice(null)}><span className="material-symbols-outlined" aria-hidden="true">close</span></button></div>}

      {result ? (
        <AnalysisResult
          onOutlineNavigate={() => setMobileMenuOpen(false)}
          outlineTargets={[desktopOutline, mobileOutline].filter(Boolean)}
          versionTargets={[desktopVersion, mobileVersion].filter(Boolean)}
          historyTargets={[desktopHistory, mobileHistory].filter(Boolean)}
          key={result.contractId}
          onResultChange={(updated) => setResult((prev) => ({ ...prev, analysis: updated.analysis, risks: updated.risks }))}
          contractId={result.contractId}
          filename={result.filename}
          analysis={result.analysis}
          risks={result.risks}
          provider={result.provider}
          activeTab={analysisTab}
          onTabChange={setAnalysisTab}
          onGoList={goList}
          onReanalyze={handleReanalyze}
          busyText={statusText}
          error={error}
          mainClassName={mainClass}
        />
      ) : view === "graph" ? (
        <Suspense fallback={<main className={mainClass} />}>
          <LegalGraph mainClassName={mainClass} />
        </Suspense>
      ) : view === "upload" ? (
        <UploadScreen
          onSubmit={handleSubmit}
          statusText={statusText}
          phase={phase}
          analysisPaused={process?.status === "paused" || process?.status === "cancelling"}
          error={error}
          mainClassName={mainClass}
        />
      ) : (
        <ContractListScreen
          onDeleted={id => setContracts(items => items.filter(item => item.contract_id !== id))}
          contracts={contracts}
          loading={contractsLoading}
          loadError={contractsError}
          onRetry={refreshContracts}
          onUpload={goUpload}
          statusText={statusText}
          error={error}
          onOpenContract={handleOpenContract}
          mainClassName={mainClass}
        />
      )}
    </div>
  );
}
