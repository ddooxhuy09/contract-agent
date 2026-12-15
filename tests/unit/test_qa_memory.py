"""Tests for Phase E: cross-thread long-term memory (app/agents/memory.py + QA graph).

Verifies the store round-trip and the rolling buffer, plus the QA graph persisting a
successful Q&A pair and injecting it back as context on a later turn. Uses an
InMemoryStore so no DB is needed.
"""

import asyncio
import json

import pytest
from langgraph.checkpoint.memory import MemorySaver
from langgraph.store.memory import InMemoryStore

import app.agents.memory as mem
import app.agents.qa_agent as qa


@pytest.mark.parametrize('cited, expected', [
    (['Điều 2', '2', 2, ' điều  3 '], ['2', '3']),
    (['Điều 99', '99', 'Điều 2; Điều 99', None, {}], []),
    (['Điều 1.1', '1.1', 'Điều 3'], ['1.1', '3']),
    ('Điều 2', []),
])
def test_contract_citation_labels_are_normalized_before_verification(cited, expected):
    assert qa._verified_contract_citations(cited, {'2', '3', '1.1'}) == expected


def _strong_contract(query, contract_id, k=None):
    return [
        type(
            "D",
            (),
            {
                "page_content": "Nội dung điều khoản bồi thường.",
                "metadata": {"clause_number": "5", "score": 0.9},
            },
        )()
    ]


class _RecordingModel:
    def __init__(self, responses):
        self._responses = list(responses)
        self.prompts = []

    async def ainvoke(self, messages):
        self.prompts.append([m.content for m in messages])
        item = self._responses.pop(0) if self._responses else self._responses[-1:]
        return type("Resp", (), {"content": item})()


@pytest.fixture(autouse=True)
def _isolated(monkeypatch):
    qa._compiled_graph = None
    monkeypatch.setattr(qa, "get_checkpointer", lambda: MemorySaver())
    monkeypatch.setattr(qa, "retrieve_contract", _strong_contract)
    monkeypatch.setattr(qa, "retrieve_legal", lambda query, k=3, **kwargs: [])
    monkeypatch.setattr(qa, "chat_completion", lambda prompt, provider="gemini": "truy vấn pháp lý")
    store = InMemoryStore()
    monkeypatch.setattr(mem, "get_memory_store", lambda: store)
    yield store
    qa._compiled_graph = None


def test_memory_roundtrip_and_rolling(monkeypatch):
    monkeypatch.setattr(mem, "_MAX_MEMORY_PAIRS", 3)
    for i in range(5):
        asyncio.run(mem.save_qa_memory("c-m", f"Hỏi {i}", f"Trả lời {i}", [str(i)]))

    text = asyncio.run(mem.load_qa_memory("c-m"))
    # Rolling buffer keeps only the most recent 3.
    assert "Trả lời 4" in text and "Trả lời 2" in text
    assert "Trả lời 0" not in text
    assert text.index("Trả lời 2") < text.index("Trả lời 3") < text.index("Trả lời 4")
    # Different contract -> no memory.
    assert asyncio.run(mem.load_qa_memory("c-other")) == ""


def test_qa_persists_pair_then_injects_it_next_turn(monkeypatch):
    fake = _RecordingModel(
        [
            '{"needs_clarification": false, "answer": "Điều 5 quy định bồi thường.", "cited_clauses": ["5"]}',
            '{"needs_clarification": false, "answer": "Trả lời lượt 2.", "cited_clauses": ["5"]}',
        ]
    )
    monkeypatch.setattr(qa, "get_chat_model", lambda provider="gemini", **kwargs: fake)

    asyncio.run(qa.answer_question("bồi thường thế nào?", "c-x"))
    stored = asyncio.run(mem.load_qa_memory("c-x"))
    assert "Điều 5 quy định bồi thường." in stored

    asyncio.run(qa.answer_question("giải thích thêm", "c-x"))
    second_prompt = "".join(fake.prompts[1])
    # Cross-turn: the second question's context includes the first pair's memory.
    assert "Điều 5 quy định bồi thường." in second_prompt
    assert "## Ký ức dài hạn" in second_prompt


def test_markdown_answer_survives_graph_history_and_memory(monkeypatch):
    answer = "## Kết luận\nCần **sửa Điều 5**.\n\n### Điều 5 — Bồi thường\n> Nội dung điều khoản bồi thường.\n\n## Khuyến nghị\n- Đối chiếu căn cứ pháp luật."
    fake = _RecordingModel([json.dumps({
        "needs_clarification": False, "answer": answer, "cited_clauses": ["5", "127"]
    })])
    monkeypatch.setattr(qa, "get_chat_model", lambda provider="gemini", **kwargs: fake)

    result = asyncio.run(qa.answer_question("bồi thường thế nào?", "c-format"))

    assert result.answer == answer
    assert result.source_clauses == ["5"]
    assert answer in asyncio.run(mem.load_qa_memory("c-format"))
    assert "trích nguyên văn ngắn" in fake.prompts[0][0]


def test_legal_source_ids_link_only_to_current_retrieved_evidence():
    from langchain_core.documents import Document
    from app.agents.legal_citations import build_source_deep_link

    url = build_source_deep_link("https://vbpl.vn/test.aspx?ItemID=123", "dieu_127", "Cấm phạt tiền.")
    docs = [Document(page_content="Cấm phạt tiền.", metadata={"doc_number": "45/2019/QH14"})]
    assert "[L1] [45/2019/QH14" in qa._format_legal_context(docs)
    answer = qa._linked_legal_citations("Điều 127 [L1]. Khác [L2] [L999].", [{"deep_link": url}, {}])
    assert f"[Đối chiếu nguồn 1]({url})" in answer
    assert "tabs=toan-van#dieu_127" in answer
    assert "[L2]" not in answer and "[L999]" not in answer
    assert answer.count("nguồn chưa có liên kết") == 2
    assert build_source_deep_link("javascript:alert(1)", "a", "quote") is None


