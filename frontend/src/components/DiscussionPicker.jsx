import SelectField from "./SelectField";
import { useEffect, useRef, useState } from "react";
import { createConversation, fetchConversations } from "../api";
import { formatDate, reportText, conversationTitle } from "../lib/presentation";

export default function DiscussionPicker({ contractId, discussion, onClose, onOpen }) {
  const dialog = useRef(null), opening = useRef(false);
  const [conversations, setConversations] = useState([]);
  const [mode, setMode] = useState("new");
  const [selected, setSelected] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    const element = dialog.current;
    element.showModal();
    let cancelled = false;
    fetchConversations(contractId).then(res => {
      if (cancelled) return;
      const items = [...res.conversations].sort((a, b) => (Date.parse(b.updated_at) || 0) - (Date.parse(a.updated_at) || 0));
      setConversations(items);
      setSelected(items[0]?.conversation_id || "");
    }).catch(err => { if (!cancelled) setError(err.message); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; element.close(); };
  }, [contractId]);
  const open = async event => {
    event.preventDefault();
    if (opening.current || (mode === "existing" && !selected)) return;
    opening.current = true; setBusy(true); setError("");
    try {
      const id = mode === "new" ? (await createConversation(contractId, "neutral")).conversation_id : selected;
      onOpen(id, discussion);
    } catch (err) {
      setError(err.message); opening.current = false; setBusy(false);
    }
  };
  return <dialog ref={dialog} aria-labelledby="discussion-picker-title" onCancel={event => { event.preventDefault(); if (!busy) onClose(); }}
    className="m-auto w-[calc(100%_-_2rem)] max-w-2xl max-h-[90dvh] overflow-y-auto rounded-xl border border-rule bg-paper-raised p-5 text-ink shadow-soft backdrop:bg-ink/40">
    <form onSubmit={open}>
      <h2 id="discussion-picker-title" className="text-lg font-semibold">Mở thảo luận</h2>
      <p className="mt-2 text-sm text-ink-muted break-words">{reportText(discussion.title)}</p>
      <fieldset disabled={busy} className="my-5 min-w-0 space-y-3">
        <legend className="mb-2 text-sm font-medium">Chọn phiên thảo luận</legend>
        <label className="flex min-h-11 items-center gap-3 rounded-lg border border-rule p-3 cursor-pointer">
          <input autoFocus type="radio" name="discussion-mode" checked={mode === "new"} onChange={() => setMode("new")} />
          <span>Tạo phiên mới <span className="text-xs text-ink-faint">· Mặc định</span></span>
        </label>
        <label className={`flex min-h-11 items-center gap-3 rounded-lg border border-rule p-3 ${!conversations.length || loading ? "opacity-50" : "cursor-pointer"}`}>
          <input type="radio" name="discussion-mode" checked={mode === "existing"} disabled={loading || !conversations.length} onChange={() => setMode("existing")} />
          <span>Tiếp tục phiên cũ</span>
        </label>
        {loading ? <p role="status" className="text-sm text-ink-muted">Đang tải danh sách phiên…</p> : !conversations.length && <p className="text-sm text-ink-muted">Chưa có phiên cũ để tiếp tục.</p>}
        {mode === "existing" && <label className="block text-sm font-medium">Phiên thảo luận
          <SelectField aria-label="Phiên thảo luận" disabled={busy} value={selected} onChange={event => setSelected(event.target.value)} className="mt-2 w-full">
            {conversations.map(item => <option key={item.conversation_id} value={item.conversation_id} label={conversationTitle(item.title)}>{item.title} · {formatDate(item.updated_at, true)}</option>)}
          </SelectField>
        </label>}
      </fieldset>
      {error && <p role="alert" className="mb-3 text-sm text-stamp">{error}</p>}
      <div className="flex justify-end gap-3">
        <button type="button" disabled={busy} onClick={onClose} className="min-h-11 rounded-lg border border-rule px-4 disabled:opacity-50"><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Hủy">close</span><span className="sr-only">Hủy</span></button>
        <button type="submit" disabled={busy || (mode === "existing" && !selected)} className="min-h-11 rounded-lg bg-quiet px-4 font-medium text-white disabled:opacity-50"><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Mở thảo luận">{busy ? "hourglass_empty" : "forum"}</span><span className="sr-only">{busy ? "Đang mở…" : "Mở thảo luận"}</span></button>
      </div>
    </form>
  </dialog>;
}
