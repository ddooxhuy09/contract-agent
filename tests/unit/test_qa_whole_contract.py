import asyncio

from langchain_core.documents import Document
from langchain_core.messages import HumanMessage

import app.agents.qa_agent as qa


def test_whole_contract_question_detection():
    assert qa.asks_whole_contract("Hợp đồng này có điều khoản nào trái quy định pháp luật lao động không?")
    assert qa.asks_whole_contract("Hợp đồng có điều khoản nào gây rủi ro cho người lao động không?")
    assert qa.asks_whole_contract("Rà soát toàn bộ hợp đồng giúp tôi")
    assert not qa.asks_whole_contract("Điều 5 của hợp đồng có trái luật không?")  # names one Điều
    assert not qa.asks_whole_contract("Thời gian thử việc tối đa là bao lâu?")


def test_whole_contract_mode_reads_every_clause_and_each_clause_topic_law(monkeypatch):
    clauses = [("1", "Điều 1. Thông tin các bên"), ("2", "Điều 2. Thử việc\nThử việc 90 ngày."),
               ("3", "Điều 3. Thời giờ làm việc\n10 giờ/ngày."), ("4", "Điều 4. Chấm dứt hợp đồng\nBáo trước 90 ngày.")]
    seen = {}

    class Repo:
        def list_clauses(self, contract_id):
            seen["contract"] = contract_id
            return clauses

    def fake_augment(docs, focus, as_of_date, *, contract_context="", articles=None, limit=5):
        seen["articles"], seen["limit"] = articles, limit
        return [Document(page_content="x" * 5000, metadata={"role": "topic_anchor", "path": f"l.D{a}"}) for a in articles]

    async def no_memory(_):
        return ""

    monkeypatch.setattr(qa, "get_contract_chunks", lambda: Repo())
    monkeypatch.setattr(qa, "retrieve_contract", lambda *a, **k: [])
    monkeypatch.setattr(qa, "retrieve_legal", lambda *a, **k: [])
    monkeypatch.setattr(qa, "augment_legal_evidence", fake_augment)
    monkeypatch.setattr(qa, "load_qa_memory", no_memory)
    result = asyncio.run(qa._retrieve_node({
        "messages": [HumanMessage(content="Hợp đồng này có điều khoản nào trái quy định pháp luật lao động không?")],
        "contract_id": "c1", "as_of_date": None,
    }))
    assert seen["contract"] == "c1"
    assert result["_whole_contract"] is True
    assert result["_valid_clause_numbers"] == ["1", "2", "3", "4"]
    # Main article of each Điều first (thông tin các bên 21, thử việc 24, giờ làm 105, chấm dứt 35), then the rest, capped.
    assert seen["articles"][:4] == (21, 24, 105, 35) and len(seen["articles"]) <= qa._WHOLE_LAW_ARTICLES
    assert result["_max_score"] is None
    assert "x" * (qa._WHOLE_LAW_CHARS + 1) not in result["_legal_context"]


def test_single_clause_question_keeps_top_k_path(monkeypatch):
    class Repo:
        def list_clauses(self, contract_id):
            raise AssertionError("not a whole-contract question")

        def get_text_by_clause(self, contract_id, number):
            return None

    async def no_memory(_):
        return ""

    monkeypatch.setattr(qa, "get_contract_chunks", lambda: Repo())
    monkeypatch.setattr(qa, "retrieve_contract", lambda *a, **k: [
        Document(page_content="Điều 5. Lương", metadata={"clause_number": "5", "score": 0.9})])
    monkeypatch.setattr(qa, "retrieve_legal", lambda *a, **k: [])
    monkeypatch.setattr(qa, "load_qa_memory", no_memory)
    result = asyncio.run(qa._retrieve_node({
        "messages": [HumanMessage(content="Lương được trả vào ngày nào?")], "contract_id": "c1", "as_of_date": None}))
    assert result["_whole_contract"] is False


def test_prohibition_heading_labels_each_clause_as_banned():
    text = ("Điều 17. Hành vi người sử dụng lao động không được làm khi giao kết, thực hiện hợp đồng lao động\n"
            "1. Giữ bản chính giấy tờ tùy thân.\n2. Yêu cầu người lao động bảo đảm bằng tiền.")
    out = qa._mark_prohibitions(text)
    assert "1. [CẤM] Giữ bản chính" in out and "2. [CẤM] Yêu cầu" in out
    plain = "Điều 105. Thời giờ làm việc bình thường\n1. Không quá 08 giờ."
    assert qa._mark_prohibitions(plain) == plain
