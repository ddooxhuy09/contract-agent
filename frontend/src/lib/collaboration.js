import { citationHeading, normalizeRiskView } from "./riskDisplay.js";

export const canCreateConversation = (conversationId, messages, pending) =>
  !pending && (!conversationId || messages.length > 0);

export const discussionQuestion = (input, excerpt) =>
  [input.trim(), excerpt?.trim() ? `Trích đoạn đính kèm:\n${excerpt.trim()}` : ""].filter(Boolean).join("\n\n");

export function reportDiscussion(item, analysis) {
  const clause = (analysis.clauses || []).find(clause => `Điều ${clause.clause_number}` === item.clause_ref);
  const view = normalizeRiskView(item, clause);
  const title = item.title || item.label || item.noi_dung || item.clause_ref || "Nội dung bắt buộc";
  const sources = [...view.citations, ...view.findings.flatMap(finding => finding.citations)];
  const lines = [
    `${item.clause_ref || "Mục báo cáo"}: ${title}`,
    view.originalClause && `Trong hợp đồng:\n${view.originalClause}`,
    item.issue && `Nhận xét:\n${item.issue}`,
    view.reasons.length && `Lý do:\n${view.reasons.join("\n")}`,
    view.impact.length && `Hậu quả:\n${view.impact.join("\n")}`,
    ...(item.findings || []).map(finding => `${finding.title}: ${finding.reason}${finding.violated_text ? `\nTrích hợp đồng: ${finding.violated_text}` : ""}`),
    item.con_thieu?.length && `Nội dung bổ sung:\n${item.con_thieu.join("\n")}`,
    item.can_xac_minh?.length && `Cần xác minh:\n${item.can_xac_minh.join("\n")}`,
    item.da_co?.length && `Đã ghi nhận:\n${item.da_co.join("\n")}`,
    (item.note || item.ghi_chu),
    item.can_cu && `Đối chiếu: ${item.can_cu}`,
    ...sources.map(cite => `Đối chiếu: ${citationHeading(cite)}${cite.quote ? `\n${cite.quote}` : ""}`),
    view.actions.length && `Đề xuất:\n${view.actions.join("\n")}`,
    view.revisedClause && `Câu chữ gợi ý:\n${view.revisedClause}`,
  ].filter(Boolean);
  return { report_id: analysis.report_id, version_id: analysis.version_id, item_id: item.item_id, title,
    prompt: `Tôi muốn thảo luận và tìm phương án sửa cho ${item.clause_ref || title}.`, excerpt: lines.join("\n\n") };
}

export const historyMessages = (items, transitions = []) => [
  ...items.map((item) => ({ ...item, role: "pair" })),
  ...transitions.map((item) => ({ ...item, role: "system", text: "Đã tạo phiên bản hợp đồng mới từ các thay đổi được duyệt. Mở báo cáo để xem rủi ro còn lại." })),
].sort((a, b) => (Date.parse(a.created_at) || 0) - (Date.parse(b.created_at) || 0))
  .flatMap((item) => item.role === "pair" ? [{ role: "user", text: item.question, images: item.images || [], message_id: item.message_id ? `${item.message_id}:question` : undefined }, { ...item, role: "assistant", text: item.answer }] : [item]);

export function sourcePaths(sources = []) {
  // An aggregated article cites the article, not just its first stored khoản.
  return [...new Set(sources.map((source) => source.evidence_paths?.length > 1
    ? source.path?.match(/^.*?\.D\d+(?=\.|$)/)?.[0] || source.path
    : source.path).filter(Boolean))].slice(0, 12);
}

export function sourceCitations(sources = []) {
  return sources.map((source, index) => ({
    title: source.title || source.doc_number || "Nguồn pháp luật",
    docNumber: source.doc_number,
    article: source.article == null ? undefined : String(source.article),
    clause: source.clause == null ? undefined : String(source.clause),
    point: source.point == null ? undefined : String(source.point),
    quote: source.quote, evidencePath: source.path,
    deepLink: source.deep_link, sourceUrl: source.source_url,
    sourceNumber: index + 1,
  }));
}
