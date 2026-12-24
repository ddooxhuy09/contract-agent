import asyncio
import json

import pytest
from langchain_core.documents import Document
from langchain_core.messages import AIMessage, HumanMessage

import app.agents.qa_agent as qa
from app.infrastructure.retrieval.query_rewrite import ground_qa_retrieval_query, revision_review_context


@pytest.mark.parametrize("question", [
    'Tôi muốn sửa Điều 4 thành: "NLĐ được nghỉ hằng năm 12 ngày". Đúng luật không?',
    'Thay điều khoản này bằng: "Công ty không giữ bản chính giấy tờ" có được không?',
    'Bản sửa đổi: "Lương được trả ngày 5 hằng tháng". Kiểm tra giúp tôi.',
    'Kiểm tra phương án mới về thời giờ làm việc giúp tôi.',
])
def test_revision_intent_keeps_user_text(question):
    assert revision_review_context(question) == question


@pytest.mark.parametrize("question", [
    "Điều 4 có trái luật không?", "Luật sửa đổi Bộ luật Lao động có hiệu lực khi nào?",
    "Hợp đồng có điều khoản nào trái luật?", "Sửa điều khoản nào trong hợp đồng?",
])
def test_ordinary_questions_do_not_become_proposed_text(question):
    assert revision_review_context(question) == ""


@pytest.mark.parametrize('question', [
    'Phụ lục không sửa hợp đồng: lương ghi khác nội dung chính. Áp dụng văn bản nào?',
    'Chưa được thay đổi hợp đồng: hai bên cần làm gì để điều chỉnh công việc?',
    'Tôi không muốn sửa thành: "Nghỉ một ngày". Quy định hiện hành là gì?',
])
def test_negated_edit_in_scenario_is_not_a_revision_request(question):
    assert revision_review_context(question) == ''


def test_negation_does_not_hide_separate_affirmative_edit_request():
    question = 'Không sửa tiền lương. Tôi muốn thay Điều 7 bằng: "Trả giấy tờ khi kết thúc hợp đồng". Kiểm tra giúp tôi.'
    assert revision_review_context(question) == question


@pytest.mark.parametrize("question", [
    "Tôi muốn thảo luận và tìm phương án sửa cho Điều 2. Tôi nên sửa lương thành bao nhiêu mới phù hợp?",
    "Tôi nên đổi lương thành bao nhiêu?",
    "Tôi muốn sửa Điều 2 bằng gì mới đúng luật?",
])
def test_asking_for_replacement_value_is_not_supplied_wording(question):
    assert revision_review_context(question) == ""
    assert revision_review_context(question, [AIMessage(content="## Gợi ý câu chữ\n> Lương trả ngày 5.")]) == ""


def test_replacement_value_question_uses_explanation_without_forcing_a_proposal(monkeypatch):
    question = "Tôi muốn thảo luận và tìm phương án sửa cho Điều 2. Tôi nên sửa lương thành bao nhiêu mới phù hợp?"
    class Model:
        async def ainvoke(self, messages):
            assert qa.QA_DIRECT_LEGAL_SYSTEM_PROMPT in messages[0].content
            return type("Response", (), {"content": json.dumps({"answer": "Cần xác định nơi làm việc và thời điểm áp dụng trước khi chốt mức lương.", "needs_clarification": False})})()
    monkeypatch.setattr(qa, "get_chat_model", lambda *args, **kwargs: Model())
    state = {**qa._qa_input(question, "c", "gemini", context={"thread_id": "test"}), "_contract_context": "[Điều 2] Tiền lương", "_legal_context": "Chưa có mức lương theo vùng."}
    result = asyncio.run(qa._generate_node(state))
    assert result["_parse_ok"] and result["messages"][0].additional_kwargs["proposals"] == []


@pytest.mark.parametrize('question', [
    'tôi muốn sửa chế độ bảo hiểm cụ thể hơn nữa',
    'Tôi muốn sửa Điều 3 cho chi tiết hơn.',
    'Tôi muốn viết lại chế độ bảo hiểm trong hợp đồng.',
])
def test_request_to_draft_without_supplied_wording_is_not_a_revision_review(question):
    assert revision_review_context(question) == ''
    history = [HumanMessage(content=question), AIMessage(content='Đang tìm phương án sửa.')]
    assert revision_review_context('Vậy có đúng luật không?', history) == ''


