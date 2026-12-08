import { useEffect, useRef, useState } from "react";
import { reviewProposals, applyProposals } from "../api";
import ChatAnswer from "./ChatAnswer";

export default function ProposalReview({ proposals, contractId, conversationId, provider, busy, setBusy, onApplied }) {
  const [edits, setEdits] = useState({});
  const [review, setReview] = useState(null);
  const [operation, setOperation] = useState(null);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const confirmation = useRef(null);
  useEffect(() => {
    if (review) {
      confirmation.current?.scrollIntoView({ block: "start", behavior: "smooth" });
      confirmation.current?.focus({ preventScroll: true });
    }
  }, [review]);
  const checked = async (proposal) => {
    setReview(null); setOperation(null);
    setBusy(true); setError(""); setStatus("Đang kiểm tra câu chữ đề xuất…");
    try {
      setReview(await reviewProposals(contractId, { conversation_id: conversationId, provider, edits: [{ proposal_id: proposal.proposal_id, revised_text: edits[proposal.proposal_id] ?? proposal.revised_text }] }));
      setOperation(crypto.randomUUID());
    } catch (err) { setError(err.message); } finally { setBusy(false); setStatus(""); }
  };
  const apply = async () => {
    setBusy(true); setError(""); setStatus("Đang tạo bản mới và phân tích lại toàn hợp đồng. Vui lòng chờ…");
    try {
      const result = await applyProposals(contractId, { conversation_id: conversationId, version_id: review.version_id, proposal_ids: review.proposals.map((p) => p.proposal_id), operation_id: operation, provider });
      setEdits({}); setReview(null); onApplied(result);
    } catch (err) { setError(err.message); } finally { setBusy(false); setStatus(""); }
  };
  if (!proposals.length) return null;
  const allApplied = proposals.every(proposal => Boolean(proposal.applied_version_id));
  return <section className="proposal-review space-y-3 text-sm" aria-label="Các đề xuất sửa hợp đồng">
    <ol className="proposal-workflow" aria-label="Quy trình soạn sửa"><li aria-current={!review && !allApplied ? "step" : undefined}><span>1</span>Soạn sửa</li><li aria-current={review ? "step" : undefined}><span>2</span>Kiểm tra</li><li aria-current={allApplied ? "step" : undefined}><span>3</span>{allApplied ? "Đã áp dụng" : "Áp dụng"}</li></ol>
    <p className="workspace-hint">{allApplied ? "Các thay đổi này đã được áp dụng vào bản hợp đồng mới." : "Chỉnh từng điều khoản, kiểm tra rồi xác nhận áp dụng."}</p>
    {proposals.map((p) => <div key={p.proposal_id} className="proposal-card border border-rule rounded-lg overflow-hidden">
      <header className="proposal-card-header">
        <h5>{p.kind === "insert" ? "Bổ sung" : "Sửa"} Điều {p.clause_number}</h5>
        <span className={`workspace-badge ${p.applied_version_id ? "is-applied" : ""}`}>{p.applied_version_id ? "Đã áp dụng" : "Bản đề xuất"}</span>
      </header>
      <div className="divide-y divide-rule">
        <details className="content-detail px-3 bg-paper text-sm"><summary>{p.applied_version_id ? "Câu chữ trước thay đổi" : "Câu chữ hiện tại"}{p.kind === "insert" ? ` · thêm sau Điều ${p.after_clause}` : ""}</summary><p className="pb-3 whitespace-pre-wrap break-words leading-[1.6]">{p.original_text || "Chưa có Điều này"}</p></details>
        <div className="proposal-editor">{p.applied_version_id ? <><p className="workspace-hint mb-2">Câu chữ đã áp dụng</p><div className="proposal-final-text" role="region" aria-label={`Câu chữ đã áp dụng Điều ${p.clause_number}`}>{p.revised_text}</div></> : <><label htmlFor={`edit-${p.proposal_id}`}>Câu chữ đề xuất</label><textarea id={`edit-${p.proposal_id}`} spellCheck={false} rows={9} className="w-full min-h-48" disabled={busy} value={edits[p.proposal_id] ?? p.revised_text} onChange={(e) => { setEdits((v) => ({ ...v, [p.proposal_id]: e.target.value })); setReview(null); }} /></>}</div>
      </div>
      {p.rationale && <details className="content-detail proposal-rationale"><summary>Lý do đề xuất</summary><p className="pb-3 text-sm text-ink-muted">{p.rationale}</p></details>}
      {!p.applied_version_id && <div className="proposal-card-actions"><span className="workspace-hint">Chưa áp dụng vào hợp đồng</span><button type="button" className="workspace-action" aria-label={`Kiểm tra câu chữ Điều ${p.clause_number}`} disabled={busy || !(edits[p.proposal_id] ?? p.revised_text).trim()} onClick={() => checked(p)}><span className="material-symbols-outlined" aria-hidden="true">fact_check</span>Kiểm tra câu chữ</button></div>}
    </div>)}
    {review && <div ref={confirmation} tabIndex={-1} aria-label="Kết quả kiểm tra câu chữ" className="proposal-confirmation space-y-3">
      <h4 className="font-semibold">Xác nhận câu chữ đã kiểm tra</h4>
      {review.proposals.map((p) => <div key={p.proposal_id} className="border-t border-rule pt-3 space-y-2"><strong>Điều {p.clause_number}</strong><div className="revision-comparison"><div><p className="text-sm text-ink-muted mb-2">Bản hiện hành đã đối chiếu</p><p className="whitespace-pre-wrap break-words leading-[1.6]">{p.original_text || `Bổ sung sau Điều ${p.after_clause}`}</p></div><div><p className="text-sm text-quiet mb-2">Câu chữ sẽ áp dụng</p><p className="whitespace-pre-wrap break-words leading-[1.6]">{p.revised_text}</p></div></div><details open className="content-detail"><summary>Kết quả kiểm tra và rủi ro còn lại</summary><ChatAnswer text={p.review_answer} /></details></div>)}
      <p className="workspace-note"><span className="material-symbols-outlined" aria-hidden="true">info</span><span>Khi xác nhận, một bản hợp đồng và báo cáo mới sẽ được tạo. Bản gốc và báo cáo cũ vẫn được giữ lại.</span></p>
      <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap">
        <button type="button" className="workspace-action is-primary" disabled={busy} onClick={apply}><span className="material-symbols-outlined" aria-hidden="true">check</span><span>Xác nhận áp dụng</span></button>
        <button type="button" className="workspace-action is-ghost" disabled={busy} onClick={() => setReview(null)}><span className="material-symbols-outlined" aria-hidden="true">edit</span><span>Tiếp tục chỉnh sửa</span></button>
      </div>
    </div>}
    {status && <p role="status" className="workspace-note"><span className="material-symbols-outlined" aria-hidden="true">hourglass_top</span><span>{status}</span></p>}
    {error && <p role="alert" className="workspace-note is-error"><span className="material-symbols-outlined" aria-hidden="true">error</span><span>{error}</span></p>}
  </section>;
}
