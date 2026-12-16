import test from 'node:test';
import assert from 'node:assert/strict';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createServer } from 'vite';

test('export preview fetches HTML for the chosen document and report, with auth and cancellation', async () => {
  const server = await createServer({ server: { middlewareMode: true, hmr: false, watch: null } });
  const originalFetch = globalThis.fetch, originalStorage = globalThis.localStorage;
  try {
    globalThis.localStorage = { getItem: () => JSON.stringify({ access_token: 'fixture-token' }) };
    const { fetchReportPreview } = await server.ssrLoadModule('/src/api.js');
    const signal = new AbortController().signal;
    for (const kind of ['report', 'working', 'revised']) {
      globalThis.fetch = async (url, options) => {
        const parsed = new URL(url);
        assert.equal(parsed.searchParams.get('format'), 'html');
        assert.equal(parsed.searchParams.get('kind'), kind);
        assert.equal(parsed.searchParams.get('report_id'), 'old-report & 1');
        assert.equal(options.headers.Authorization, 'Bearer fixture-token');
        assert.equal(options.signal, signal);
        return new Response('<html>fixture</html>');
      };
      assert.equal(await fetchReportPreview('contract', kind, 'old-report & 1', signal), '<html>fixture</html>');
    }
    globalThis.fetch = async () => new Response(JSON.stringify({ detail: 'Không có quyền xem.' }), { status: 403 });
    await assert.rejects(fetchReportPreview('contract', 'report', 'r'), /Không có quyền xem/);
    const { default: Preview } = await server.ssrLoadModule('/src/components/ExportPreview.jsx');
    const markup = renderToStaticMarkup(createElement(Preview, { kind: 'revised', label: 'Bản đề xuất chưa duyệt', hint: 'Chưa phải hợp đồng đã chốt', downloadError: 'Tải Word thất bại' }));
    assert.match(markup, /<dialog[^>]*aria-labelledby="export-preview-title"/);
    assert.match(markup, /Bản đề xuất chưa duyệt/);
    assert.match(markup, /Chưa phải hợp đồng đã chốt/);
    assert.match(markup, /disabled=""[^>]*>.*?In \/ Lưu PDF/s);
    assert.match(markup, /Đang tạo bản xem trước/);
    assert.match(markup, /role="alert"[^>]*>Tải Word thất bại/);
    assert.doesNotMatch(markup, /Markdown|Dữ liệu \(.json\)/);
    const report = renderToStaticMarkup(createElement(Preview, { kind: 'report', label: 'Báo cáo rà soát hợp đồng' }));
    assert.match(report, /popoverTarget=/i);
    assert.match(report, /aria-label="Chọn cách xuất tài liệu"/);
    assert.match(report, /Markdown \(.md\)/);
    assert.match(report, /Dữ liệu \(.json\)/);
    assert.match(report, /Word \(.docx\)/);
    const toolbar = report.match(/<div class="export-preview-toolbar">([\s\S]*?)<div[^>]*popover="auto"/)[1];
    assert.equal((toolbar.match(/<button\b/g) || []).length, 1);
    assert.match(toolbar, /Xuất tài liệu/);
  } finally {
    globalThis.fetch = originalFetch;
    if (originalStorage === undefined) delete globalThis.localStorage; else globalThis.localStorage = originalStorage;
    await server.close();
  }
});
