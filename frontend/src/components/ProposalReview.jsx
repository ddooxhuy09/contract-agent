import { useState } from "react";
import { reviewProposals, applyProposals } from "../api";
import ChatAnswer from "./ChatAnswer";

export default function ProposalReview({ proposals, contractId, conversationId, provider, busy, setBusy, onApplied }) {
  const [edits, setEdits] = useState({});
  const [review, setReview] = useState(null);
  const [operation, setOperation] = useState(null);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const checked = async () => {
    setBusy(true); setError(""); setStatus("Đang kiểm tra câu chữ bạn đã chọn…");
    try {
      setReview(await reviewProposals(contractId, { conversation_id: conversationId, provider, edits: Object.entries(edits).map(([proposal_id, revised_text]) => ({ proposal_id, revised_text })) }));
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
  const button = "rounded-lg border border-rule bg-paper-raised px-3 py-2 text-xs disabled:opacity-50";
  if (!proposals.length) return null;
  return <section className="space-y-3 border-t border-rule pt-4 text-xs" aria-label="Các đề xuất sửa hợp đồng">
    <h4 className="font-semibold">Câu chữ đang cân nhắc</h4>
    <p className="text-xs text-ink-muted">Chọn tối đa 8 đề xuất cho một lần áp dụng.</p>
    {!review && <div className="flex flex-wrap items-center gap-2">
      <button type="button" className={button} disabled={busy || !Object.keys(edits).length} onClick={checked}><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Xem và kiểm tra đề xuất">fact_check</span><span className="sr-only">Xem và kiểm tra đề xuất</span><span className="sr-only">{Object.keys(edits).length} đề xuất</span></button>
      <span className="text-ink-muted">Chọn ô ở đầu Điều để chỉnh sửa, kiểm tra rồi xác nhận áp dụng.</span>
    </div>}
    {proposals.map((p) => <div key={p.proposal_id} className="border border-rule rounded-lg overflow-hidden">
      <label className="flex gap-2 items-center px-3 py-2 bg-quiet-soft text-xs font-medium">
        <input type="checkbox" disabled={busy || Boolean(p.applied_version_id) || (!(p.proposal_id in edits) && Object.keys(edits).length >= 8)} checked={p.proposal_id in edits} onChange={(e) => {
          setReview(null); setEdits((current) => { const next = { ...current }; if (e.target.checked) next[p.proposal_id] = p.revised_text; else delete next[p.proposal_id]; return next; });
        }} />{p.kind === "insert" ? "Bổ sung" : "Sửa"} Điều {p.clause_number}{p.applied_version_id && " · Đã áp dụng"}
      </label>
      <div className="grid sm:grid-cols-2 gap-px bg-rule">
        <div className="p-3 bg-paper text-xs"><p className="text-xs text-ink-muted mb-2">Hiện tại{p.kind === "insert" ? ` · thêm sau Điều ${p.after_clause}` : ""}</p><p className="whitespace-pre-wrap">{p.original_text || "Chưa có Điều này"}</p></div>
        <div className="p-3 bg-paper-raised"><label htmlFor={`edit-${p.proposal_id}`} className="block text-xs text-quiet mb-2">Đề xuất · chọn để chỉnh câu chữ</label><textarea id={`edit-${p.proposal_id}`} rows={6} className="w-full border border-rule rounded bg-transparent p-2 text-xs" disabled={busy || !(p.proposal_id in edits)} value={edits[p.proposal_id] ?? p.revised_text} onChange={(e) => { setEdits((v) => ({ ...v, [p.proposal_id]: e.target.value })); setReview(null); }} /></div>
      </div>
      {p.rationale && <p className="p-3 text-xs text-ink-muted">{p.rationale}</p>}
    </div>)}
    {review && <div className="border-2 border-quiet rounded-lg p-3 space-y-3 bg-paper-raised">
      <h4 className="font-semibold">Xác nhận câu chữ đã kiểm tra</h4>
      {review.proposals.map((p) => <div key={p.proposal_id} className="border-t border-rule pt-3 space-y-2"><strong>Điều {p.clause_number}</strong><div className="grid sm:grid-cols-2 gap-3 text-xs"><div><p className="text-xs text-ink-muted mb-2">Bản hiện hành đã đối chiếu</p><p className="whitespace-pre-wrap">{p.original_text || `Bổ sung sau Điều ${p.after_clause}`}</p></div><div><p className="text-xs text-quiet mb-2">Câu chữ sẽ áp dụng</p><p className="whitespace-pre-wrap">{p.revised_text}</p></div></div><details open><summary className="text-xs cursor-pointer text-quiet">Kết quả kiểm tra và rủi ro còn lại</summary><ChatAnswer text={p.review_answer} /></details></div>)}
      <p className="text-xs text-ink-muted">Tạo bản hợp đồng và báo cáo mới từ các thay đổi trên. Bản gốc và các báo cáo cũ được giữ lại.</p>
      <button type="button" className={`${button} !bg-quiet text-white`} disabled={busy} onClick={apply}><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Xác nhận áp dụng và tạo phiên bản">check</span><span className="sr-only">Xác nhận áp dụng và tạo phiên bản</span></button>
      <button type="button" className={`${button} ml-2`} disabled={busy} onClick={() => setReview(null)}><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Quay lại chỉnh sửa">edit</span><span className="sr-only">Quay lại chỉnh sửa</span></button>
    </div>}
    {!review && Object.keys(edits).length > 0 && <button type="button" className={button} disabled={busy} onClick={checked}><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Xem và kiểm tra đề xuất">fact_check</span><span className="sr-only">Xem và kiểm tra đề xuất</span><span className="sr-only">{Object.keys(edits).length} đề xuất</span></button>}
    {status && <p role="status" className="text-xs text-quiet">{status}</p>}
    {error && <p role="alert" className="text-xs text-stamp">{error}</p>}
  </section>;
}
