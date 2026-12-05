import { chatInline, chatSections, chatSourceCards } from "../lib/chatPresentation";
import CiteBlock from "./CiteBlock";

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
        title={`Mở nguồn ${number} tại vị trí điều luật`}>[{number}]</a>;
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

export default function ChatAnswer({ text }) {
  const sections = chatSections(text);
  const citedSources = sections.filter(section => /^nguồn pháp luật đối chiếu$/iu.test(section.title))
    .flatMap(section => chatSourceCards(section.blocks) || []);
  const sourceNumbers = new Map(citedSources.map((cite, index) => [String(cite.sourceNumber), index + 1]));
  return (
    <div className="chat-answer">
      {sections.map((section, index) => {
        const sources = /^nguồn pháp luật đối chiếu$/iu.test(section.title);
        const cards = sources ? chatSourceCards(section.blocks) : null;
        if (cards) return <section key={index} className="chat-section chat-sources">
          <h4>Nguồn đối chiếu <span className="text-ink-faint font-normal">· {cards.length}</span></h4>
          <div>{cards.map((cite, sourceIndex) => <CiteBlock key={sourceIndex} cite={{ ...cite, sourceNumber: sourceNumbers.get(String(cite.sourceNumber)) }} compact />)}</div>
        </section>;
        const Container = "section";
        return <Container key={index} className={/^(?:kết luận|đánh giá bản sửa)$/iu.test(section.title) ? "chat-conclusion" : "chat-section"}>
          {section.title && <h4><Inline text={section.title} sourceNumbers={sourceNumbers} /></h4>}
          {section.blocks.map((block, blockIndex) => {
            if (block.type === "list") {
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
    </div>
  );
}
