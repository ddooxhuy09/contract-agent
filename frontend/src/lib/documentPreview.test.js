import test from 'node:test';
import assert from 'node:assert/strict';
import { contractVersions, previewWidth } from './documentPreview.js';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createServer } from 'vite';

test('preview resizing leaves space for both panes and keeps intermediate widths', () => {
  assert.equal(previewWidth(-20), 30);
  assert.equal(previewWidth(95), 70);
  assert.equal(previewWidth(52.5), 52.5);
});

test('contract preview lists each text version once, keeping the latest analysis', () => {
  const reports = [
    { report_id: 'r3', version_id: 'v2' },
    { report_id: 'r2', version_id: 'v1' },
    { report_id: 'r1', version_id: 'v1' },
  ];
  assert.deepEqual(contractVersions(reports).map(({ report_id, label }) => ({ report_id, label })), [
    { report_id: 'r3', label: 'Hợp đồng v2' },
    { report_id: 'r2', label: 'Hợp đồng v1' },
  ]);
  assert.equal(reports.length, 3);
  assert.deepEqual(contractVersions(), []);
});

test('image preview opens the requested image and disables navigation at either end', async () => {
  const server = await createServer({ server: { middlewareMode: true, hmr: false, watch: null } });
  try {
    const { default: Preview } = await server.ssrLoadModule('/src/components/DocumentPreview.jsx');
    const original = renderToStaticMarkup(createElement(Preview, { contractId: 'c', reportId: 'r', filename: 'Contract.pdf', onClose() {} }));
    assert.match(original, /Bản gốc đã tải lên/);
    assert.match(original, /Đang tải file gốc/);
    assert.doesNotMatch(original, /Toàn văn đã trích xuất/);
    assert.match(original, /role="separator"/);
    assert.match(original, /aria-valuenow="43"/);
    const images = [{ name: 'Trang 1', data_url: 'data:image/png;base64,AA==' }, { name: 'Trang 2', data_url: 'data:image/png;base64,AQ==' }];
    const render = initialIndex => renderToStaticMarkup(createElement(Preview, { images, initialIndex, onClose() {} }));
    assert.match(render(0), /aria-label="Ảnh trước" disabled=""/);
    assert.match(render(1), /alt="Trang 2"/);
    assert.match(render(1), /Ảnh 2 \/ 2/);
    assert.match(render(1), /aria-label="Ảnh tiếp theo" disabled=""/);
    assert.match(render(1), /aria-label="Đóng khung xem"/);
  } finally {
    await server.close();
  }
});
