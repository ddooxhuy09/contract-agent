import test from "node:test";
import assert from "node:assert/strict";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

test("contract list distinguishes stale data, failed loads, loading and first use", async () => {
  const server = await createServer({ server: { middlewareMode: true, hmr: false, watch: null } });
  try {
    const { default: ContractListScreen } = await server.ssrLoadModule("/src/components/ContractListScreen.jsx");
    const render = props => renderToStaticMarkup(createElement(ContractListScreen, { contracts: [], ...props }));
    const contracts = [{ contract_id: "fixture", filename: "Hợp đồng mẫu.docx", status: "analyzed", created_at: "2026-12-15T08:00:00Z" }];
    const stale = render({ contracts, loadError: "Không thể làm mới." });
    assert.match(stale, /role="alert"/);
    assert.match(stale, /Không thể làm mới\./);
    assert.match(stale, /Đang hiển thị danh sách đã tải trước đó/);
    assert.match(stale, /Hợp đồng mẫu/);
    assert.match(stale, /Thử lại/);
    const failed = render({ loadError: "Không thể tải." });
    assert.doesNotMatch(failed, /Chưa có hợp đồng nào/);
    const loading = render({ contracts, loading: true, loadError: "Không thể làm mới." });
    assert.match(loading, /aria-busy="true"/);
    assert.match(loading, /role="status"/);
    assert.match(loading, /Hợp đồng mẫu/);
    assert.match(loading, /disabled=""[^>]*>[\s\S]*?Đang tải lại…/);
    const firstUse = render({});
    assert.match(firstUse, /Chưa có hợp đồng nào/);
    assert.match(firstUse, /<button[^>]*>.*?Tải hợp đồng đầu tiên/s);
  } finally {
    await server.close();
  }
});
