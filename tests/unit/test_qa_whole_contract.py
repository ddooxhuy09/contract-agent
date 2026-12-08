import asyncio

import pytest

from langchain_core.documents import Document
from langchain_core.messages import HumanMessage

import app.agents.qa_agent as qa


def test_whole_contract_question_detection():
    assert qa.asks_whole_contract("Hợp đồng này có điều khoản nào trái quy định pháp luật lao động không?")
    assert qa.asks_whole_contract("Hợp đồng có điều khoản nào gây rủi ro cho người lao động không?")
    assert qa.asks_whole_contract("Rà soát toàn bộ hợp đồng giúp tôi")
    assert not qa.asks_whole_contract("Điều 5 của hợp đồng có trái luật không?")  # names one Điều
    assert not qa.asks_whole_contract("Thời gian thử việc tối đa là bao lâu?")


@pytest.mark.parametrize('question',[
    'hợp đồng của tôi sai cái gì sửa như nào?',
    'Hợp đồng của mình có vấn đề gì, nên sửa ra sao?',
    'Hợp đồng này cần sửa gì?',
    'Hợp đồng sai ở đâu?',
    'Có lỗi gì trong hợp đồng của tôi?',
])
def test_natural_overall_diagnosis_reads_whole_contract(question):
    assert qa.asks_whole_contract(question)


@pytest.mark.parametrize('question',[
    'Điều 3 trong hợp đồng của tôi sai gì, sửa như nào?',
    'Hợp đồng của tôi quy định báo trước bao nhiêu ngày?',
    'Lương trong hợp đồng có vấn đề gì?',
    'Bản sửa Điều 4 của tôi sai ở đâu?',
])
def test_scoped_questions_do_not_become_whole_contract_reviews(question):
    assert not qa.asks_whole_contract(question)


def test_logged_question_fetches_missing_articles_instead_of_top_k_chunks(monkeypatch):
    clauses=[('Preamble','Căn cứ pháp luật'),('1','Điều 1. Thông tin các bên'),
             ('2','Điều 2. Mức lương'),('3','Điều 3. '+('Thời giờ làm việc. '*500)),
             ('4','Điều 4. '+('Chấm dứt hợp đồng. '*300)),('6','Điều 6. Thỏa thuận khác'),
             ('Phụ lục','Phụ lục hợp đồng')]
    class Repo:
        def list_clauses(self,contract_id):
            assert contract_id=='owned-contract'
            return clauses
    async def no_memory(_):
        return ''
    monkeypatch.setattr(qa,'get_contract_chunks',lambda:Repo())
    monkeypatch.setattr(qa,'retrieve_contract',lambda *a,**k:pytest.fail('overall diagnosis must not use top-k'))
    monkeypatch.setattr(qa,'retrieve_legal',lambda *a,**k:[])
    monkeypatch.setattr(qa,'augment_legal_evidence',lambda docs,*a,**k:docs)
    monkeypatch.setattr(qa,'load_qa_memory',no_memory)
    result=asyncio.run(qa._retrieve_node(qa._qa_input('hợp đồng của tôi sai cái gì sửa như nào?','owned-contract','standard')))
    assert result['_whole_contract']
    assert {'1','2','4'}<=set(result['_valid_clause_numbers'])
    assert '[Điều 1]' in result['_contract_context'] and '[Điều 2]' in result['_contract_context']
    assert '[Điều 4]' in result['_contract_context']
    assert len(result['_contract_context'])>8000
    assert qa._verified_contract_citations(['2','4','1'],set(result['_valid_clause_numbers']))==['2','4','1']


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
    # Main article of each Điều first, then every secondary topic without an article cap.
    assert seen["articles"][:4] == (21, 24, 105, 35)
    assert seen["limit"] is None
    assert result["_max_score"] is None
    assert result["_legal_context"].count("x" * 5000) == len(seen["articles"])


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


@pytest.mark.parametrize("has_anchor", [True, False])
def test_whole_contract_keeps_last_clause_and_full_law_after_old_caps(monkeypatch, has_anchor):
    class Repo:
        def list_clauses(self, contract_id):
            return [("1", "Điều 1. " + "Nội dung hợp đồng. " * 1100),
                    ("99", "Điều 99. Điều khoản cuối cần kiểm tra.")]

    law = "Điều 17. Quy định và điều kiện áp dụng.\n" + "Nội dung luật. " * 1300 + "\nNgoại lệ ở cuối Điều."
    documents = [Document(page_content=law, metadata={"role": "topic_anchor" if has_anchor else "retrieved"})]

    async def no_memory(_):
        return ""

    monkeypatch.setattr(qa, "get_contract_chunks", lambda: Repo())
    monkeypatch.setattr(qa, "retrieve_contract", lambda *a, **k: pytest.fail("whole review must not use top-k"))
    monkeypatch.setattr(qa, "retrieve_legal", lambda *a, **k: documents)
    monkeypatch.setattr(qa, "augment_legal_evidence", lambda docs, *a, **k: docs)
    monkeypatch.setattr(qa, "matching_law_blurbs", lambda _: ["Căn cứ bổ sung."])
    monkeypatch.setattr(qa, "load_qa_memory", no_memory)
    result = asyncio.run(qa._retrieve_node({
        "messages": [HumanMessage(content="Rà soát toàn bộ hợp đồng giúp tôi")],
        "query": "truy vấn đã viết lại", "contract_id": "long-contract",
    }))

    assert len(result["_contract_context"]) > 16000
    assert "[Điều 99] Điều 99. Điều khoản cuối cần kiểm tra." in result["_contract_context"]
    assert law in result["_legal_context"]
    assert result["_valid_clause_numbers"] == ["1", "99"]
    assert result["_whole_contract"] is True


def test_whole_contract_without_clauses_does_not_fall_back_to_partial_context(monkeypatch):
    legal_calls = []
    class Repo:
        def list_clauses(self, contract_id):
            return []

    async def no_memory(_):
        return ""

    monkeypatch.setattr(qa, "get_contract_chunks", lambda: Repo())
    monkeypatch.setattr(qa, "retrieve_contract", lambda *a, **k: pytest.fail("must not review only top-k"))
    monkeypatch.setattr(qa, "retrieve_legal", lambda query, **k: legal_calls.append(query) or [])
    monkeypatch.setattr(qa, "load_qa_memory", no_memory)
    result = asyncio.run(qa._retrieve_node({
        "messages": [HumanMessage(content="Rà soát toàn bộ hợp đồng giúp tôi")], "contract_id": "missing",
    }))
    assert result["_has_context"] is False
    assert len(legal_calls) == 1
    assert result["_valid_clause_numbers"] == []
    assert qa._route_after_retrieve({**result, "attempts": qa._MAX_RETRIEVAL_ATTEMPTS}) == "refusal"


def test_whole_contract_keeps_topics_beyond_fourteen_articles(monkeypatch):
    monkeypatch.setattr(qa, "topic_articles", lambda text: (int(text), int(text) + 100))
    articles = qa._whole_contract_articles([Document(page_content=str(i)) for i in range(1, 21)])
    assert set(articles) == {*range(1, 21), *range(101, 121)}
