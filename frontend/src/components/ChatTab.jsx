import DiscussionPicker from "./DiscussionPicker";
import { conversationTitle, formatDate, reportText } from "../lib/presentation";
import { createPortal } from "react-dom";
import { discussionQuestion, historyMessages, sourcePaths, sourceCitations } from "../lib/collaboration";
import CiteBlock from "./CiteBlock";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { fetchChatHistory, streamChat, fetchConversations } from "../api";
import ChatAnswer from "./ChatAnswer";
import ProvisionGraph from "./ProvisionGraph";
import ProposalReview from "./ProposalReview";
import DeleteConfirmation from "./DeleteConfirmation";
import CopyButton from "./CopyButton";
import { fetchChatImageLimits, deleteConversation } from "../api";
import { createChatRequestGate, readChatImage, validateChatImages } from "../lib/chatRequest";

const starters = ["Điều khoản nào cần ưu tiên sửa?", "Làm rõ quyền và nghĩa vụ của hai bên", "Đề xuất cách sửa điều khoản chấm dứt hợp đồng"];
const sides = { neutral: "Trung lập", party_a: "Bảo vệ bên A", party_b: "Bảo vệ bên B" };

function UserMessageText({ text }) {
  const [expanded, setExpanded] = useState(false);
  const long = text.length > 500 || text.split("\n").length > 6;
  return <>
    <p className={`whitespace-pre-wrap break-words ${long && !expanded ? "line-clamp-6" : ""}`}>{text}</p>
    {long && <button type="button" aria-expanded={expanded} onClick={() => setExpanded(value => !value)} className="mt-1 min-h-11 text-xs font-semibold text-quiet hover:underline">{expanded ? "Thu gọn tin nhắn" : "Xem toàn bộ tin nhắn"}</button>}
  </>;
}