@pytest.mark.parametrize('question', [
    'Đề xuất sửa Điều 2 hoàn chỉnh, bắt đầu bằng tiêu đề Điều 2, để tôi kiểm tra và áp dụng.',
    'Hãy đề xuất thay toàn bộ Điều 2 để bỏ quy định phạt tiền 200.000 đồng và khấu trừ lương khi vi phạm nội quy. '
    'Giữ nguyên mức lương 12.000.000 đồng/tháng, trả bằng chuyển khoản vào ngày 05 tháng kế tiếp. '
    'Tạo một thẻ đề xuất sửa Điều 2 hoàn chỉnh, bắt đầu bằng tiêu đề Điều 2, để tôi kiểm tra và áp dụng. Không sửa Điều khác.',
    'Viết lại Điều 2, bắt đầu   bằng tiêu đề và giữ nguyên lương. Kiểm tra nguồn trước khi đề xuất.',
])
def test_draft_formatting_cue_is_not_replacement_wording(question):
    assert revision_review_context(question) == ''


def test_formatting_cue_does_not_hide_an_actual_supplied_revision():
    question = 'Tôi sửa Điều 2 thành: "Không áp dụng phạt tiền thay xử lý kỷ luật". Bản sửa bắt đầu bằng tiêu đề Điều 2. Kiểm tra giúp tôi.'
    assert revision_review_context(question) == question


def test_followup_uses_last_user_proposal_without_ai_conclusions():
    proposal = 'Tôi sửa Điều 4 thành: "Nghỉ hằng năm 12 ngày".'
    history = [HumanMessage(content=proposal), AIMessage(content="Sai luật vì phạt tiền.")]
    context = revision_review_context("Vậy bản đó có đúng luật không?", history)
    assert proposal in context
    assert "phạt tiền" not in context
    assert revision_review_context("Lương ở Điều 3 được trả lúc nào?", history) == ""
    history.append(HumanMessage(content="Lương ở Điều 3 được trả lúc nào?"))
    assert revision_review_context("Vậy có được không?", history) == ""


def test_new_proposal_replaces_previous_draft_instead_of_merging_topics():
    old = HumanMessage(content='Tôi sửa Điều 4 thành: "Phạt tiền 500.000 đồng".')
    new = 'Tôi sửa lại thành: "Công ty chỉ xử lý kỷ luật theo quy định pháp luật, không phạt tiền".'
    assert revision_review_context(new, [old]) == new


@pytest.mark.parametrize("question", [
    "Tôi muốn sửa Điều 4 khoản (i). Bản mới đã đúng luật chưa?",
    "Bản mới có đúng luật không?",
    "Vậy bản đó có được không?",
    "Câu chữ bạn vừa gợi ý có hợp pháp không?",
    "Nếu áp dụng bản mới vừa gợi ý thì có nên giữ khoản phạt tiền cũ ở Điều 4 để cân bằng hợp đồng không?",
])
def test_followup_uses_suggested_wording_without_old_proposal_or_verdict(question):
    history = [
        HumanMessage(content='Tôi sửa Điều 4 thành: "Nghỉ hằng năm 5 ngày".'),
        AIMessage(content="## Đánh giá bản sửa\nBản cũ sai luật.\n## Nội dung đề xuất\n> Nghỉ 5 ngày.\n"
                  "## Gợi ý câu chữ\nCó thể thay bằng:\n> NLĐ được nghỉ hằng năm 12 ngày.\n> Hưởng nguyên lương.\n"
                  "## Điều khoản liên quan\nĐiều 3.\n## Nguồn pháp luật đối chiếu\n> Điều 113."),
    ]
    context = revision_review_context(question, history)
    assert "NLĐ được nghỉ hằng năm 12 ngày.\nHưởng nguyên lương." in context
    assert "5 ngày" not in context and "sai luật" not in context and "Điều 113" not in context
    query = ground_qa_retrieval_query(question, history, ["Phạt tiền."])
    assert "12 ngày" in query and "5 ngày" not in query and "Phạt tiền" not in query


