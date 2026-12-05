import test from "node:test";
import assert from "node:assert/strict";
import { chatInline, chatSections, chatSourceCards, safeChatHref } from "./chatPresentation.js";

test("source cards keep exact provision links and pair each quote with its source", () => {
  const href = "https://vbpl.vn/law?ItemID=123#dieu_127";
  const section = chatSections(`## Nguồn pháp luật đối chiếu\n\n**Nguồn 2 — Điều 127 · Bộ luật Lao động** [Đối chiếu nguồn 2](${href})\n\n> Không được phạt tiền.\n\n**Nguồn 3 — Điều 20** (nguồn chưa có liên kết đối chiếu)\n\n> Nội dung khác.`)[0];
  const cards = chatSourceCards(section.blocks);
  assert.equal(cards.length, 2);
  assert.equal(cards[0].sourceNumber, 2);
  assert.equal(cards[1].sourceNumber, 3);
  assert.equal(cards[0].deepLink, href);
  assert.equal(cards[0].quote, "Không được phạt tiền.");
  assert.equal(cards[1].deepLink, undefined);
  assert.equal(cards[1].quote, "Nội dung khác.");
  assert.equal(chatSourceCards([{ type: "paragraph", text: "Nội dung cũ" }]), null);
  assert.equal(chatSourceCards(chatSections("**Nguồn 1 — Điều 4** [Mở](javascript:alert)\n\n> Trích dẫn")[0].blocks)[0].deepLink, undefined);
});

test("legacy answers retain evidence and amounts while repairing escaped lists", () => {
  const result = chatSections("Kết luận: Có vấn đề.\\\n\\- Điều 4: phạt 500.000–2.000.000 VNĐ.\\\n\\\nKhuyến nghị:\\\n\\- Sửa Điều 4.");
  assert.equal(result[0].title, "Kết luận");
  assert.equal(result[0].blocks[1].type, "list");
  assert.equal(result[0].blocks[1].items[0].text, "Điều 4: phạt 500.000–2.000.000 VNĐ.");
  assert.equal(result[1].title, "Khuyến nghị");
});

test("new answers separate conclusion, quoted evidence and recommendations", () => {
  const result = chatSections("## Kết luận\nCó **2 vấn đề**.\n\n### Điều 4 — Kỷ luật\n> Phạt 500.000 VNĐ.\n\nCăn cứ: Điều 127.\n\n## Khuyến nghị\n3. Sửa điều khoản.\n4. Đối chiếu lại.");
  assert.equal(result[1].blocks[0].type, "quote");
  assert.equal(result[1].blocks[0].text, "Phạt 500.000 VNĐ.");
  assert.deepEqual(result.at(-1).blocks[0].items.map(x => x.number), [3, 4]);
  assert.equal(chatInline("Có **2 vấn đề**.")[1].type, "strong");
});

test("unsafe links and raw HTML cannot become active content", () => {
  for (const href of ["javascript:alert(1)", "data:text/html,test", "file:///test", "/relative"]) {
    assert.equal(safeChatHref(href), null);
  }
  assert.equal(safeChatHref("https://example.org/law"), "https://example.org/law");
  assert.deepEqual(chatInline("<script>alert(1)</script>"), [{ type: "text", text: "<script>alert(1)</script>" }]);
  assert.equal(chatInline("[Nguồn](javascript:alert)")[0].href, null);
});

test("plain text and incomplete code fences remain readable", () => {
  assert.deepEqual(chatSections(null), []);
  assert.equal(chatSections("```\nline 1\nline 2")[0].blocks[0].text, "line 1\nline 2");
  assert.equal(chatSections("C:\\new\\test")[0].blocks[0].text, "C:\\new\\test");
});

test("highlight legal and contract references throughout prose without changing links or code", () => {
  const parts = chatInline("Theo Điều 137 khoản 3, sửa Điều 4 khoản (ii) và Khoản 2. `Điều 5` [Điều 7](https://example.org)");
  assert.deepEqual(parts.filter(x => x.type === "reference").map(x => x.text), ["Điều 137 khoản 3", "Điều 4 khoản (ii)", "Khoản 2"]);
  assert.equal(parts.find(x => x.type === "code").text, "Điều 5");
  assert.equal(parts.find(x => x.type === "link").text, "Điều 7");
});