export default function ChatTab({ contractId, provider, versionId, discussion, onClearDiscussion, onOpenReport, onApplied, initialConversationId, onConversationChange, historyTargets = [], onHistoryNavigate }) {
  const [conversations, setConversations] = useState([]);
  const [conversationId, setConversationId] = useState(initialConversationId || "");
  const [creating, setCreating] = useState(false);
  const [panel, setPanel] = useState(null);
  const [sourceMessage, setSourceMessage] = useState(null);
  const panelHeading = useRef(null);
  const panelTrigger = useRef(null);
  const openPanel = (name, event, message = null) => {
    panelTrigger.current = event.currentTarget;
    if (message) setSourceMessage(message);
    setPanel(name);
  };
  const closePanel = () => {
    setPanel(null);
    requestAnimationFrame(() => panelTrigger.current?.focus());
  };
  useEffect(() => { if (panel) panelHeading.current?.focus({ preventScroll: true }); }, [panel]);
  const [expandedInput, setExpandedInput] = useState(false);
  const [longInput, setLongInput] = useState(false);
  const expandedDialog = useRef(null);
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
  const [requests] = useState(createChatRequestGate);
  const historyEpoch = useRef(0), selectingImages = useRef(false);
  const [images, setImages] = useState([]), [imageLimits, setImageLimits] = useState(null), [readingImages, setReadingImages] = useState(false);
  const [deleting, setDeleting] = useState(null), [notice, setNotice] = useState("");
  const scrollRef = useRef(null), lastMessageRef = useRef(null), requestRef = useRef(null), inputRef = useRef(null);
  const active = conversations.find((c) => c.conversation_id === conversationId);
  const proposals = messages.flatMap((m) => m.proposals || []);
  const currentSourceMessage = sourceMessage || [...messages].reverse().find(message => message.legal_sources?.length);

  useEffect(() => {
    let cancelled = false;
    fetchChatImageLimits().then(value => { if (!cancelled) setImageLimits(value); }).catch(err => { if (!cancelled) setError(err.message); });
    return () => { cancelled = true; };
  }, []);

  const chooseImages = async event => {
    const files = Array.from(event.target.files || []);
    event.target.value = "";
    if (!files.length || selectingImages.current) return;
    selectingImages.current = true; setReadingImages(true);
    const epoch = historyEpoch.current;
    try {
      validateChatImages(files, images.length, imageLimits);
      const added = await Promise.all(files.map(readChatImage));
      if (epoch === historyEpoch.current) { setImages(items => [...items, ...added]); setError(""); }
    } catch (err) { if (epoch === historyEpoch.current) setError(err.message); }
    finally { selectingImages.current = false; setReadingImages(false); }
  };

  useLayoutEffect(() => {
    const element = inputRef.current;
    let frame;
    const resize = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        element.style.overflowY = "hidden";
        element.style.height = "auto";
        const style = getComputedStyle(element);
        const limit = Math.max(parseFloat(style.minHeight), parseFloat(style.maxHeight));
        const height = element.scrollHeight;
        element.style.height = `${Math.min(height, limit)}px`;
        element.style.overflowY = height > limit ? "auto" : "hidden";
        setLongInput(height > limit);
      });
    };
    const observer = new ResizeObserver(resize);
    observer.observe(element);
    window.addEventListener("resize", resize);
    resize();
    return () => { cancelAnimationFrame(frame); observer.disconnect(); window.removeEventListener("resize", resize); };
  }, [input]);

  useEffect(() => {
    let cancelled = false;
    const epoch = historyEpoch;
    fetchConversations(contractId).then((res) => {
      if (cancelled) return;
      setConversations(res.conversations);
      if (!res.conversations.length) setLoading(false);
      setConversationId((id) => res.conversations.some((c) => c.conversation_id === id) ? id : res.conversations[0]?.conversation_id || "");
    }).catch((err) => { if (!cancelled) { setError(err.message); setLoading(false); } });
    return () => { cancelled = true; epoch.current++; requests.invalidate(); requestRef.current = null; };
  }, [contractId, requests]);
  useEffect(() => {
    if (!conversationId) return;
    let cancelled = false;
    const epoch = historyEpoch.current;
    fetchChatHistory(contractId, conversationId).then((res) => { if (!cancelled && epoch === historyEpoch.current) { setMessages(historyMessages(res.messages || [], res.transitions || [])); setLoadedConversationId(conversationId); } })
      .catch((err) => { if (!cancelled) setError(err.message); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [contractId, conversationId]);
  useEffect(() => {
    const feed = scrollRef.current, lastMessage = lastMessageRef.current;
    if (!feed) return;
    // Keep the beginning of the latest answer visible.
    feed.scrollTo({ top: lastMessage ? feed.scrollTop + lastMessage.getBoundingClientRect().top - feed.getBoundingClientRect().top : 0, behavior: "instant" });
  }, [messages.length]);
  useEffect(() => { onConversationChange?.(conversationId); }, [conversationId, onConversationChange]);
  useEffect(() => {
    if (!expandedInput) return;
    const element = expandedDialog.current;
    element.showModal();
    return () => element.close();
  }, [expandedInput]);

  const switchConversation = (id) => {
    if (id === conversationId || requests.pending || busy || selectingImages.current) return;
    historyEpoch.current++;
    setPanel(null); setSourceMessage(null);
    setConversationId(id); setMessages([]);
    // Keep the draft when the first conversation is created.
    if (conversationId) { setImages([]); setInput(""); }
    setLoadedConversationId(""); setLoading(Boolean(id)); setError("");
  };
  const send = async () => {
    const draft = input.trim();
    if ((!draft && !images.length) || busy || loading || selectingImages.current || deleting || !conversationId || loadedConversationId !== conversationId) return;
    const controller = requests.begin();
    if (!controller) return;
    historyEpoch.current++;
    requestRef.current = controller;
    const current = () => requests.owns(controller);
    const sentImages = images;
    setExpandedInput(false);
    const question = discussionQuestion(draft || "Hãy đọc và đối chiếu nội dung trong các ảnh đính kèm.", discussion?.excerpt);
    setBusy(true); setError(""); setNotice(""); setInput(""); setStatus("Đang đối chiếu hợp đồng và pháp luật…");
    setImages([]);
    setMessages((items) => [...items, { role: "user", text: question, images: sentImages, message_id: crypto.randomUUID() }]);
    let final;
    try {
      await streamChat(contractId, question, provider, (event, data) => {
        if (!current()) return;
        if (event === "step") setStatus(data.label);
        if (event === "done") final = data;
      }, { images: sentImages, conversation_id: conversationId, version_id: discussion?.version_id || versionId, report_context: discussion ? { report_id: discussion.report_id, item_id: discussion.item_id } : null }, controller.signal);
      if (!current()) return;
      if (!final || typeof final.answer !== "string") throw new Error("Không nhận được câu trả lời hoàn chỉnh. Vui lòng tải lại lịch sử.");
      setMessages((items) => [...items, { ...final, role: "assistant", text: final.answer }]);
      const epoch = historyEpoch.current;
      fetchConversations(contractId).then((res) => {
        if (epoch === historyEpoch.current) setConversations(res.conversations);
      }).catch((err) => {
        if (epoch === historyEpoch.current) setNotice(`Câu trả lời đã hoàn tất. Không làm mới được danh sách hội thoại: ${err.message}`);
      });
    } catch (err) {
      if (current()) {
        setError(err.message);
        // Keep optimistic messages and the next draft; a recovery read must never replace them.
      }
    } finally { if (current()) { requests.finish(controller); requestRef.current = null; setBusy(false); setStatus(""); } }
  };
  const applied = async (result) => {
    onClearDiscussion?.(); onApplied?.(result);
    setMessages((items) => [...items.map((m) => ({ ...m, proposals: (m.proposals || []).map((p) => result.applied_proposal_ids?.includes(p.proposal_id) ? { ...p, applied_version_id: result.version_id } : p) })), { role: "system", text: "Đã tạo bản mới từ các thay đổi bạn duyệt. Báo cáo mới tiếp tục thể hiện các rủi ro còn lại.", report_id: result.report_id }]);
    try { const res = await fetchConversations(contractId); setConversations(res.conversations); } catch (err) { setError(err.message); }
  };

  const history = <>
      <div className="border-b border-rule pb-3">
        <div className="flex flex-col gap-2">
          <button type="button" className="workspace-action w-full" disabled={busy || loading || readingImages || Boolean(deleting)} onClick={() => setCreating(true)}><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Cuộc trò chuyện mới">add</span><span className="action-label">Cuộc trò chuyện mới</span></button>
        </div>
      </div>
      <nav aria-label="Lịch sử trò chuyện" className="mt-4">
        <p className="mb-2 text-xs font-medium text-ink-muted">Cuộc trò chuyện</p>
        <div className="max-h-40 space-y-1 overflow-y-auto md:max-h-72">
          {!conversations.length && <p className="py-2 text-sm text-ink-muted">Chưa có cuộc trò chuyện</p>}
          {conversations.map(c => <div key={c.conversation_id} className="flex items-center gap-1"><button type="button" disabled={busy || Boolean(deleting) || readingImages}
            aria-current={conversationId === c.conversation_id ? "true" : undefined}
            onClick={() => { switchConversation(c.conversation_id); onHistoryNavigate?.(); }}
            className={`w-full rounded-lg border px-3 py-3 text-left disabled:opacity-50 ${conversationId === c.conversation_id ? "border-quiet/15 bg-white text-quiet shadow-sm" : "border-transparent text-ink hover:bg-paper-raised"}`}>
            <span className="block line-clamp-2 break-words text-xs font-medium leading-[1.6]" title={c.title}>{conversationTitle(c.title)}</span>
            <span className="mt-1 block text-xs text-ink-faint tabular-nums">{formatDate(c.updated_at, true)}</span>
          </button><button type="button" disabled={busy || readingImages || Boolean(deleting)} aria-label={`Xóa cuộc hội thoại ${conversationTitle(c.title)}`} onClick={() => setDeleting(c)} className="workspace-action is-ghost is-icon text-stamp"><span className="material-symbols-outlined" aria-hidden="true">delete</span></button></div>)}
        </div>
      </nav>
      {discussion && <section className="mt-4 border-t border-rule pt-4">
        <p className="text-xs font-medium text-ink-muted">Vấn đề từ báo cáo</p>
        <p className="mt-2 text-sm font-semibold leading-[1.6] text-ink break-words">{reportText(discussion.title)}</p>
        <details open className="content-detail mt-2 text-xs text-ink-muted">
          <summary>Nội dung đối chiếu</summary>
          <p className="mt-1 max-h-40 overflow-y-auto whitespace-pre-wrap break-words leading-[1.6]">{reportText(discussion.excerpt || discussion.prompt)}</p>
        </details>
        <div className="mt-1 flex flex-wrap gap-x-4">
          <button type="button" className="workspace-action is-ghost" disabled={busy} onClick={() => onOpenReport(discussion)}><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Về báo cáo ↗">description</span><span className="action-label">Về báo cáo ↗</span></button>
          <button type="button" className="workspace-action is-ghost" disabled={busy} onClick={onClearDiscussion}><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Bỏ ngữ cảnh">close</span><span className="action-label">Bỏ ngữ cảnh</span></button>
        </div>
      </section>}
    </>;
  return <div className={`discussion-workspace flex min-h-0 flex-1 w-full overflow-hidden bg-paper-raised ${historyTargets.length ? "flex-col" : "flex-col md:flex-row"}`}>
    {deleting && <DeleteConfirmation title="Xóa cuộc hội thoại" name={conversationTitle(deleting.title)} warning="Cuộc hội thoại sẽ bị ẩn khỏi lịch sử. Các phiên bản hợp đồng và báo cáo đã tạo vẫn được giữ." onClose={() => setDeleting(null)} onConfirm={async () => {
      if (requests.pending || busy) throw new Error("Chờ câu trả lời hoàn tất trước khi xóa.");
      await deleteConversation(contractId, deleting.conversation_id);
      setConversations(items => items.filter(item => item.conversation_id !== deleting.conversation_id));
      if (deleting.conversation_id === conversationId) { switchConversation(""); onClearDiscussion?.(); }
      setNotice("Đã xóa cuộc hội thoại.");
    }} />}
    {historyTargets.length ? historyTargets.map((target, index) => createPortal(history, target, `history-${index}`)) : <aside className="min-h-0 min-w-0 max-h-[30dvh] overflow-y-auto border-b border-rule bg-paper p-3 md:w-60 md:shrink-0 md:max-h-none md:border-b-0 md:border-r">{history}</aside>}
    <div className={`chat-work-area ${panel ? "has-panel" : ""}`}>
    <div className="chat-main flex flex-1 min-h-0 min-w-0 flex-col">
      <header className="chat-toolbar flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-rule px-4 py-2.5 sm:px-5">
        <h2 className="min-w-0 flex-1 truncate text-sm font-semibold text-ink" title={active?.title}>{messages.length ? conversationTitle(active?.title) : "Đối chiếu & chỉnh sửa"}</h2>
        {active && <span className="shrink-0 text-xs text-ink-faint">{sides[active.perspective] || "Trung lập"}</span>}
        <button type="button" className="workspace-action" aria-expanded={panel === "proposals"} aria-controls="chat-review-panel" onClick={(event) => panel === "proposals" ? closePanel() : openPanel("proposals", event)}><span className="material-symbols-outlined" aria-hidden="true">edit_note</span>Soạn sửa<span className="workspace-count">{proposals.filter(p => !p.applied_version_id).length}</span></button>
      </header>
      <div ref={scrollRef} className="chat-feed flex flex-1 min-h-0 overflow-y-auto px-4 py-5 sm:px-5">
        <div className="mx-auto w-full max-w-[56rem] space-y-4 text-sm leading-[1.6]">
        {loading ? <p role="status" className="py-4 text-sm text-ink-muted">Đang tải lịch sử…</p> : !messages.length && <div className="w-full py-2 sm:py-4">
          <span className="mb-3 inline-flex h-11 w-11 items-center justify-center rounded-lg border border-quiet/15 bg-quiet-soft text-quiet" aria-hidden="true"><span className="material-symbols-outlined">rate_review</span></span>
          <p className="mb-2 text-xs font-medium tracking-wide text-quiet">THẢO LUẬN HỢP ĐỒNG</p>
          <h3 className="text-lg sm:text-xl font-semibold leading-snug tracking-tight text-ink">{discussion ? "Cùng làm rõ phương án sửa" : "Bắt đầu từ điều bạn muốn làm rõ"}</h3>
          <p className="mt-2 max-w-3xl text-sm leading-[1.6] text-ink-muted">{discussion ? "Trích đoạn từ báo cáo được đính kèm bên dưới. Bạn có thể chỉnh câu hỏi trước khi gửi." : "Hỏi về một điều khoản hoặc đưa câu chữ cần sửa. Câu trả lời sẽ được đối chiếu với hợp đồng và căn cứ pháp luật."}</p>
          {!conversationId && <button type="button" disabled={busy || readingImages} className="workspace-action is-primary mt-4" onClick={() => setCreating(true)}><span className="material-symbols-outlined" aria-hidden="true">add</span>Bắt đầu cuộc trò chuyện</button>}
          {!discussion && conversationId && <div className="mt-4 border-t border-rule pt-3">
            <p className="mb-2 text-xs text-ink-faint">Gợi ý bắt đầu</p>
            <div className="grid gap-2 xl:grid-cols-3">{starters.map(prompt => <button key={prompt} type="button" disabled={busy || !conversationId} onClick={() => { setInput(prompt); inputRef.current?.focus(); }} className="group flex min-h-11 w-full items-start justify-between gap-3 rounded-lg border border-rule p-3 text-left text-sm leading-[1.6] text-ink-muted transition-colors hover:bg-paper hover:text-quiet disabled:opacity-50"><span>{prompt}</span><span aria-hidden="true" className="text-ink-faint group-hover:text-quiet">↗</span></button>)}</div>
          </div>}
        </div>}

      {messages.map((m, index) => m.role === "user" ? <div key={m.message_id || index} ref={index === messages.length - 1 ? lastMessageRef : null} className="chat-user ml-auto w-fit max-w-[90%] sm:max-w-[80%] rounded-2xl"><UserMessageText text={m.text} />
        {m.images?.length > 0 && <div className="mt-2 flex flex-wrap gap-2">{m.images.map((image, i) => <img key={i} src={image.data_url} alt={image.name} className="h-24 w-24 rounded-lg border border-rule object-contain" />)}</div>}
        <button type="button" disabled={busy || loading || readingImages} className="workspace-action is-ghost mt-1" onClick={() => { setInput(m.text); setImages(m.images || []); inputRef.current?.focus(); }}>Chỉnh sửa và gửi lại</button>
      </div> : m.role === "system" ? <div key={index} ref={index === messages.length - 1 ? lastMessageRef : null} className="flex flex-col items-start gap-2 border-l-2 border-rule-strong pl-3 sm:flex-row sm:items-center sm:justify-between">
        <p role="status" className="min-w-0 text-xs leading-[1.6] text-ink-muted">{m.text}</p>
        {m.report_id && <button type="button" className="workspace-action" onClick={() => onOpenReport({ report_id: m.report_id })}>Xem báo cáo mới</button>}
      </div> : <article key={m.message_id || index} ref={index === messages.length - 1 ? lastMessageRef : null} className="chat-assistant min-w-0 space-y-2 py-2">
        <p className="chat-author"><span className="material-symbols-outlined" aria-hidden="true">balance</span>ContractLens<span>Đối chiếu hợp đồng</span></p>
        {m.version_id && <p className="text-xs text-ink-muted">Phiên bản đối chiếu: {m.version_id === versionId ? "bản hiện hành" : m.version_id.slice(0, 8)}</p>}
        {m.report_context?.report_id && <button className="workspace-action is-ghost" onClick={() => onOpenReport(m.report_context)}><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Về mục báo cáo nguồn">description</span><span className="action-label">Về mục báo cáo nguồn</span></button>}
        <ChatAnswer text={m.text} />
        {m.source_clauses?.length > 0 && <p className="text-xs text-ink-muted">Điều hợp đồng đã đối chiếu: {m.source_clauses.join(", ")}</p>}
        <div className="chat-answer-tools">
          {m.proposals?.length > 0 && <button type="button" className="workspace-action" aria-controls="chat-review-panel" onClick={(event) => openPanel("proposals", event)}><span className="material-symbols-outlined" aria-hidden="true">edit_note</span>Xem {m.proposals.length} đề xuất sửa<span aria-hidden="true">↗</span></button>}
          {m.legal_sources?.length > 0 && <button type="button" className="workspace-action is-ghost" aria-controls="chat-review-panel" onClick={(event) => openPanel("sources", event, m)}><span className="material-symbols-outlined" aria-hidden="true">account_tree</span>Tra cứu căn cứ</button>}
          <CopyButton text={m.text} label="Sao chép câu trả lời" className="ml-auto" />
        </div>
      </article>)}
      </div>
    </div>
    <footer className="chat-composer shrink-0 px-4 pb-2 pt-2 sm:px-5">
      <div className="mx-auto w-full max-w-[56rem] space-y-2">
        {error && <p role="alert" className="workspace-note is-error"><span className="material-symbols-outlined" aria-hidden="true">error</span><span>{error}</span></p>}
        {notice && <p role="status" className="workspace-note">{notice}</p>}
        {status && <p role="status" className="workspace-note"><span className="material-symbols-outlined" aria-hidden="true">hourglass_top</span><span>{status}</span></p>}
        {busy && <p className="text-xs text-ink-muted">Bạn có thể soạn tin tiếp theo. Chờ phản hồi hoàn tất trước khi gửi, chuyển hoặc xóa cuộc hội thoại.</p>}
        {readingImages && <p role="status" className="workspace-note">Đang đọc ảnh…</p>}
        {images.length > 0 && <div aria-label="Ảnh đã chọn" className="flex gap-2 overflow-x-auto">{images.map((image, index) => <div key={index} className="relative shrink-0 rounded-lg border border-rule p-1"><img src={image.data_url} alt={image.name} className="h-24 w-24 object-contain" /><button type="button" disabled={readingImages} aria-label={`Xóa ảnh ${image.name}`} className="workspace-action is-ghost min-h-11" onClick={() => setImages(items => items.filter((_, i) => i !== index))}><span className="material-symbols-outlined" aria-hidden="true">close</span>Xóa ảnh</button></div>)}</div>}
        {discussion?.excerpt && <section aria-label="Trích đoạn đính kèm" className="workspace-attachment">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="text-xs font-medium text-ink-faint">Đính kèm từ báo cáo</p>
              <p className="mt-1 break-words text-xs font-semibold text-ink">{reportText(discussion.title)}</p>
            </div>
            <button type="button" disabled={busy} onClick={onClearDiscussion} className="workspace-action is-ghost"><span className="material-symbols-outlined button-icon" aria-hidden="true" title="Bỏ đính kèm">link_off</span><span className="action-label">Bỏ đính kèm</span></button>
          </div>
          <details className="content-detail text-xs text-ink-muted">
            <summary>Trích đoạn đính kèm</summary>
            <blockquote className="max-h-40 overflow-y-auto whitespace-pre-wrap break-words border-l-2 border-rule-strong pl-3 pb-2 leading-[1.6]">{reportText(discussion.excerpt)}</blockquote>
          </details>
        </section>}
        <div className="chat-input">
          <label htmlFor="discussion-input" className="sr-only">Câu hỏi hoặc câu chữ muốn sửa</label>
          <textarea id="discussion-input" ref={inputRef} aria-label="Nội dung thảo luận" placeholder="Nhập câu hỏi…"
            className="block w-full min-w-0 resize-none min-h-11 max-h-[20dvh] border-0 bg-transparent px-3 py-2 text-base text-ink leading-[1.6] focus-visible:outline-none disabled:opacity-50"
            rows={1} spellCheck={false} value={input} disabled={loading} onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }} />
          <div className="chat-send-row flex items-end gap-1">
            <label className="workspace-action is-ghost is-icon cursor-pointer has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-quiet has-[:focus-visible]:outline-offset-2" title="Thêm ảnh PNG hoặc JPEG"><span className="material-symbols-outlined" aria-hidden="true">add_photo_alternate</span><span className="sr-only">Thêm ảnh PNG hoặc JPEG</span><input aria-label="Thêm ảnh PNG hoặc JPEG" type="file" accept="image/png,image/jpeg" multiple disabled={!imageLimits || readingImages || loading} onChange={chooseImages} className="sr-only" /></label>
            {longInput && <button type="button" aria-label="Mở rộng ô nhập" title="Mở rộng ô nhập" onClick={() => setExpandedInput(true)} disabled={loading} className="workspace-action is-ghost is-icon"><span className="material-symbols-outlined" aria-hidden="true">open_in_full</span></button>}
            <button type="button" aria-label={busy ? "Đang phản hồi, vui lòng chờ" : "Gửi thảo luận"} className="workspace-action is-primary is-icon"
              disabled={busy || loading || readingImages || Boolean(deleting) || (!input.trim() && !images.length) || !conversationId} onClick={send}><span className="material-symbols-outlined button-icon" aria-hidden="true" title={busy ? "Đang phản hồi" : "Gửi"}>{busy ? "hourglass_top" : "arrow_upward"}</span></button>
          </div>
        </div>
        <div className="composer-hints"><span className="hidden sm:inline">Enter để gửi · Shift + Enter để xuống dòng</span><span><span className="material-symbols-outlined" aria-hidden="true">verified_user</span>Chỉ áp dụng khi bạn xác nhận</span></div>
        {imageLimits && <p className="text-xs text-ink-faint">PNG/JPEG · tối đa {imageLimits.max_count} ảnh · {imageLimits.max_bytes / 1024 / 1024} MB/ảnh</p>}
      </div>
    </footer>
    </div>
    <aside id="chat-review-panel" className="chat-review-panel" hidden={!panel} aria-labelledby="review-panel-heading" onKeyDown={(event) => { if (event.key === "Escape") { event.stopPropagation(); closePanel(); } }}>
      <header className="review-panel-header">
        <div><p className="workspace-eyebrow">BÀN LÀM VIỆC</p><h3 id="review-panel-heading" ref={panelHeading} tabIndex={-1}>{panel === "sources" ? "Căn cứ đối chiếu" : "Soạn sửa điều khoản"}</h3></div>
        <button type="button" className="workspace-action is-ghost is-icon" aria-label="Đóng bảng thông tin" onClick={closePanel}><span className="material-symbols-outlined" aria-hidden="true">close</span></button>
      </header>
      <nav className="review-panel-nav" aria-label="Công cụ rà soát">
        <button type="button" aria-pressed={panel === "proposals"} onClick={() => setPanel("proposals")}>Soạn sửa <span className="workspace-count">{proposals.length}</span></button>
        <button type="button" aria-pressed={panel === "sources"} onClick={() => setPanel("sources")}>Căn cứ pháp luật</button>
      </nav>
      <div className="review-panel-body">
        <div hidden={panel !== "proposals"}>
          {!proposals.length && <div className="review-empty"><span className="material-symbols-outlined" aria-hidden="true">edit_document</span><h4>Chưa có đề xuất sửa</h4><p>Hỏi cách sửa một điều khoản trong hội thoại. Các đề xuất sẽ được tập hợp tại đây để bạn chỉnh, kiểm tra và áp dụng.</p></div>}
          {!loading && <ProposalReview key={conversationId} proposals={proposals} contractId={contractId} conversationId={conversationId} provider={provider} busy={busy} setBusy={setBusy} onApplied={applied} />}
        </div>
        {panel === "sources" && <section className="review-sources">
          <h4>Nguồn pháp luật đối chiếu</h4>
          <p>{sourceMessage ? "Nguồn của lượt trả lời bạn đã chọn." : "Nguồn từ lượt trả lời gần nhất có trích dẫn."}</p>
          {currentSourceMessage ? <>
            <div className="source-evidence-list">{sourceCitations(currentSourceMessage.legal_sources).map((cite, index) => <div key={index} className="source-evidence-card"><CiteBlock cite={cite} defaultExpanded /></div>)}</div>
            {sourcePaths(currentSourceMessage.legal_sources).length > 0 && <details className="content-detail source-graph"><summary>Quan hệ giữa các căn cứ</summary><p className="workspace-hint mb-3">Hiển thị tối đa 12 nguồn. Quan hệ mở rộng phục vụ tra cứu.</p><ProvisionGraph paths={sourcePaths(currentSourceMessage.legal_sources)} /></details>}
          </> : <p className="review-empty">Cuộc trò chuyện này chưa có nguồn pháp luật để đối chiếu.</p>}
        </section>}
      </div>
    </aside>
    </div>
    <dialog ref={expandedDialog} aria-labelledby="expanded-input-title" onCancel={event => { event.preventDefault(); setExpandedInput(false); }} className="m-auto h-[85dvh] max-h-[calc(100dvh_-_2rem)] w-[calc(100%_-_2rem)] max-w-4xl rounded-xl border border-rule bg-paper-raised p-4 text-ink shadow-soft backdrop:bg-ink/40 sm:p-5">
      <div className="flex h-full min-h-0 flex-col gap-3">
        <div className="flex items-center justify-between gap-3">
          <h2 id="expanded-input-title" className="text-base font-semibold">Soạn nội dung thảo luận</h2>
          <button type="button" aria-label="Thu gọn ô nhập" title="Thu gọn ô nhập" onClick={() => setExpandedInput(false)} className="workspace-action is-ghost is-icon"><span className="material-symbols-outlined" aria-hidden="true">close_fullscreen</span></button>
        </div>
        <textarea aria-label="Nội dung thảo luận mở rộng" autoFocus value={input} onChange={event => setInput(event.target.value)} disabled={loading} placeholder="Nhập câu hỏi hoặc câu chữ hợp đồng…" className="min-h-0 w-full flex-1 resize-none rounded-lg border border-rule bg-transparent p-3 text-base leading-[1.6]" />
        <div className="flex items-center justify-between gap-3">
          <p className="text-xs text-ink-faint">Enter để xuống dòng. Thu gọn vẫn giữ nội dung.</p>
          <button type="button" aria-label="Gửi nội dung mở rộng" disabled={busy || loading || readingImages || Boolean(deleting) || (!input.trim() && !images.length) || !conversationId} onClick={send} className="workspace-action is-primary"><span className="material-symbols-outlined" aria-hidden="true">arrow_upward</span>Gửi</button>
        </div>
      </div>
    </dialog>
    {creating && <DiscussionPicker contractId={contractId} onClose={() => setCreating(false)} onOpen={(id, _context, created) => {
      setConversations(items => [created, ...items]);
      onClearDiscussion?.(); switchConversation(id); setCreating(false); onHistoryNavigate?.();
    }} />}
  </div>;
}