def test_suggested_revision_does_not_override_new_wording_or_cross_turns():
    history = [HumanMessage(content="Sửa Điều 4 giúp tôi."), AIMessage(content="## Gợi ý câu chữ\n> Nghỉ 12 ngày.")]
    new = 'Bản mới của tôi: "Người lao động được nghỉ 15 ngày". Đúng luật chưa?'
    assert revision_review_context(new, history) == new
    new = "Bản mới của tôi là NLĐ được nghỉ 15 ngày, đúng luật chưa?"
    assert revision_review_context(new, history) == new
    assert "12 ngày" not in revision_review_context("Bản mới của Điều 3 đúng luật chưa?", history)
    assert "12 ngày" not in revision_review_context("Điều 4 quy định gì?", history)
    history += [HumanMessage(content="Điều 2 trả lương khi nào?"), AIMessage(content="Trả ngày 5.")]
    assert "12 ngày" not in revision_review_context("Bản mới đúng luật chưa?", history)


def test_followup_selects_suggestion_for_requested_contract_article():
    history = [HumanMessage(content="Tôi muốn sửa Điều 4 khoản (i)."), AIMessage(content=
        '## Gợi ý câu chữ\n> **Điều 3**, khoản (i): "Bản chuyển sang Điều 3."\n\n'
        'Nếu giữ nguyên vị trí trong **Điều 4**:\n> "NLĐ được nghỉ hằng năm 12 ngày."\n'
        '## Điều khoản liên quan\nĐiều 3.')]
    context = revision_review_context("Tôi muốn sửa Điều 4 khoản (i). Bản mới đã đúng luật chưa?", history)
    assert "NLĐ được nghỉ hằng năm 12 ngày." in context
    assert "Bản chuyển sang Điều 3" not in context
    assert revision_review_context("Bản mới đúng luật chưa?", history) == "Bản mới đúng luật chưa?"


@pytest.mark.parametrize("answer", [
    "Chưa có bản sửa nào.",
    "## Gợi ý câu chữ\nCó thể giữ nguyên.",
    "## Gợi ý câu chữ\n> Bản A.\n\nHoặc:\n> Bản B.",
])
def test_missing_or_ambiguous_suggestions_do_not_invent_wording(answer):
    question = "Bản mới có đúng luật không?"
    assert revision_review_context(question, [AIMessage(content=answer)]) == question


def test_legal_search_uses_new_topic_even_when_old_clause_and_ai_disagree():
    proposal = 'Tôi sửa Điều 4 thành: "Người lao động được nghỉ hằng năm 12 ngày". Có đúng luật không?'
    query = ground_qa_retrieval_query(proposal, [AIMessage(content="Sa thải vì mang thai.")], ["Kỷ luật phạt tiền."])
    assert "nghỉ hằng năm 12 ngày" in query
    assert "phạt tiền" not in query and "mang thai" not in query


