export default function ExecutiveSummary({ criticalCount, warningCount, requiredCount = 0, uncheckedCount = 0, clauseCount = 0, onFilter }) {
  const needsAttention = criticalCount + warningCount + requiredCount + uncheckedCount > 0;
  const verdict = criticalCount > 0 ? "Có vấn đề cần xử lý trước khi chốt hợp đồng" : needsAttention ? "Cần làm rõ thêm trước khi chốt hợp đồng" : "Chưa phát hiện vấn đề trong phần đã rà soát";
  const priorities = [
    { count: criticalCount, unit: "nhóm", label: "Nghiêm trọng", detail: "Ưu tiên đọc và trao đổi cách sửa trước.", filter: "critical", color: "text-stamp", bg: "bg-stamp-soft" },
    { count: warningCount, unit: "nhóm", label: "Cần chú ý", detail: "Kiểm tra để hiểu và hạn chế rủi ro.", filter: "warning", color: "text-caution", bg: "bg-caution-soft" },
    { count: requiredCount, label: "Thông tin cần đối chiếu", detail: "Bổ sung phần thiếu hoặc xác minh lại.", href: "#required-content", color: "text-quiet", bg: "bg-quiet-soft" },
  ];
  return <section className="mb-section-gap" aria-labelledby="exec-summary-title">
    <p className="meta-text text-quiet mb-2">BÁO CÁO RÀ SOÁT HỢP ĐỒNG</p>
    <h1 id="exec-summary-title" className="text-[1.5rem] sm:text-[1.875rem] font-semibold leading-tight text-ink max-w-3xl">{verdict}</h1>
    <p className="mt-3 text-ink-muted text-sm leading-relaxed max-w-3xl">Đọc các vấn đề bên dưới để biết điều khoản nào cần chú ý, ảnh hưởng đến bạn ra sao và có thể sửa thế nào. Các mục nghiêm trọng được xếp trước.</p>
    <div className="mt-5 grid sm:grid-cols-3 gap-3">
      {priorities.map((item) => {
        const content = <>
          <div className="flex items-center gap-3 sm:block">
            <span className="shrink-0 w-14 sm:w-auto text-2xl font-semibold tabular-nums text-ink sm:my-2">
              {item.count}<span className="block sm:inline text-xs sm:text-sm font-normal text-ink-muted sm:ml-2">{item.unit || "mục"}</span>
            </span>
            <span className="min-w-0 flex-1">
              <span className={`block text-sm sm:text-xs font-semibold ${item.color}`}>{item.label}</span>
              <span className="block text-sm text-ink-muted leading-relaxed mt-1">{item.detail}</span>
            </span>
            {item.count > 0 && <span className={`sm:hidden ${item.color}`} aria-hidden="true">→</span>}
          </div>
          {item.count > 0 && <span className={`sr-only sm:not-sr-only sm:block text-sm font-semibold sm:mt-3 ${item.color}`}>Xem chi tiết →</span>}
        </>;
        const className = `rounded-xl border border-rule p-3 sm:p-4 text-left ${item.bg} focus-visible:outline-offset-4`;
        return item.count > 0 ? item.href ? <a key={item.label} href={item.href} className={className}>{content}</a> : <button type="button" key={item.label} onClick={() => onFilter?.(item.filter)} className={className}>{content}</button> : <div key={item.label} className="rounded-xl border border-rule p-4 bg-paper-raised">{content}</div>;
      })}
    </div>
    <div className="mt-4 border-l-2 border-rule-strong pl-3 text-sm text-ink-muted leading-relaxed">
      <p>Đã nhận diện {clauseCount} điều khoản. Cảnh báo được gom theo điều khoản; mỗi nhóm có thể gồm nhiều vấn đề. Các thông tin còn thiếu được gom riêng trong mục “Thông tin cần đối chiếu”.</p>
      {uncheckedCount > 0 && <p className="mt-1 text-caution font-medium">Còn {uncheckedCount} điều khoản chưa kiểm được. Chọn “Phân tích lại” để kiểm tra tiếp.</p>}
      <p className="mt-1">Kết quả hỗ trợ rà soát, chưa xác nhận hợp đồng an toàn để ký.</p>
    </div>
  </section>;
}
