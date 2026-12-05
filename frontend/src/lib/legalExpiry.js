export function legalExpiryItems(alerts = []) {
  return [...new Map(alerts.filter(alert => alert.so_ngay > 0 && alert.so_ngay <= 365).map(alert => {
    const label = [alert.doc_num, alert.provision_location].filter(Boolean).join(" · ");
    return [`${label}|${alert.ngay_thay_doi}`, { ...alert, label }];
  })).values()];
}
