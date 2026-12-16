import { reportLabels } from './versionDiff.js';

export function previewWidth(percent) {
  return Math.max(30, Math.min(70, percent));
}

export function contractVersions(reports = []) {
  const seen = new Set();
  return reportLabels(reports).filter(report => {
    if (seen.has(report.version_id)) return false;
    seen.add(report.version_id);
    return true;
  }).map(report => ({ ...report, label: report.label.split(' · ')[0] }));
}
