import SelectField from "./SelectField";
import { useEffect, useRef, useState } from "react";
import { createConversation, fetchConversations } from "../api";
import { formatDate, reportText, conversationTitle } from "../lib/presentation";

export default function DiscussionPicker({ contractId, discussion, onClose, onOpen }) {
  const dialog = useRef(null), opening = useRef(false);
  const [conversations, setConversations] = useState([]);
  const [mode, setMode] = useState("new");
  const [selected, setSelected] = useState("");
  const [loading, setLoading] = useState(Boolean(discussion));
  const [perspective, setPerspective] = useState("neutral");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    const element = dialog.current;
    element.showModal();
    if (!discussion) return () => element.close();
    let cancelled = false;
    fetchConversations(contractId).then(res => {
      if (cancelled) return;
      const items = [...res.conversations].sort((a, b) => (Date.parse(b.updated_at) || 0) - (Date.parse(a.updated_at) || 0));
      setConversations(items);
      setSelected(items[0]?.conversation_id || "");
    }).catch(err => { if (!cancelled) setError(err.message); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; element.close(); };
  }, [contractId, discussion]);
  const open = async event => {
    event.preventDefault();
    if (opening.current || (mode === "existing" && !selected)) return;
    opening.current = true; setBusy(true); setError("");
    try {
      const created = mode === "new" ? await createConversation(contractId, perspective) : null;
      onOpen(created?.conversation_id || selected, discussion, created);
    } catch (err) {
      setError(err.message); opening.current = false; setBusy(false);
    }
  };
  return <dialog ref={dialog} aria-labelledby="discussion-picker-title" onCancel={event => { event.preventDefault(); if (!busy) onClose(); }}
    className={`m-auto w-[calc(100%_-_2rem)] ${discussion ? "max-w-2xl" : "max-w-md"} max-h-[90dvh] overflow-y-auto rounded-xl border border-rule bg-paper-raised p-5 text-ink shadow-soft backdrop:bg-ink/40`}>
    <form onSubmit={open}>
      <h2 id="discussion-picker-title" className="text-item font-semibold">{discussion ? "Mở thảo luận" : "Cuộc trò chuyện mới"}</h2>
      {discussion && <p className="mt-2 text-body text-ink-muted break-words">{reportText(discussion.title)}</p>}
      <fieldset disabled={busy} className="my-5 min-w-0 space-y-3">
        {discussion && <><legend className="mb-2 text-sm font-medium">Chọn cuộc trò chuyện</legend>
        <label className="flex min-h-11 items-center gap-3 rounded-lg border border-rule p-3 cursor-pointer">
          <input autoFocus type="radio" name="discussion-mode" checked={mode === "new"} onChange={() => setMode("new")} />
          <span>Tạo cuộc trò chuyện mới</span>
        </label>
        <label className={`flex min-h-11 items-center gap-3 rounded-lg border border-rule p-3 ${!conversations.length || loading ? "opacity-50" : "cursor-pointer"}`}>
          <input type="radio" name="discussion-mode" checked={mode === "existing"} disabled={loading || !conversations.length} onChange={() => setMode("existing")} />
          <span>Tiếp tục cuộc trò chuyện cũ</span>
        </label>
        {loading ? <p role="status" className="text-body text-ink-muted">Đang tải danh sách cuộc trò chuyện…</p> : !conversations.length && <p className="text-body text-ink-muted">Chưa có cuộc trò chuyện cũ để tiếp tục.</p>}</>}
        {mode === "new" && <label className="block text-sm font-medium">Góc nhìn
          <SelectField aria-label="Góc nhìn cuộc trò chuyện mới" className="mt-2 w-full" disabled={busy} value={perspective} onChange={event => setPerspective(event.target.value)}>
            <option value="neutral">Trung lập</option><option value="party_a">Bảo vệ bên A</option><option value="party_b">Bảo vệ bên B</option>
          </SelectField>
        </label>}
        {mode === "existing" && <label className="block text-sm font-medium">Cuộc trò chuyện
          <SelectField aria-label="Cuộc trò chuyện" disabled={busy} value={selected} onChange={event => setSelected(event.target.value)} className="mt-2 w-full">
            {conversations.map(item => <option key={item.conversation_id} value={item.conversation_id} label={conversationTitle(item.title)}>{item.title} · {formatDate(item.updated_at, true)}</option>)}
          </SelectField>
        </label>}
      </fieldset>
      {error && <p role="alert" className="mb-3 text-sm text-stamp">{error}</p>}
      <div className="flex flex-wrap justify-end gap-2 text-sm">
        <button type="button" disabled={busy} onClick={onClose} className="min-h-11 rounded-lg border border-rule px-4 disabled:opacity-50"><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Hủy">close</span><span className="action-label">Hủy</span></button>
        <button type="submit" disabled={busy || (mode === "existing" && !selected)} className="min-h-11 rounded-lg bg-quiet px-4 font-medium text-white disabled:opacity-50"><span className="material-symbols-outlined button-icon" aria-hidden="true">{busy ? "hourglass_empty" : "forum"}</span><span className="action-label">{busy ? "Đang mở…" : discussion ? "Mở thảo luận" : "Tạo cuộc trò chuyện"}</span></button>
      </div>
    </form>
  </dialog>;
}
