import { useEffect, useRef, useState } from "react";
import { reviewProposals, applyProposals } from "../api";
import ChatAnswer from "./ChatAnswer";
import SelectField from "./SelectField";

export default function ProposalReview({ proposals, proposalId, onSelectProposal, onRequestRevision, contractId, conversationId, provider, busy, setBusy, onApplied }) {
  const [edits, setEdits] = useState({});
  const [review, setReview] = useState(null);
  const [operation, setOperation] = useState(null);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [feedback, setFeedback] = useState({});
  const [elapsed, setElapsed] = useState(0);
  const confirmation = useRef(null);
  const editor = useRef(null);
  const proposal = proposals.find(p => p.proposal_id === proposalId) || [...proposals].reverse().find(p => !p.applied_version_id) || proposals.at(-1);
  const currentReview = !proposal?.applied_version_id && review?.proposals.some(p => p.source_proposal_id === proposal?.proposal_id) ? review : null;
  useEffect(() => {
    if (!status) return;
    const started = Date.now();
    const timer = setInterval(() => setElapsed(Math.floor((Date.now() - started) / 1000)), 1000);
    return () => clearInterval(timer);
  }, [status]);
  useEffect(() => {
    if (currentReview) {
      confirmation.current?.scrollIntoView({ block: "nearest" });
      confirmation.current?.focus({ preventScroll: true });
    }
  }, [currentReview]);
  const checked = async (proposal) => {
    setReview(null); setOperation(null);
    setBusy(true); setError(""); setElapsed(0); setStatus("Đang đối chiếu bản sửa với căn cứ pháp luật…");
    try {
      const result = await reviewProposals(contractId, { conversation_id: conversationId, provider, edits: [{ proposal_id: proposal.proposal_id, revised_text: edits[proposal.proposal_id] ?? proposal.revised_text }] });
      setReview(result);
      setFeedback(values => ({ ...values, [proposal.proposal_id]: result.proposals.find(p => p.source_proposal_id === proposal.proposal_id) }));
      setOperation(crypto.randomUUID());
    } catch (err) { setError(err.message); } finally { setBusy(false); setStatus(""); }
  };
  const apply = async () => {
    if (!currentReview || !operation || busy) return;
    setBusy(true); setError(""); setElapsed(0); setStatus("Đang tạo bản mới và phân tích lại toàn hợp đồng. Vui lòng chờ…");
    try {
      const result = await applyProposals(contractId, { conversation_id: conversationId, version_id: currentReview.version_id, proposal_ids: currentReview.proposals.map((p) => p.proposal_id), operation_id: operation, provider });
      setEdits(values => Object.fromEntries(Object.entries(values).filter(([id]) => !result.applied_proposal_ids?.includes(id))));
      setReview(null); setOperation(null); onApplied(result);
    } catch (err) { setError(err.message); } finally { setBusy(false); setStatus(""); }
  };
  if (!proposals.length) return null;
  const p = proposal;
  const previousFeedback = feedback[p.proposal_id];
  const waiting = status && <div className="review-waiting"><p role="status">{status}</p><p aria-hidden="true">Đã chờ {Math.floor(elapsed / 60)}:{String(elapsed % 60).padStart(2, "0")}{elapsed >= 30 ? " · Chưa có kết quả. Bạn chưa cần bấm kiểm tra lại." : ""}</p></div>;
  const returnToEditor = () => {
    setReview(null); setOperation(null); setError("");
    requestAnimationFrame(() => editor.current?.focus());
  };
  return <section className="proposal-review space-y-3 text-body" aria-label="Các đề xuất sửa hợp đồng">
    {proposals.length > 1 && <div className="proposal-picker">
      <label htmlFor="proposal-choice">Chọn bản sửa</label>
      <SelectField id="proposal-choice" aria-label="Chọn bản sửa" className="w-full" value={p.proposal_id} disabled={busy} onChange={event => { setReview(null); setOperation(null); setError(""); onSelectProposal(event.target.value); }}>
        {proposals.map((item, index) => <option key={item.proposal_id} value={item.proposal_id}>{`${index + 1}. ${item.kind === "insert" ? "Bổ sung" : "Sửa"} Điều ${item.clause_number}${item.applied_version_id ? " · Đã áp dụng" : ""}`}</option>)}
      </SelectField>
    </div>}
    <ol className="proposal-workflow" aria-label="Quy trình soạn sửa"><li aria-current={!currentReview && !p.applied_version_id ? "step" : undefined}><span>1</span>Sửa câu chữ</li><li aria-current={currentReview ? "step" : undefined}><span>2</span>Đọc kết quả</li><li aria-current={p.applied_version_id ? "step" : undefined}><span>3</span>{p.applied_version_id ? "Đã áp dụng" : "Áp dụng"}</li></ol>
    <p className="workspace-hint">{p.applied_version_id ? "Bản sửa này đã được áp dụng vào hợp đồng mới. Quay về thảo luận để xem báo cáo hoặc yêu cầu sửa tiếp." : currentReview ? "Kiểm tra đã xong, bản sửa chưa được áp dụng. Đọc nhận xét rồi chọn cách xử lý bên dưới." : "Sửa trực tiếp trong ô bên dưới hoặc giữ nguyên gợi ý, rồi bấm Kiểm tra bản sửa. Hợp đồng chỉ thay đổi sau khi bạn xác nhận áp dụng."}</p>
    {error && <p role="alert" className="workspace-note is-error"><span className="material-symbols-outlined" aria-hidden="true">error</span><span>{error}</span></p>}
    {!currentReview && !p.applied_version_id && previousFeedback && <details open className="review-previous-feedback"><summary>Nhận xét lần kiểm tra trước</summary><p className="workspace-hint">Dùng để chỉnh lại câu chữ. Những thay đổi mới cần được kiểm tra lại.</p><ChatAnswer text={previousFeedback.review_answer} legalSources={previousFeedback.legal_sources} review /></details>}
    {!currentReview && <div className="proposal-card border border-rule rounded-lg overflow-hidden">
      <header className="proposal-card-header">
        <h5>{p.kind === "insert" ? "Bổ sung" : "Sửa"} Điều {p.clause_number}</h5>
        <span className={`workspace-badge ${p.applied_version_id ? "is-applied" : ""}`}>{p.applied_version_id ? "Đã áp dụng" : "Bản đề xuất"}</span>
      </header>
      <div className="proposal-comparison divide-y divide-rule">
        <details open className="content-detail px-3 bg-paper text-body"><summary>{p.applied_version_id ? "Câu chữ trước thay đổi" : "Câu chữ hiện tại"}{p.kind === "insert" ? ` · thêm sau Điều ${p.after_clause}` : ""}</summary><p className="pb-3 whitespace-pre-wrap break-words leading-[1.6]">{p.original_text || "Chưa có Điều này"}</p></details>
        <div className="proposal-editor">{p.applied_version_id ? <><p className="workspace-hint mb-2">Câu chữ đã áp dụng</p><div className="proposal-final-text" role="region" aria-label={`Câu chữ đã áp dụng Điều ${p.clause_number}`}>{p.revised_text}</div></> : <><label htmlFor={`edit-${p.proposal_id}`}>Câu chữ muốn thay vào Điều {p.clause_number}</label><textarea ref={editor} id={`edit-${p.proposal_id}`} spellCheck={false} rows={9} className="w-full min-h-48" disabled={busy} value={edits[p.proposal_id] ?? p.revised_text} onChange={(e) => { setEdits((v) => ({ ...v, [p.proposal_id]: e.target.value })); setReview(null); setOperation(null); }} /></>}</div>
      </div>
      {p.rationale && <details open className="content-detail proposal-rationale"><summary>Lý do đề xuất</summary><p className="pb-3 text-body text-ink-muted">{p.rationale}</p></details>}
      {!p.applied_version_id && <div className="proposal-card-actions">{waiting || <span className="workspace-hint">Bước tiếp theo: kiểm tra trước khi áp dụng</span>}<button type="button" className="workspace-action is-primary" disabled={busy || !(edits[p.proposal_id] ?? p.revised_text).trim()} onClick={() => checked(p)}><span className="material-symbols-outlined" aria-hidden="true">fact_check</span>{status ? "Đang kiểm tra…" : `Kiểm tra bản sửa Điều ${p.clause_number}`}</button></div>}
    </div>}
    {currentReview && <div ref={confirmation} tabIndex={-1} aria-label="Kết quả kiểm tra câu chữ" className="proposal-confirmation space-y-3">
      <h4 className="font-semibold">Điều {p.clause_number} · Đã kiểm tra, chưa áp dụng</h4>
      <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap">
        {onRequestRevision && <button type="button" className="workspace-action is-primary" disabled={busy} onClick={() => onRequestRevision(currentReview.proposals[0])}><span className="material-symbols-outlined" aria-hidden="true">chat</span>Soạn yêu cầu sửa tiếp</button>}
        <button type="button" className="workspace-action" disabled={busy} onClick={returnToEditor}><span className="material-symbols-outlined" aria-hidden="true">edit</span><span>Tự chỉnh câu chữ</span></button>
      </div>
      {onRequestRevision && <p className="workspace-hint">“Soạn yêu cầu sửa tiếp” đưa bản sửa và nhận xét vào thảo luận. Bạn xem lại rồi gửi cho trợ lý.</p>}
      {currentReview.proposals.map((p) => <div key={p.proposal_id} className="border-t border-rule pt-3 space-y-3"><section aria-label="Nhận xét về bản sửa"><ChatAnswer text={p.review_answer} legalSources={p.legal_sources} review /></section><details className="content-detail"><summary>Xem câu chữ trước và sau khi sửa</summary><div className="revision-comparison"><div><p className="text-ui text-ink-muted mb-2">Bản hiện hành đã đối chiếu</p><p className="whitespace-pre-wrap break-words leading-[1.6]">{p.original_text || `Bổ sung sau Điều ${p.after_clause}`}</p></div><div><p className="text-ui text-quiet mb-2">Câu chữ đang được kiểm tra</p><p className="whitespace-pre-wrap break-words leading-[1.6]">{p.revised_text}</p></div></div></details></div>)}
      <details className="review-apply-choice"><summary>Tôi muốn áp dụng bản sửa đang xem</summary><p className="workspace-hint">Thao tác này tạo bản hợp đồng mới và phân tích lại toàn bộ, có thể mất thêm thời gian. Bản gốc và báo cáo cũ được giữ lại.</p>{waiting}<button type="button" className="workspace-action mt-3" disabled={busy} onClick={apply}><span className="material-symbols-outlined" aria-hidden="true">check</span><span>{busy ? "Đang tạo bản mới…" : `Áp dụng bản sửa Điều ${p.clause_number}`}</span></button></details>
    </div>}
  </section>;
}
