import ReportInfo from "./ReportInfo";

export default function ExecutiveSummary({ criticalCount, warningCount, infoCount = 0, requiredCount = 0, uncheckedCount = 0, clauseCount = 0, onFilter }) {
  const needsAttention = criticalCount + warningCount + requiredCount + uncheckedCount > 0;
  const verdict = criticalCount > 0 ? "Có vấn đề cần xử lý trước khi chốt hợp đồng" : needsAttention ? "Cần làm rõ thêm trước khi chốt hợp đồng" : "Chưa phát hiện vấn đề trong phần đã rà soát";
  const priorities = [
    { count: criticalCount, unit: "nhóm", label: "Nghiêm trọng", detail: "Ưu tiên đọc và trao đổi cách sửa trước.", filter: "critical", color: "text-stamp", bg: "bg-stamp-soft" },
    { count: warningCount, unit: "nhóm", label: "Cần chú ý", detail: "Kiểm tra để hiểu và hạn chế rủi ro.", filter: "warning", color: "text-caution", bg: "bg-caution-soft" },
    { count: requiredCount, label: "Thông tin đối chiếu", detail: "Bổ sung phần thiếu hoặc xác minh lại.", filter: "required", color: "text-quiet", bg: "bg-quiet-soft" },
    { count: infoCount, label: "Góp ý", detail: "Xem đề xuất cải thiện và bổ sung không bắt buộc.", filter: "info", color: "text-quiet", bg: "bg-quiet-soft" },
  ];
  return <section className="mb-6 border-b border-rule pb-6" aria-labelledby="exec-summary-title">
    <p className="meta-text text-quiet mb-2">BÁO CÁO RÀ SOÁT HỢP ĐỒNG</p>
    <div className="flex items-start gap-1">
      <h1 id="exec-summary-title" className="min-w-0 text-xl sm:text-2xl font-semibold leading-tight text-ink">{verdict}</h1>
      <ReportInfo label="Thông tin về báo cáo">
        <p>Đã nhận diện {clauseCount} điều khoản. Cảnh báo được gom theo điều khoản; mỗi nhóm có thể gồm nhiều vấn đề. Thông tin còn thiếu nằm trong mục “Thông tin đối chiếu”.</p>
        <p className="mt-2">Kết quả AI chỉ hỗ trợ rà soát, không phải tư vấn pháp lý chính thức và chưa xác nhận hợp đồng an toàn để ký. Hãy đối chiếu quy định hiện hành và hỏi chuyên gia trước khi quyết định.</p>
      </ReportInfo>
    </div>
    <div className="mt-5 grid gap-2 sm:grid-cols-2 xl:grid-cols-4 sm:gap-3">
      {priorities.map((item) => {
        const content = <>
          <span className={`text-[1.75rem] font-semibold tabular-nums leading-none ${item.count > 0 ? item.color : "text-ink-faint"}`}>{item.count}</span>
          <span className="min-w-0 flex-1">
            <span className={`block text-sm font-semibold ${item.count > 0 ? item.color : "text-ink-muted"}`}>{item.label}</span>
            <span className="block mt-1 text-xs text-ink-muted">{item.count > 0 ? item.detail : "Chưa ghi nhận"}</span>
          </span>
          {item.count > 0 && <span className={item.color} aria-hidden="true">→</span>}
        </>;
        const className = `flex min-w-0 items-center gap-4 rounded-lg border border-rule px-4 py-4 text-left ${item.count > 0 ? item.bg + " hover:border-quiet/40" : "bg-paper-raised"} focus-visible:outline-offset-4`;
        return item.count > 0 ? item.href ? <a key={item.label} href={item.href} className={className}>{content}</a> : <button type="button" key={item.label} onClick={() => onFilter?.(item.filter)} className={className}>{content}</button> : <div key={item.label} className={className}>{content}</div>;
      })}
    </div>
    {uncheckedCount > 0 && <p role="status" className="mt-4 text-sm text-caution font-medium">Còn {uncheckedCount} điều khoản chưa kiểm được. Chọn “Phân tích lại” để kiểm tra tiếp.</p>}
  </section>;
}
