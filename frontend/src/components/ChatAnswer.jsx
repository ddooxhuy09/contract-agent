import { chatInline, chatSections, chatSourceCards } from "../lib/chatPresentation";
import CiteBlock from "./CiteBlock";
import { useState } from "react";
import { sourceCitations, sourcePaths } from "../lib/collaboration";
import ProvisionGraph from "./ProvisionGraph";

function AnswerSources({ cards, paths = [], sourceNumbers }) {
  const [graphOpen, setGraphOpen] = useState(false);
  return <details className="chat-sources">
    <summary>Xem căn cứ pháp luật <span className="text-ink-faint font-normal">({cards.length})</span></summary>
    <div className="chat-sources-body">
      {cards.map((cite, index) => <CiteBlock key={index} cite={{ ...cite, sourceNumber: sourceNumbers.get(String(cite.sourceNumber)) }} compact defaultExpanded />)}
      {paths.length > 0 && <details className="content-detail source-graph" onToggle={event => setGraphOpen(event.currentTarget.open)}>
        <summary>Tra cứu thêm: quan hệ giữa các căn cứ</summary>
        {graphOpen && <><p className="workspace-hint mb-3">Hiển thị tối đa 12 nguồn để tra cứu quan hệ.</p><ProvisionGraph paths={paths} /></>}
      </details>}
    </div>
  </details>;
}

function Inline({ text, sourceNumbers }) {
  return chatInline(text).map((part, index) => {
    if (part.type === "strong") return <strong key={index}><Inline text={part.text} sourceNumbers={sourceNumbers} /></strong>;
    if (part.type === "reference") return <mark key={index} className="chat-reference">{part.text}</mark>;
    if (part.type === "code") return <code key={index}>{part.text}</code>;
    if (part.type === "link" && part.href) {
      const source = part.text.match(/^Đối chiếu nguồn (\d+)$/u);
      if (source) {
        const number = sourceNumbers?.get(source[1]) || source[1];
        return <a key={index} className="chat-source-link" href={part.href}
        target="_blank" rel="noopener noreferrer" aria-label={`Mở nguồn ${number} tại vị trí điều luật`}
        title={`Mở nguồn ${number} tại vị trí điều luật`}>{number}</a>;
      }
      return <a key={index} href={part.href} target="_blank" rel="noopener noreferrer">{part.text}</a>;
    }
    return part.text;
  });
}

function ListItem({ item, sourceNumbers }) {
  // Highlight the clause label on older plain-text answers as well.
  const lead = item.text.match(/^((?:Điều|Khoản|Điểm)\s+[^:]{1,65}:)\s*(.*)$/u);
  return <li value={item.number}>{lead
    ? <><strong>{lead[1]}</strong> <Inline text={lead[2]} sourceNumbers={sourceNumbers} /></>
    : <Inline text={item.text} sourceNumbers={sourceNumbers} />}</li>;
}

export default function ChatAnswer({ text, legalSources = [], review = false }) {
  const sections = chatSections(text);
  const citedSources = sections.filter(section => /^nguồn pháp luật đối chiếu$/iu.test(section.title))
    .flatMap(section => chatSourceCards(section.blocks) || []);
  const fallbackSources = citedSources.length ? [] : sourceCitations(legalSources || []);
  const sourceNumbers = new Map([...citedSources, ...fallbackSources].map((cite, index) => [String(cite.sourceNumber), index + 1]));
  const paths = sourcePaths(legalSources || []);
  return (
    <div className={`chat-answer${review ? " is-review" : ""}`}>
      {/\bL\d+\b/u.test(text || "") && <p role="note" className="text-sm text-ink-muted">Chú thích: L1, L2… là mã nguồn pháp luật được chatbot dùng để đối chiếu trong câu trả lời.</p>}
      {sections.map((section, index) => {
        const sources = /^nguồn pháp luật đối chiếu$/iu.test(section.title);
        const cards = sources ? chatSourceCards(section.blocks) : null;
        if (cards) return <AnswerSources key={index} cards={cards} paths={paths} sourceNumbers={sourceNumbers} />;
        const Container = "section";
        return <Container key={index} className={/^(?:kết luận(?: kiểm tra)?|đánh giá bản sửa)$/iu.test(section.title) ? "chat-conclusion" : "chat-section"}>
          {section.title && <h4><Inline text={section.title} sourceNumbers={sourceNumbers} /></h4>}
          {section.blocks.map((block, blockIndex) => {
            if (block.type === "list") {
              if (review) return <div key={blockIndex} className="review-feedback-list">
                {block.items.map((item, itemIndex) => {
                  const lead = item.text.match(/^\*\*([^*\n]+)\*\*\s*:?\s*([\s\S]*)$/u);
                  return <details key={itemIndex} className="review-feedback-item">
                    <summary><Inline text={lead ? lead[1].replace(/:\s*$/u, "") : `${section.title || "Nhận xét"} · ${itemIndex + 1}`} sourceNumbers={sourceNumbers} /></summary>
                    <p><Inline text={lead ? lead[2] : item.text} sourceNumbers={sourceNumbers} /></p>
                  </details>;
                })}
              </div>;
              if (/^kết luận$/iu.test(section.title) && block.items.every(item => /^(?:\*\*)?Điều\s+\d+/u.test(item.text))) {
                return <div className="chat-issue-list" key={blockIndex}>
                  <p className="chat-detail-label">Chi tiết điều khoản cần đối chiếu</p>
                  {block.items.map((item, itemIndex) => <article className="chat-issue" key={itemIndex}><Inline text={item.text} sourceNumbers={sourceNumbers} /></article>)}
                </div>;
              }
              const Tag = block.ordered ? "ol" : "ul";
              return <Tag key={blockIndex} start={block.ordered ? block.items[0].number : undefined}>
                {block.items.map((item, itemIndex) => <ListItem key={itemIndex} item={item} sourceNumbers={sourceNumbers} />)}
              </Tag>;
            }
            if (block.type === "quote") return <blockquote key={blockIndex}><Inline text={block.text} sourceNumbers={sourceNumbers} /></blockquote>;
            if (block.type === "code") return <pre key={blockIndex}><code>{block.text}</code></pre>;
            return <p key={blockIndex}><Inline text={block.text} sourceNumbers={sourceNumbers} /></p>;
          })}
        </Container>;
      })}
      {fallbackSources.length > 0 && <AnswerSources cards={fallbackSources} paths={paths} sourceNumbers={sourceNumbers} />}
    </div>
  );
}