@pytest.mark.parametrize("followup", [False, True])
def test_retrieval_and_generation_separate_original_from_proposal(monkeypatch, followup):
    proposal = 'Tôi sửa Điều 4 thành: "Người lao động được nghỉ hằng năm 12 ngày". Có đúng luật không?'
    question = "Tôi muốn sửa Điều 4 khoản (i). Bản mới đã đúng luật chưa?" if followup else proposal
    history = [
        HumanMessage(content='Tôi sửa Điều 4 thành: "Phạt tiền 500.000 đồng".'),
        AIMessage(content="## Đánh giá bản sửa\nBản cũ sai luật vì phạt tiền.\n"
                  "## Gợi ý câu chữ\n> Người lao động được nghỉ hằng năm 12 ngày"),
    ] if followup else []
    revision = revision_review_context(question, history)
    seen = {}
    old = Document(page_content="Điều 4. Công ty phạt tiền người lao động.", metadata={"clause_number": "4", "score": 0.9})
    law = Document(page_content="Điều 113. Người lao động được nghỉ hằng năm.", metadata={
        "article": 113, "doc_number": "45/2019/QH14", "source_url": "https://example.org/law", "source_element_id": "dieu113"
    })
    prohibition = Document(page_content="Điều 127. Các hành vi bị nghiêm cấm khi xử lý kỷ luật lao động\n2. Phạt tiền, cắt lương thay việc xử lý kỷ luật lao động.", metadata={
        "article": 127, "doc_number": "45/2019/QH14", "role": "topic_anchor",
        "source_url": "https://example.org/law", "source_element_id": "dieu127",
    })
    monkeypatch.setattr(qa, "_retrieve_contract_docs", lambda *args: [old])

    def retrieve(query, **kwargs):
        seen["query"] = query
        return [law]

    def augment(docs, focus, date, **kwargs):
        seen["focus"], seen["articles"] = focus, kwargs["articles"]
        return docs + [prohibition] if 127 in kwargs["articles"] else docs

    async def memory(_):
        return "Bản gốc có vi phạm phạt tiền."

    monkeypatch.setattr(qa, "retrieve_legal", retrieve)
    monkeypatch.setattr(qa, "augment_legal_evidence", augment)
    monkeypatch.setattr(qa, "load_qa_memory", memory)
    state = {"messages": [*history, HumanMessage(content=question)], "contract_id": "revision-test", "provider": "groq"}
    retrieved = asyncio.run(qa._retrieve_node(state))
    assert "phạt tiền" not in seen["query"]
    assert seen["focus"] == revision
    assert 113 in seen["articles"] and 127 in seen["articles"]
    assert "[CẤM]" in retrieved["_legal_context"]
    assert any(source["article"] == 127 for source in retrieved["_legal_evidence"])
    assert retrieved["_revision_context"] == revision
    assert "phạt tiền" in retrieved["_contract_context"]
    assert retrieved["_long_term_memory"] == ""
    assert not retrieved["_whole_contract"]

    class Model:
        async def ainvoke(self, messages):
            seen["prompt"] = "\n".join(message.content for message in messages)
            return type("Response", (), {"content": json.dumps({
                "needs_clarification": False, "answer": "## Đánh giá bản sửa\nCần đối chiếu Điều 113 [L1].",
                "cited_clauses": ["4", "113"], "cited_legal_sources": ["L1"]
            })})()

    monkeypatch.setattr(qa, "get_chat_model", lambda *args, **kwargs: Model())
    result = asyncio.run(qa._generate_node({**state, **retrieved}))
    review_text = revision.split("\n\nYêu cầu tiếp theo của người dùng:", 1)[0]
    assert review_text in seen["prompt"]
    assert review_text in seen["prompt"].split("## Câu hỏi\n", 1)[1].split("## Nội dung đề xuất cần kiểm tra", 1)[0]
    assert '## Bảng mã nguồn của riêng lượt này' in seen['prompt']
    assert '[L1]' in seen['prompt'].split('## Bảng mã nguồn của riêng lượt này', 1)[1]
    assert "Bản cũ sai luật vì phạt tiền" not in seen["prompt"]
    assert "không coi lỗi của bản cũ là lỗi bản mới" in seen["prompt"]
    assert "không khuyên giữ nội dung bị luật cấm" in seen["prompt"]
    assert "Điều 127. Các hành vi bị nghiêm cấm" in seen["prompt"]
    assert "## Gợi ý câu chữ" in seen["prompt"]
    assert "không thay bằng từ gần nghĩa" in seen["prompt"]
    assert "Không tự thêm chế tài, số lần vi phạm" in seen["prompt"]
    assert result["source_clauses"] == ["4"]
    assert "https://example.org/law?tabs=toan-van#dieu113" in result["messages"][0].content


def test_revision_context_resets_between_turns():
    assert qa._qa_input("Điều 2 là gì?", "c", "groq")["_revision_context"] == ""


