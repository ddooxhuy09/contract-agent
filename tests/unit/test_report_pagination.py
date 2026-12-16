"""Real browser layout checks; optional when a development Chrome is unavailable."""
import io
from pathlib import Path

import pdfplumber
import pytest

from app.document.export import to_html

playwright = pytest.importorskip("playwright.sync_api")
ROOT = Path(__file__).resolve().parents[2]
SCRIPT = (ROOT / "frontend/src/lib/reportPagination.js").read_text(encoding="utf8").replace("export async function", "async function", 1)
PAGINATE = "async () => {" + SCRIPT + "; await paginateReport(document); }"


@pytest.fixture
def page():
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome", headless=True)
        except playwright.Error:
            pytest.skip("Chrome is required for real print layout checks")
        page = browser.new_page()
        yield page
        browser.close()


def test_contents_numbers_match_printed_pages_after_long_paragraph_splitting(page):
    long_text = "Nội dung **cần đối chiếu** và xác minh. " * 450
    blocks = [("h1", "Hợp đồng"), ("p", "BÁO CÁO RÀ SOÁT HỢP ĐỒNG"),
              ("h2", "1. Tóm tắt"), ("p", "Tóm tắt kết quả."),
              ("h2", "2. Chi tiết"), ("h3", "V01 — Điều 2"),
              ("p", long_text), ("p", "[Nguồn đã kiểm tra](https://example.org/law)"),
              ("h2", "3. Kết luận"), ("p", "Phần cuối cùng.")]
    page.set_content(to_html(blocks, "Báo cáo"))
    original = page.evaluate("""() => { const copy = document.body.cloneNode(true); copy.querySelector('.report-toc').remove(); return copy.textContent; }""")
    page.evaluate(PAGINATE)
    result = page.evaluate("""() => ({
        text: [...document.querySelectorAll('.report-page-content')].map(p => {const copy = p.cloneNode(true); copy.querySelector('.report-toc')?.remove(); return copy.textContent;}).join(''),
        pages: document.querySelectorAll('.report-page').length,
        toc: [...document.querySelectorAll('.report-toc a')].map(a => ({title:a.firstElementChild.textContent, page:Number(a.lastElementChild.textContent)})),
        links: document.querySelectorAll('a[href="https://example.org/law"]').length
    })""")
    assert result["text"] == original
    assert result["pages"] > 3
    assert result["links"] == 1
    with pdfplumber.open(io.BytesIO(page.pdf(prefer_css_page_size=True))) as pdf:
        assert len(pdf.pages) == result["pages"]
        for item in result["toc"]:
            assert item["title"] in pdf.pages[item["page"] - 1].extract_text()
        for i, printed in enumerate(pdf.pages, 1):
            assert f"Trang {i} / {result['pages']}" in printed.extract_text()
    page.evaluate(PAGINATE)
    assert page.locator(".report-page").count() == result["pages"]


def test_table_headers_repeat_without_losing_rows_and_layout_is_viewport_independent(page):
    rows = [["Nội dung", "Trạng thái", "Ghi chú"], *[[f"Mục {i:03}", "Cần kiểm tra", "Đối chiếu nguồn."] for i in range(70)]]
    html = to_html([("h1", "Hợp đồng"), ("p", "BÁO CÁO RÀ SOÁT HỢP ĐỒNG"),
                    ("h2", "1. Đối chiếu"), ("table", rows), ("h2", "2. Kết luận"), ("p", "Đã hết bảng.")], "Báo cáo")
    layouts = []
    for width in (360, 1200):
        page.set_viewport_size({"width": width, "height": 900})
        page.set_content(html)
        page.evaluate(PAGINATE)
        layouts.append(page.locator(".report-toc .toc-page").all_text_contents())
        assert page.locator("tbody tr").count() == 70
        assert page.locator("thead").count() > 1
        assert page.locator("tbody tr td:first-child").all_text_contents() == [row[0] for row in rows[1:]]
    assert layouts[0] == layouts[1]


def test_oversized_table_row_restores_original_document_instead_of_cutting_text(page):
    html = to_html([("h1", "Hợp đồng"), ("p", "BÁO CÁO RÀ SOÁT HỢP ĐỒNG"),
                    ("h2", "1. Đối chiếu"), ("table", [["Nội dung"], ["Văn bản rất dài. " * 3000]])], "Báo cáo")
    page.set_content(html)
    original = page.locator("body").inner_html()
    with pytest.raises(playwright.Error, match="hàng bảng dài hơn trang A4"):
        page.evaluate(PAGINATE)
    assert page.locator("body").inner_html() == original
    assert page.locator(".report-page").count() == 0


def test_pagination_runs_in_the_sandboxed_zero_width_print_frame(page):
    html = to_html([("h1", "Hợp đồng"), ("p", "BÁO CÁO RÀ SOÁT HỢP ĐỒNG"),
                    ("h2", "1. Kết quả"), ("p", "Kết quả đã kiểm tra."),
                    ("h2", "2. Căn cứ"), ("p", "Nguồn pháp luật.")], "Báo cáo")
    page.set_content('<iframe sandbox="allow-same-origin allow-modals" style="width:0;height:0;border:0"></iframe>')
    page.evaluate("html => document.querySelector('iframe').srcdoc = html", html)
    page.wait_for_function("document.querySelector('iframe').contentDocument?.querySelector('.report-toc')")
    page.evaluate("async () => {" + SCRIPT + "; await paginateReport(document.querySelector('iframe').contentDocument); }")
    frame = page.frame_locator('iframe')
    assert frame.locator('.report-toc .toc-page').all_text_contents() == ['2', '2']
    assert frame.locator('.report-page').count() == 2
