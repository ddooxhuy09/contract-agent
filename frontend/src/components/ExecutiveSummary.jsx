import ReportInfo from "./ReportInfo";

export default function ExecutiveSummary({ criticalCount, warningCount, problemCount, infoCount = 0, requiredCount = 0, uncheckedCount = 0, clauseCount = 0, onFilter }) {
  const needsAttention = criticalCount + warningCount + requiredCount + uncheckedCount > 0;
  const verdict = criticalCount > 0 ? `Có ${criticalCount} nhóm rủi ro nghiêm trọng cần xử lý trước khi ký` : warningCount > 0 ? `Có ${warningCount} nhóm rủi ro cần chú ý trước khi ký` : needsAttention ? "Cần làm rõ trước khi ký" : "Chưa ghi nhận vấn đề cần xử lý";
  const priorities = [
    { count: criticalCount, unit: "nhóm rủi ro", label: "Nghiêm trọng", detail: "Đọc vấn đề và phương án sửa trước khi tiếp tục.", action: "Xem rủi ro", filter: "critical", color: "text-stamp" },
    { count: warningCount, unit: "nhóm cần chú ý", label: "Cần chú ý", detail: "Kiểm tra điều khoản để hiểu và hạn chế rủi ro.", action: "Xem cảnh báo", filter: "warning", color: "text-caution" },
    { count: requiredCount, unit: "mục thông tin", label: "Thiếu / cần xác minh", detail: "Đối chiếu với bản gốc trước khi bổ sung thông tin.", action: "Xem phần thiếu", filter: "required", color: "text-quiet" },
    { count: infoCount, unit: "góp ý", label: "Góp ý", detail: "Xem cách làm rõ và cải thiện thỏa thuận.", action: "Xem góp ý", filter: "info", color: "text-quiet" },
  ];
  const focus = priorities.find(item => item.count > 0);
  return <section className="report-summary" aria-labelledby="exec-summary-title">
    <div className="report-verdict">
    <div className="report-verdict-copy">
      <p className="report-kicker"><span className="material-symbols-outlined" aria-hidden="true">fact_check</span>KẾT QUẢ RÀ SOÁT</p>
      <h1 id="exec-summary-title">{verdict}</h1>
      <p className="report-verdict-meta">{clauseCount} điều khoản đã nhận diện</p>
      {problemCount > 0 && <p className="report-verdict-meta">Tổng cộng {problemCount} lỗi / rủi ro chi tiết trong {criticalCount + warningCount} nhóm rủi ro</p>}
      <div className="report-verdict-scope"><span>Kết quả hỗ trợ rà soát hợp đồng</span>
      <ReportInfo label="Thông tin về báo cáo">
        <p>Đã nhận diện {clauseCount} điều khoản. Cảnh báo được gom theo điều khoản; mỗi nhóm có thể gồm nhiều vấn đề. Thông tin còn thiếu nằm trong mục “Thông tin cần bổ sung hoặc xác minh”.</p>
        <p className="mt-2">Kết quả AI chỉ hỗ trợ rà soát, không phải tư vấn pháp lý chính thức và chưa xác nhận hợp đồng an toàn để ký. Hãy đối chiếu quy định hiện hành và hỏi chuyên gia trước khi quyết định.</p>
      </ReportInfo>
      </div>
    </div>
    <div className="report-next-step">
      <p className="report-next-label">{focus ? "BẮT ĐẦU TỪ ĐÂY" : "PHẠM VI RÀ SOÁT"}</p>
      {focus ? <>
        <div className="report-focus-count"><strong className={focus.color}>{focus.count}</strong><span>{focus.unit}<br/><b>{focus.label}</b></span></div>
        <p className="report-next-description">{focus.detail}</p>
        <button type="button" className="report-primary-action" onClick={() => onFilter?.(focus.filter)}>{focus.action}<span className="material-symbols-outlined" aria-hidden="true">arrow_forward</span></button>
      </> : <><p className="report-next-description">{uncheckedCount ? `Còn ${uncheckedCount} điều khoản chưa kiểm được. Chọn “Phân tích lại” để tiếp tục.` : "Chưa phát hiện vấn đề trong phần đã kiểm. Kết quả này không xác nhận hợp đồng an toàn để ký."}</p></>}
    </div>
    </div>
    {uncheckedCount > 0 && <p role="status" className="mt-4 text-sm text-caution font-medium">Còn {uncheckedCount} điều khoản chưa kiểm được. Chọn “Phân tích lại” để kiểm tra tiếp.</p>}
  </section>;
}