def test_verified_source_link_survives_answer_and_memory(monkeypatch):
    from langchain_core.documents import Document

    monkeypatch.setattr(qa, "retrieve_legal", lambda *args, **kwargs: [Document(
        page_content="Căn cứ bồi thường.", metadata={"source_url": "https://example.org/law", "source_element_id": "article5"}
    )])
    fake = _RecordingModel([json.dumps({
        "needs_clarification": False, "answer": "## Kết luận\nCăn cứ pháp luật [L1].", "cited_clauses": ["5"]
    })])
    monkeypatch.setattr(qa, "get_chat_model", lambda provider="gemini", **kwargs: fake)
    result = asyncio.run(qa.answer_question("bồi thường thế nào?", "c-source"))
    assert "[Đối chiếu nguồn 1](https://example.org/law?tabs=toan-van#article5:~:text=" in result.answer
    assert result.answer in asyncio.run(mem.load_qa_memory("c-source"))


def test_structured_citations_include_actual_source_excerpt_without_inline_marker():
    evidence = [{"doc_number": "45/2019/QH14", "quote": "Cấm phạt tiền.", "deep_link": "https://example.org/law#127"}]
    answer = qa._linked_legal_citations("Cần đối chiếu Điều 127.", evidence, ["L1", "L1", "L99"])
    assert answer.count("**Nguồn 1") == 1
    assert "> Cấm phạt tiền." in answer
    assert "https://example.org/law#127" in answer
    assert "Nguồn 99" not in answer
    assert qa._linked_legal_citations("Không có nguồn.", evidence, "L1") == "Không có nguồn."


def test_source_labels_preserve_exact_coordinates_but_aggregated_articles_do_not_claim_one_point():
    source = {"doc_number": "45/2019/QH14", "article": 98, "path": "law.D98.K1.a", "quote": "Ngày thường, ít nhất 150%."}
    answer = qa._linked_legal_citations("Đối chiếu [L1].", [source])
    assert "Điểm a · Khoản 1 · Điều 98 · 45/2019/QH14" in answer
    grouped = {**source, "evidence_paths": ["law.D98.K1.a", "law.D98.K1.b"]}
    answer = qa._linked_legal_citations("Đối chiếu [L1].", [grouped])
    assert "**Nguồn 1 — Điều 98 · 45/2019/QH14**" in answer
    assert "Khoản 1" not in answer


def test_mismatched_article_does_not_get_a_misleading_link():
    evidence = [{"article": 138, "quote": "Điều 138.", "deep_link": "https://example.org/138"}]
    answer = qa._linked_legal_citations("Căn cứ Điều 187 [L1].", evidence, ["L1"])
    assert "https://example.org/138" not in answer
    assert "chưa xác minh" in answer


def test_wrong_source_id_is_not_silently_reassigned_even_with_unique_article():
    evidence = [
        {"doc_number": "LAW-A", "article": 138, "deep_link": "https://example.org/138"},
        {"doc_number": "LAW-A", "article": 187, "deep_link": "https://example.org/187"},
        {"doc_number": "LAW-B", "article": 187, "deep_link": "https://example.org/other"},
    ]
    issues = []
    answer = qa._linked_legal_citations("Căn cứ Điều 187 [L1].", evidence, issues=issues)
    assert issues and 'chưa xác minh' in answer
    assert "https://example.org/187" not in answer
    assert "https://example.org/138" not in answer
    assert "https://example.org/other" not in answer


def test_links_before_article_and_unicode_source_markers_use_current_line():
    evidence = [
        {"doc_number": "LAW", "article": 127, "deep_link": "https://example.org/127"},
        {"doc_number": "LAW", "article": 124, "deep_link": "https://example.org/124"},
        {"doc_number": "LAW", "article": 102, "deep_link": "https://example.org/102"},
    ]
    answer = qa._linked_legal_citations("- **[L1] Điều 127**: Cấm.\n- **[L2] Điều 124**: Hình thức.\n- **【L3】 Điều 102**: Khấu trừ.", evidence)
    assert "[Đối chiếu nguồn 1](https://example.org/127) Điều 127" in answer
    assert "[Đối chiếu nguồn 2](https://example.org/124) Điều 124" in answer
    assert "[Đối chiếu nguồn 3](https://example.org/102) Điều 102" in answer
    assert "chưa xác minh" not in answer and "【L" not in answer


def test_no_memory_saved_on_clarification(monkeypatch):
    fake = _RecordingModel(
        ['{"needs_clarification": true, "clarification_question": "Bạn hỏi khoản nào?", "answer": "", "cited_clauses": []}']
    )
    monkeypatch.setattr(qa, "get_chat_model", lambda provider="gemini", **kwargs: fake)

    result = asyncio.run(qa.answer_question("hỏi mơ hồ", "c-y"))
    assert result.needs_clarification is True
    assert asyncio.run(mem.load_qa_memory("c-y")) == ""


def test_no_memory_saved_on_refusal(monkeypatch):
    monkeypatch.setattr(qa, "retrieve_contract", lambda query, contract_id, k=None: [])
    monkeypatch.setattr(qa, "retrieve_legal", lambda query, k=3, **kwargs: [])

    result = asyncio.run(qa.answer_question("không có dữ liệu", "c-z"))
    assert result.answer == qa._NO_CONTEXT_ANSWER
    assert asyncio.run(mem.load_qa_memory("c-z")) == ""
