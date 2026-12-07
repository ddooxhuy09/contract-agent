import SelectField from "./SelectField";
import { formatDate, reportText } from "../lib/presentation";
import { createPortal } from "react-dom";
import { canCreateConversation, discussionQuestion, historyMessages, sourcePaths } from "../lib/collaboration";
import { useEffect, useRef, useState } from "react";
import { fetchChatHistory, streamChat, fetchConversations, createConversation } from "../api";
import ChatAnswer from "./ChatAnswer";
import ProvisionGraph from "./ProvisionGraph";
import ProposalReview from "./ProposalReview";

const starters = ["Điều khoản nào cần ưu tiên sửa?", "Làm rõ quyền và nghĩa vụ của hai bên", "Đề xuất cách sửa điều khoản chấm dứt hợp đồng"];
const sides = { neutral: "Trung lập", party_a: "Bảo vệ bên A", party_b: "Bảo vệ bên B" };


export default function ChatTab({ contractId, provider, versionId, discussion, onClearDiscussion, onOpenReport, onApplied, initialConversationId, onConversationChange, historyTargets = [], onHistoryNavigate }) {
  const [conversations, setConversations] = useState([]);
  const [conversationId, setConversationId] = useState(initialConversationId || "");
  const [perspective, setPerspective] = useState("neutral");
  const [messages, setMessages] = useState([]);
  const [loadedConversationId, setLoadedConversationId] = useState("");
  const [input, setInput] = useState(discussion?.prompt || "");
  const [seenDiscussion, setSeenDiscussion] = useState(discussion);
  if (seenDiscussion !== discussion) {
    setSeenDiscussion(discussion);
    setInput(discussion?.prompt || "");
  }
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const scrollRef = useRef(null), requestRef = useRef(null), inputRef = useRef(null);
  const active = conversations.find((c) => c.conversation_id === conversationId);
  const proposals = messages.flatMap((m) => m.proposals || []);

  useEffect(() => {
    let cancelled = false;
    fetchConversations(contractId).then((res) => {
      if (cancelled) return;
      setConversations(res.conversations);
      if (!res.conversations.length) setLoading(false);
      setConversationId((id) => res.conversations.some((c) => c.conversation_id === id) ? id : res.conversations[0]?.conversation_id || "");
    }).catch((err) => { if (!cancelled) { setError(err.message); setLoading(false); } });
    return () => { cancelled = true; requestRef.current?.abort(); };
  }, [contractId]);
  useEffect(() => {
    if (!conversationId) return;
    let cancelled = false;
    fetchChatHistory(contractId, conversationId).then((res) => { if (!cancelled) { setMessages(historyMessages(res.messages || [], res.transitions || [])); setLoadedConversationId(conversationId); } })
      .catch((err) => { if (!cancelled) setError(err.message); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [contractId, conversationId]);
  useEffect(() => { scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" }); }, [messages, status]);
  useEffect(() => { onConversationChange?.(conversationId); }, [conversationId, onConversationChange]);

  const switchConversation = (id) => {
    if (id === conversationId) return;
    setConversationId(id); setMessages([]); setInput(""); setLoadedConversationId(""); setLoading(true); setError("");
  };
  const startNew = async () => {
    if (!canCreateConversation(conversationId, messages, busy || loading || Boolean(conversationId && loadedConversationId !== conversationId))) {
      inputRef.current?.focus();
      if (!busy && !loading) { onClearDiscussion?.(); setInput(""); }
      return;
    }
    setBusy(true); setError("");
    try { const created = await createConversation(contractId, perspective); setConversations((items) => [created, ...items]); switchConversation(created.conversation_id); }
    catch (err) { setError(err.message); } finally { setBusy(false); }
  };
  const send = async () => {
    const draft = input.trim();
    if (!draft || busy || loading || !conversationId || loadedConversationId !== conversationId) return;
    const question = discussionQuestion(draft, discussion?.excerpt);
    setBusy(true); setError(""); setInput(""); setStatus("Đang đối chiếu hợp đồng và pháp luật…");
    const controller = new AbortController(); requestRef.current = controller;
    setMessages((items) => [...items, { role: "user", text: question }]);
    let final;
    try {
      await streamChat(contractId, question, provider, (event, data) => {
        if (event === "step") setStatus(data.label);
        if (event === "done") final = data;
      }, { conversation_id: conversationId, version_id: discussion?.version_id || versionId, report_context: discussion ? { report_id: discussion.report_id, item_id: discussion.item_id } : null }, controller.signal);
      if (controller.signal.aborted) return;
      setMessages((items) => [...items, { ...final, role: "assistant", text: final.answer }]);
      const res = await fetchConversations(contractId); setConversations(res.conversations);
    } catch (err) {
      if (!controller.signal.aborted) {
        setError(err.message); setInput(draft);
        try { const res = await fetchChatHistory(contractId, conversationId); setMessages(historyMessages(res.messages || [], res.transitions || [])); } catch { /* keep the draft visible */ }
      }
    } finally { if (!controller.signal.aborted) { setBusy(false); setStatus(""); } }
  };
  const applied = async (result) => {
    onClearDiscussion?.(); onApplied?.(result);
    setMessages((items) => [...items.map((m) => ({ ...m, proposals: (m.proposals || []).map((p) => result.applied_proposal_ids?.includes(p.proposal_id) ? { ...p, applied_version_id: result.version_id } : p) })), { role: "system", text: "Đã tạo bản mới từ các thay đổi bạn duyệt. Báo cáo mới tiếp tục thể hiện các rủi ro còn lại.", report_id: result.report_id }]);
    try { const res = await fetchConversations(contractId); setConversations(res.conversations); } catch (err) { setError(err.message); }
  };

  const history = <>
      <div className="border-b border-rule pb-3">
        <div className="flex flex-col gap-2">
          <button type="button" className="flex min-h-11 shrink-0 items-center justify-center gap-1 rounded-lg bg-quiet px-3 text-xs font-medium text-white hover:bg-quiet/90 disabled:opacity-50" disabled={busy || loading} onClick={startNew}><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Cuộc trò chuyện mới">add</span><span className="sr-only">Cuộc trò chuyện mới</span></button>
        </div>
      </div>
      <nav aria-label="Lịch sử trò chuyện" className="mt-4">
        <p className="mb-2 text-xs font-medium text-ink-muted">Cuộc trò chuyện</p>
        <div className="max-h-40 space-y-1 overflow-y-auto md:max-h-72">
          {!conversations.length && <p className="py-2 text-sm text-ink-muted">Chưa có cuộc trò chuyện</p>}
          {conversations.map(c => <button key={c.conversation_id} type="button" disabled={busy}
            aria-current={conversationId === c.conversation_id ? "true" : undefined}
            onClick={() => { switchConversation(c.conversation_id); onHistoryNavigate?.(); }}
            className={`w-full rounded-lg border px-3 py-3 text-left disabled:opacity-50 ${conversationId === c.conversation_id ? "border-quiet/15 bg-white text-quiet shadow-sm" : "border-transparent text-ink hover:bg-paper-raised"}`}>
            <span className="block break-words text-xs font-medium leading-snug" title={c.title}>{c.title}</span>
            <span className="mt-1 block text-xs text-ink-faint tabular-nums">{formatDate(c.updated_at, true)}</span>
          </button>)}
        </div>
      </nav>
      {discussion && <section className="mt-5 border-t border-rule pt-4">
        <p className="text-xs font-medium text-ink-muted">Vấn đề từ báo cáo</p>
        <p className="mt-2 text-sm font-semibold leading-relaxed text-ink break-words">{reportText(discussion.title)}</p>
        <details open className="mt-2 text-xs text-ink-muted">
          <summary className="cursor-pointer py-2 text-quiet">Nội dung đối chiếu</summary>
          <p className="mt-1 max-h-40 overflow-y-auto whitespace-pre-wrap break-words leading-relaxed">{reportText(discussion.excerpt || discussion.prompt)}</p>
        </details>
        <div className="mt-1 flex flex-wrap gap-x-4">
          <button type="button" className="min-h-11 text-xs font-medium text-quiet hover:underline" disabled={busy} onClick={() => onOpenReport(discussion)}><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Về báo cáo ↗">description</span><span className="sr-only">Về báo cáo ↗</span></button>
          <button type="button" className="min-h-11 text-xs text-ink-muted hover:underline" disabled={busy} onClick={onClearDiscussion}><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Bỏ ngữ cảnh">close</span><span className="sr-only">Bỏ ngữ cảnh</span></button>
        </div>
      </section>}
    </>;
  return <div className={`discussion-workspace flex min-h-0 flex-1 w-full overflow-hidden rounded-xl border border-rule bg-paper-raised shadow-sm ${historyTargets.length ? "flex-col" : "flex-col md:flex-row"}`}>
    {historyTargets.length ? historyTargets.map((target, index) => createPortal(history, target, `history-${index}`)) : <aside className="min-h-0 min-w-0 max-h-[30dvh] overflow-y-auto border-b border-rule bg-paper p-3 md:w-60 md:shrink-0 md:max-h-none md:border-b-0 md:border-r">{history}</aside>}
    <div className="flex flex-1 min-h-0 min-w-0 flex-col">
      <header className="flex min-h-16 shrink-0 flex-wrap items-center justify-between gap-2 border-b border-rule px-5 py-3 sm:px-7">
        <h4 className="text-sm font-semibold text-ink">{messages.length ? active?.title || "Trao đổi" : "Đối chiếu & chỉnh sửa"}</h4>
        <div className="ml-auto flex flex-wrap items-center justify-end gap-x-3 gap-y-1">
          <label htmlFor="new-chat-perspective" className="text-xs text-ink-faint">Góc nhìn cuộc trò chuyện mới</label>
          <SelectField aria-label="Góc nhìn thảo luận" id="new-chat-perspective" className="" disabled={busy} value={perspective} onChange={(e) => setPerspective(e.target.value)}>{Object.entries(sides).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</SelectField>
          {active && active.perspective !== perspective && <span className="text-xs text-ink-faint">Hiện tại: {sides[active.perspective] || "Trung lập"}</span>}
        </div>
      </header>
      <div ref={scrollRef} className={`flex flex-1 min-h-0 overflow-y-auto px-5 py-6 sm:px-7 ${!loading && !messages.length ? "items-center" : ""}`}>
        <div className="mx-auto w-full max-w-[72rem] space-y-5 text-xs leading-relaxed">
        {loading ? <p role="status" className="py-4 text-sm text-ink-muted">Đang tải lịch sử…</p> : !messages.length && <div className="w-full py-5 sm:py-8">
          <span className="mb-5 inline-flex h-11 w-11 items-center justify-center rounded-xl border border-quiet/15 bg-quiet-soft text-quiet" aria-hidden="true"><span className="material-symbols-outlined">rate_review</span></span>
          <p className="mb-2 text-xs font-medium tracking-wide text-quiet">THẢO LUẬN HỢP ĐỒNG</p>
          <h3 className="text-xl font-semibold leading-snug tracking-tight text-ink">{discussion ? "Cùng làm rõ phương án sửa" : "Bắt đầu từ điều bạn muốn làm rõ"}</h3>
          <p className="mt-3 max-w-3xl text-xs leading-7 text-ink-muted">{discussion ? "Trích đoạn từ báo cáo được đính kèm bên dưới. Bạn có thể chỉnh câu hỏi trước khi gửi." : "Hỏi về một điều khoản hoặc đưa câu chữ cần sửa. Câu trả lời sẽ được đối chiếu với hợp đồng và căn cứ pháp luật."}</p>
          {!discussion && <div className="mt-6 border-t border-rule pt-4">
            <p className="mb-2 text-xs text-ink-faint">Gợi ý bắt đầu</p>
            <div className="grid gap-3 xl:grid-cols-3">{starters.map(prompt => <button key={prompt} type="button" disabled={busy || !conversationId} onClick={() => { setInput(prompt); inputRef.current?.focus(); }} className="group flex min-h-20 w-full items-start justify-between gap-4 rounded-lg border border-rule px-3 py-3 text-left text-xs leading-relaxed text-ink-muted transition-colors hover:bg-paper hover:text-quiet disabled:opacity-50"><span>{prompt}</span><span aria-hidden="true" className="text-ink-faint group-hover:text-quiet">↗</span></button>)}</div>
          </div>}
        </div>}

      {messages.map((m, index) => m.role === "user" ? <div key={index} className="ml-auto w-fit max-w-[90%] sm:max-w-[80%] rounded-xl bg-quiet text-white p-3 whitespace-pre-wrap break-words">{m.text}</div> : m.role === "system" ? <div key={index} role="status" className="border-y border-rule py-3 text-xs text-quiet">{m.text} <button className="underline" onClick={() => onOpenReport({ report_id: m.report_id })}><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Mở báo cáo mới">description</span><span className="sr-only">Mở báo cáo mới</span></button></div> : <article key={index} className="rounded-xl border border-rule bg-paper-raised p-4 sm:p-5 space-y-3 min-w-0">
        {m.version_id && <p className="text-xs text-ink-muted">Phiên bản đối chiếu: {m.version_id === versionId ? "bản hiện hành" : m.version_id.slice(0, 8)}</p>}
        {m.report_context?.report_id && <button className="text-xs text-quiet underline" onClick={() => onOpenReport(m.report_context)}><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Về mục báo cáo nguồn">description</span><span className="sr-only">Về mục báo cáo nguồn</span></button>}
        <ChatAnswer text={m.text} />
        {m.source_clauses?.length > 0 && <p className="text-xs text-ink-muted">Điều hợp đồng đã đối chiếu: {m.source_clauses.join(", ")}</p>}
        {m.legal_sources?.some((source) => source.path) && <details><summary className="cursor-pointer text-xs text-quiet">Đồ thị căn cứ đã trích dẫn</summary><p className="text-xs text-ink-muted my-2">Đồ thị hiển thị tối đa 12 nguồn đã trích. Quan hệ mở rộng phục vụ tra cứu; danh sách nguồn đầy đủ nằm trong câu trả lời.</p><ProvisionGraph paths={sourcePaths(m.legal_sources)} /></details>}
      </article>)}
      {!loading && <ProposalReview key={conversationId} proposals={proposals} contractId={contractId} conversationId={conversationId} provider={provider} busy={busy} setBusy={setBusy} onApplied={applied} />}
      </div>
    </div>
    <footer className="shrink-0 px-5 pb-4 pt-3 sm:px-7">
      <div className="mx-auto w-full max-w-[72rem] space-y-3">
        {error && <p role="alert" className="text-sm text-stamp">{error}</p>}
        {status && <p role="status" className="text-sm text-quiet">{status}</p>}
        {discussion?.excerpt && <section aria-label="Trích đoạn đính kèm" className="rounded-lg border border-rule bg-paper px-4 py-2">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="text-xs font-medium text-ink-faint">Đính kèm từ báo cáo</p>
              <p className="mt-1 break-words text-xs font-semibold text-ink">{reportText(discussion.title)}</p>
            </div>
            <button type="button" disabled={busy} onClick={onClearDiscussion} className="min-h-11 shrink-0 px-2 text-xs text-ink-muted disabled:opacity-50"><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Bỏ đính kèm">link_off</span><span className="sr-only">Bỏ đính kèm</span></button>
          </div>
          <details open className="text-xs text-ink-muted">
            <summary className="min-h-9 cursor-pointer py-2 text-quiet">Xem trích đoạn</summary>
            <blockquote className="max-h-40 overflow-y-auto whitespace-pre-wrap break-words border-l-2 border-rule-strong pl-3 pb-2 leading-relaxed">{reportText(discussion.excerpt)}</blockquote>
          </details>
        </section>}
        <div className="rounded-xl border border-rule bg-paper-raised p-2 shadow-[0_2px_12px_rgba(22,27,38,0.04)] focus-within:border-quiet focus-within:ring-1 focus-within:ring-quiet/20">
          <textarea ref={inputRef} aria-label="Nội dung thảo luận" placeholder="Nhập câu hỏi hoặc phương án sửa hợp đồng…"
            className="block w-full min-w-0 resize-y min-h-11 max-h-[20dvh] border-0 bg-transparent px-2 py-2 text-xs text-ink leading-relaxed focus-visible:outline-none disabled:opacity-50"
            rows={1} spellCheck={false} value={input} disabled={busy || loading} onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }} />
          <div className="mt-1 flex items-center justify-between gap-3 pt-1">
            <p className="pl-2 text-xs text-ink-faint">Enter để gửi · Shift + Enter để xuống dòng</p>
            <button type="button" className="inline-flex min-h-11 shrink-0 items-center gap-2 rounded-lg bg-quiet px-4 text-xs font-semibold text-white hover:bg-quiet/90 disabled:opacity-50"
              disabled={busy || loading || !input.trim() || !conversationId} onClick={send}><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Gửi">arrow_upward</span><span className="sr-only">Gửi</span></button>
          </div>
        </div>
        <p className="text-center text-xs leading-relaxed text-ink-faint">Thay đổi chỉ được áp dụng sau khi bạn xem và xác nhận.</p>
      </div>
    </footer>
    </div>
  </div>;
}
