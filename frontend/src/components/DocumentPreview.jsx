import { useEffect, useRef, useState } from 'react';
import { fetchVersions, fetchReportSnapshot, fetchOriginalContract } from '../api';
import { contractVersions, previewWidth } from '../lib/documentPreview';
import SelectField from './SelectField';
import './DocumentPreview.css';

export default function DocumentPreview({ contractId, reportId, filename, images, initialIndex = 0, onClose }) {
  const [versions, setVersions] = useState([]);
  const [selected, setSelected] = useState('original');
  const [snapshot, setSnapshot] = useState(null);
  const [original, setOriginal] = useState(null);
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);
  const [index, setIndex] = useState(initialIndex);
  const heading = useRef(null);
  const pane = useRef(null);
  const [width, setWidth] = useState(43);
  const [resizing, setResizing] = useState(false);
  const resize = event => {
    const bounds = pane.current.parentElement.getBoundingClientRect();
    setWidth(previewWidth((bounds.right - event.clientX) / bounds.width * 100));
  };
  useEffect(() => { heading.current?.focus({ preventScroll: true }); }, []);
  useEffect(() => {
    if (images) return;
    let cancelled = false;
    fetchVersions(contractId).then(data => {
      if (cancelled) return;
      const items = contractVersions(data.reports);
      setVersions(items);

    }).catch(err => { if (!cancelled) setError(err.message); });
    return () => { cancelled = true; };
  }, [contractId, reportId, images, retry]);
  useEffect(() => {
    if (images || !selected || selected === 'original') return;
    let cancelled = false;
    fetchReportSnapshot(contractId, selected).then(data => {
      if (!cancelled) setSnapshot(data);
    }).catch(err => { if (!cancelled) setError(err.message); });
    return () => { cancelled = true; };
  }, [contractId, selected, images, retry]);
  useEffect(() => {
    if (images || selected !== 'original') return;
    const controller = new AbortController();
    let url;
    fetchOriginalContract(contractId, controller.signal).then(blob => {
      if (controller.signal.aborted) return;
      url = URL.createObjectURL(blob);
      setOriginal({ url, type: blob.type.split(';')[0] });
    }).catch(err => { if (!controller.signal.aborted) setError(err.message); });
    return () => { controller.abort(); if (url) URL.revokeObjectURL(url); };
  }, [contractId, images, selected, retry]);
  const ready = snapshot?.report_id === selected;
  const currentImage = images?.[index];
  return <aside ref={pane} id="document-preview" className={`document-preview${resizing ? ' is-resizing' : ''}`} style={{ '--preview-width': `${width}%` }} aria-labelledby="document-preview-title" onKeyDown={event => {
    if (event.key === 'Escape') { event.stopPropagation(); onClose(); }
    if (images && event.target.tagName !== 'BUTTON') {
      if (event.key === 'ArrowLeft') { event.preventDefault(); setIndex(value => Math.max(0, value - 1)); }
      if (event.key === 'ArrowRight') { event.preventDefault(); setIndex(value => Math.min(images.length - 1, value + 1)); }
    }
  }}>
    <div className="document-preview-resizer" role="separator" tabIndex={0} aria-label="Độ rộng khung hợp đồng" aria-orientation="vertical" aria-controls="document-preview" aria-valuemin={30} aria-valuemax={70} aria-valuenow={Math.round(width)} aria-valuetext={`${Math.round(width)}% vùng làm việc`} title="Kéo để đổi độ rộng · Phím ← → để điều chỉnh"
      onPointerDown={event => {
        if (event.button !== 0) return;
        event.preventDefault();
        event.currentTarget.focus();
        event.currentTarget.setPointerCapture(event.pointerId);
        setResizing(true);
      }}
      onPointerMove={event => { if (event.currentTarget.hasPointerCapture(event.pointerId)) resize(event); }}
      onPointerUp={event => { if (event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId); setResizing(false); }}
      onPointerCancel={() => setResizing(false)}
      onLostPointerCapture={() => setResizing(false)}
      onKeyDown={event => {
        if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
        event.preventDefault(); event.stopPropagation();
        setWidth(value => previewWidth(event.key === 'Home' ? 30 : event.key === 'End' ? 70 : value + (event.key === 'ArrowLeft' ? 2 : -2)));
      }} />
    <header className="document-preview-header">
      <div className="min-w-0 flex-1"><h2 id="document-preview-title" ref={heading} tabIndex={-1} className="text-item font-semibold">{images ? 'Ảnh đính kèm' : 'Nội dung hợp đồng'}</h2><p className="truncate text-xs text-ink-muted" title={filename}>{images ? currentImage?.name : filename}</p></div>
      <button type="button" className="workspace-action is-ghost is-icon" aria-label="Đóng khung xem" onClick={onClose}><span className="material-symbols-outlined" aria-hidden="true">close</span></button>
    </header>
    {!images && <div className="document-preview-controls"><SelectField aria-label="Phiên bản hợp đồng đang xem" value={selected} className="w-full" onChange={event => { setSelected(event.target.value); setSnapshot(null); setOriginal(null); setError(''); }}><option value="original">Bản gốc đã tải lên</option>{versions.filter(item => item.parent_id).map(item => <option key={item.report_id} value={item.report_id}>{item.label} · Nội dung đã sửa</option>)}</SelectField>
      <p className="mt-2 text-xs text-ink-muted">{selected !== 'original' ? 'Nội dung phiên bản đã sửa, không phải file upload gốc.'
        : original?.type === 'text/html' ? 'Xem trước DOCX có ảnh nhúng. Bố cục có thể khác trong Word.'
        : 'File gốc đã tải lên.'}</p></div>}
    {error ? <div role="alert" className="p-4 text-body text-stamp"><p>{error}</p><button type="button" className="workspace-action mt-3" onClick={() => { setError(''); setOriginal(null); setRetry(value => value + 1); }}>Thử lại</button></div>
      : images ? <div className="document-preview-image"><img key={index} src={currentImage?.data_url} alt={currentImage?.name || `Ảnh ${index + 1}`} onError={() => setError('Không tải được ảnh. Vui lòng mở lại ảnh.')} /></div>
      : selected === 'original' ? !original ? <p role="status" className="p-4 text-body text-ink-muted">Đang tải file gốc…</p>
        : <>
          {original.type === 'application/pdf' ? <iframe className="document-original-frame" src={original.url} title="Hợp đồng PDF gốc đã tải lên" />
            : original.type.startsWith('image/') ? <div className="document-preview-image"><img src={original.url} alt={filename} /></div>
            : original.type === 'text/html' ? <iframe className="document-original-frame" sandbox="" src={original.url} title="Xem trước hợp đồng DOCX" />
            : <p role="alert" className="p-4 text-body text-ink-muted">Không thể xem trước định dạng này.</p>}</>
      : !ready ? <p role="status" className="p-4 text-body text-ink-muted">Đang tải nội dung hợp đồng…</p>
      : <div key={selected} className="document-preview-scroll"><article className="document-preview-paper">{snapshot.full_text || 'Phiên bản này chưa có toàn văn hợp đồng.'}</article></div>}
    {images && <footer className="document-preview-navigation"><button type="button" className="workspace-action is-ghost is-icon" aria-label="Ảnh trước" disabled={index === 0} onClick={() => { setError(''); setIndex(value => value - 1); }}><span className="material-symbols-outlined" aria-hidden="true">chevron_left</span></button><span role="status" className="text-sm tabular-nums">Ảnh {index + 1} / {images.length}</span><button type="button" className="workspace-action is-ghost is-icon" aria-label="Ảnh tiếp theo" disabled={index === images.length - 1} onClick={() => { setError(''); setIndex(value => value + 1); }}><span className="material-symbols-outlined" aria-hidden="true">chevron_right</span></button></footer>}
  </aside>;
}