def test_request_to_redraft_from_review_keeps_old_wording_in_attachment():
    text = ('Đề xuất lại toàn bộ Điều 4 để xử lý các nhận xét trong tài liệu đính kèm. '
            'Chỉ sửa các điểm có căn cứ, giữ nguyên phần còn lại và tạo thẻ đề xuất mới.'
            '\n\nTrích đoạn đính kèm:\nBản nháp cần chỉnh:\nĐiều 4. Câu chữ bản sửa.'
            '\n\nNhận xét kiểm tra:\nKhoản 3 chưa đúng, cần sửa dẫn chiếu.')
    question, attachment = qa.split_qa_turn(text)
    assert revision_review_context(question) == ''
    assert 'Câu chữ bản sửa' in attachment and 'cần sửa dẫn chiếu' in attachment
    assert 'Câu chữ bản sửa' not in question


def test_bound_review_skips_unused_planner_but_keeps_revision_sources(monkeypatch):
    question = 'Tôi muốn sửa Điều 4 thành:\nĐiều 4. Người lao động được nghỉ hằng năm theo luật.\nKiểm tra bản sửa này.'
    old = Document(page_content='Điều 4. Công ty phạt tiền người lao động.', metadata={'clause_number': '4', 'score': 0.9})
    laws = [Document(page_content=f'Điều {number}. Nguồn kiểm tra {number}.', metadata={
        'article': number, 'doc_number': '45/2019/QH14', 'role': 'topic_anchor',
    }) for number in (113, 127)]
    planned, augmented = [], []
    monkeypatch.setattr(qa, '_retrieve_contract_docs', lambda *args: [old])
    monkeypatch.setattr(qa, '_general_legal_query', lambda *args: planned.append(args) or {'query': question})
    monkeypatch.setattr(qa, 'retrieve_legal', lambda *args, **kwargs: laws)
    monkeypatch.setattr(qa, 'complete_legal_articles', lambda docs, date: docs)
    monkeypatch.setattr(qa, 'augment_insurance_evidence', lambda docs, *args: docs)

    def augment(docs, focus, date, **kwargs):
        augmented.append(kwargs)
        return docs

    monkeypatch.setattr(qa, 'augment_legal_evidence', augment)
    outputs = []
    for review_only in (False, True):
        state = qa._qa_input(question, 'c', 'groq', context={'thread_id': 'review:test', 'review_only': review_only})
        outputs.append(asyncio.run(qa._retrieve_node(state)))
    assert len(planned) == 1
    assert all(call['preserve_retrieved'] for call in augmented)
    assert augmented[0]['articles'] == augmented[1]['articles']
    assert {113, 127}.issubset(augmented[1]['articles'])
    for key in ('_contract_context', '_legal_context', '_legal_evidence', '_revision_context', '_valid_clause_numbers'):
        assert outputs[0][key] == outputs[1][key]


def test_bound_review_requests_actionable_sections_and_still_runs_checker(monkeypatch, checker_review):
    seen = {}

    class Model:
        async def ainvoke(self, messages):
            seen['prompt'] = '\n'.join(message.content for message in messages)
            return type('Response', (), {'content': json.dumps(checker_review({
                'answer': '## Kết luận kiểm tra\nCần đối chiếu thêm dữ kiện áp dụng.',
                'needs_clarification': False, 'cited_clauses': [], 'cited_legal_sources': [], 'proposals': [],
            }, messages))})()

    async def checker(result, state, require_coverage):
        seen['checked'] = result['answer']
        return ''

    monkeypatch.setattr(qa, 'get_chat_model', lambda *args, **kwargs: Model())
    monkeypatch.setattr(qa, '_grounding_feedback', checker)
    state = {**qa._qa_input('Tôi muốn sửa Điều 4 thành: Câu chữ bản sửa.', 'c', 'groq', context={'review_only': True, 'thread_id': 'review:test'}),
             '_revision_context': 'Tôi muốn sửa Điều 4 thành: Câu chữ bản sửa.',
             '_contract_context': 'Điều 4. Câu chữ hiện tại.', '_legal_context': 'Nguồn kiểm tra.'}
    result = asyncio.run(qa._generate_node(state))
    assert result['_parse_ok']
    for title in ('## Kết luận kiểm tra', '## Cần chỉnh sửa', '## Cần xác minh', '## Lưu ý khi thực hiện'):
        assert title in seen['prompt']
    assert 'Không tạo danh sách thiếu sót do chưa chép luật' in seen['prompt']
    assert "Trong 'Cần chỉnh sửa' chỉ liệt kê việc cần thay đổi" in seen['prompt']
    assert 'không liệt kê lại từng khoản đã đạt' in seen['prompt']
    assert 'không rút gọn bằng cách bỏ điều kiện' in seen['prompt'] or 'không rút gọn bằng cách bỏ ' in seen['prompt']
    assert seen['checked'].startswith('## Kết luận kiểm tra')


