export const historyMessages = (items, transitions = []) => [
  ...items.map((item) => ({ ...item, role: "pair" })),
  ...transitions.map((item) => ({ ...item, role: "system", text: "Đã tạo phiên bản hợp đồng mới từ các thay đổi được duyệt. Mở báo cáo để xem rủi ro còn lại." })),
].sort((a, b) => (Date.parse(a.created_at) || 0) - (Date.parse(b.created_at) || 0))
  .flatMap((item) => item.role === "pair" ? [{ role: "user", text: item.question }, { ...item, role: "assistant", text: item.answer }] : [item]);

export function sourcePaths(sources = []) {
  // An aggregated article cites the article, not just its first stored khoản.
  return [...new Set(sources.map((source) => source.evidence_paths?.length > 1
    ? source.path?.match(/^.*?\.D\d+(?=\.|$)/)?.[0] || source.path
    : source.path).filter(Boolean))].slice(0, 12);
}