def test_known_suggested_wording_is_not_asked_for_again(monkeypatch):
    calls = []

    class Model:
        async def ainvoke(self, messages):
            calls.append("\n".join(message.content for message in messages))
            payload = {"needs_clarification": True, "clarification_question": "Vui lòng cung cấp nội dung bản sửa."} if len(calls) == 1 else {
                "needs_clarification": False, "answer": "Bản 12 ngày phù hợp trong phạm vi nguồn đã có.", "cited_clauses": [],
            }
            return type("Response", (), {"content": json.dumps(payload)})()

    monkeypatch.setattr(qa, "get_chat_model", lambda *args, **kwargs: Model())
    state = {**qa._qa_input("Bản mới đúng luật chưa?", "c", "groq"),
             "_revision_context": "Bản sửa đã gợi ý ở lượt trước:\nNghỉ hằng năm 12 ngày.",
             "_legal_context": "Điều 113: Nghỉ hằng năm 12 ngày."}
    first = asyncio.run(qa._generate_node(state))
    assert not first["_parse_ok"] and "messages" not in first
    assert qa._route_after_generate({**state, **first}) == "generate"
    second = asyncio.run(qa._generate_node({**state, **first}))
    assert second["_parse_ok"] and not second["needs_clarification"]
    assert "Câu chữ bản sửa đã có" in calls[1]


def test_suggested_draft_must_not_invent_numeric_thresholds():
    answer = "## Đánh giá bản sửa\nChưa phù hợp.\n## Gợi ý câu chữ\nNếu đi muộn **3 lần** thì kéo dài nâng lương **06 tháng**.\n## Điều khoản liên quan\nĐiều 4."
    context = "Phạt 100.000 đồng. Điều 124: kéo dài thời hạn nâng lương không quá 06 tháng."
    assert qa._unsupported_revision_quantities(answer, context) == ["3 lần"]
    assert qa._unsupported_revision_quantities("## Gợi ý câu chữ\nNghỉ 12 ngày.", "Nghỉ 12 ngày.") == []
    assert qa._unsupported_revision_quantities("## Gợi ý câu chữ\nKhông quá 6 tháng.", "Không quá 06 tháng.") == []


def test_unsupported_suggestion_reuses_bounded_generate_retry(monkeypatch):
    calls = []

    class Model:
        async def ainvoke(self, messages):
            calls.append("\n".join(message.content for message in messages))
            answer = "## Gợi ý câu chữ\nPhạt khi vi phạm 3 lần." if len(calls) == 1 else "## Gợi ý câu chữ\nKhông phạt tiền."
            return type("Response", (), {"content": json.dumps({"answer": answer, "cited_clauses": []})})()

    monkeypatch.setattr(qa, "get_chat_model", lambda *args, **kwargs: Model())
    state = {**qa._qa_input("Tôi sửa điều khoản thành: không phạt tiền", "c", "groq"),
             "_revision_context": "Không phạt tiền.", "_legal_context": "Cấm phạt tiền."}
    first = asyncio.run(qa._generate_node(state))
    assert first["_parse_ok"] is False and "messages" not in first
    assert first["_revision_feedback"] == "3 lần"
    second = asyncio.run(qa._generate_node({**state, **first}))
    assert second["_parse_ok"] is True
    assert "Bỏ các ngưỡng sau" in calls[1] and "3 lần" in calls[1]


@pytest.mark.parametrize('payload', [
    {'answer':'Đề xuất: kind: "replace", revised_text: "Điều 3. Mới"','proposals':[]},
    {'answer':'Điều 3. Mới','proposals':[]},
])
def test_collaboration_retries_instead_of_exposing_wire_fields_or_unactionable_draft(monkeypatch,payload):
    class Model:
        async def ainvoke(self,messages):
            return type('Response',(),{'content':json.dumps(payload)})()
    monkeypatch.setattr(qa,'get_chat_model',lambda *a,**k:Model())
    state = {**qa._qa_input('Hãy đề xuất toàn văn Điều 3 thay thế','c','groq',context={'version_id':'v1','thread_id':'t'}),'_contract_context':'Điều 3. Cũ'}
    result=asyncio.run(qa._generate_node(state))
    assert result['_parse_ok'] is False and 'messages' not in result
    assert result['_collaboration_feedback']


def test_explicit_request_to_only_reference_law_does_not_copy_numeric_thresholds(monkeypatch):
    class Model:
        async def ainvoke(self,messages):
            return type('Response',(),{'content':json.dumps({'answer':'Đề xuất đã có.','proposals':[{'kind':'replace','clause_number':'3','revised_text':'Điều 3. Kéo dài thời hạn nâng lương không quá 06 tháng.'}]})})()
    monkeypatch.setattr(qa,'get_chat_model',lambda *a,**k:Model())
    question='Soạn toàn văn Điều 3. Chỉ dẫn chiếu pháp luật, không chép thêm ngưỡng số kể cả từ luật.'
    state={**qa._qa_input(question,'c','groq',context={'thread_id':'t','version_id':'v'}),'_legal_context':'Điều 124: Kéo dài thời hạn nâng lương không quá 06 tháng.'}
    result=asyncio.run(qa._generate_node(state))
    assert result['_parse_ok'] is False and '06 tháng' in result['_collaboration_feedback']
@pytest.mark.parametrize('question,expected',[
    ('Bản sửa đó đã đúng luật chưa?','Điều 3. Cấm phạt tiền.'),
    ('Điều 3 trong bản sửa đó đã đúng luật chưa?','Điều 3. Cấm phạt tiền.'),
])
def test_followup_resolves_structured_proposal_without_copying_it_into_display_answer(question,expected):
    messages=[HumanMessage(content='Hãy soạn lại Điều 3.',additional_kwargs={'version_id':'v'}),
              AIMessage(content='Đề xuất rút gọn và giữ điều cấm.',additional_kwargs={'version_id':'v','proposals':[{'clause_number':'3','revised_text':expected}]}),
              HumanMessage(content=question,additional_kwargs={'version_id':'v'})]
    history=qa._revision_messages({'messages':messages,'contract_id':'c','collaboration':{'version_id':'v'}})[:-1]
    context=revision_review_context(question,history)
    assert expected in context and 'Đề xuất rút gọn' not in context
    assert expected in history[-1].content
    assert messages[1].content=='Đề xuất rút gọn và giữ điều cấm.'
    other=qa._revision_messages({'messages':messages,'contract_id':'c','collaboration':{'version_id':'new'}})
    assert not other


def test_structured_proposal_followup_keeps_ambiguity_and_clause_scope():
    history=[HumanMessage(content='Soạn Điều 3 và bổ sung Điều 6.'),AIMessage(content='Hai đề xuất.',additional_kwargs={'proposals':[
        {'clause_number':'3','revised_text':'Điều 3. Bản sửa ba.'},
        {'clause_number':'6','revised_text':'Điều 6. Bản bổ sung sáu.'},
    ]})]
    assert 'Bản sửa ba' in revision_review_context('Điều 3 trong bản sửa đó đúng luật không?',history)
    assert 'Bản bổ sung sáu' in revision_review_context('Điều 6 trong bản sửa đó đúng luật không?',history)
    ambiguous=revision_review_context('Bản sửa đó đúng luật chưa?',history)
    assert 'Bản sửa ba' not in ambiguous and 'Bản bổ sung sáu' not in ambiguous
    foreign=revision_review_context('Điều 9 trong bản sửa đó đúng luật chưa?',history)
    assert 'Bản sửa ba' not in foreign and 'Bản bổ sung sáu' not in foreign
