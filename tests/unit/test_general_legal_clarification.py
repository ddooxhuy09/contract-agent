import asyncio
import json
import pytest
from app.agents import qa_agent as qa


@pytest.mark.parametrize('text',[
    'Vui lòng cung cấp quy định pháp luật về thời hạn này.',
    'Hãy cho biết căn cứ pháp lý cho cách tính thời hạn?',
    'Có áp dụng quy tắc điều chỉnh ngày nghỉ cuối kỳ không?',
    'Ngày đầu tiên tính là ngày nhận hồ sơ (1/4/2024) hay ngày kế tiếp?',
])
def test_norm_questions_are_not_missing_case_facts(text):
    assert qa._asks_user_for_legal_rule(text)


@pytest.mark.parametrize('text',[
    'Cơ quan xác nhận hồ sơ hợp lệ vào ngày nào?',
    'Giấy hẹn ghi ngày trả kết quả là ngày nào?',
    'Bạn nộp tại tỉnh nào, trực tiếp hay trực tuyến?',
    'Hợp đồng đã chọn pháp luật Việt Nam hay pháp luật Singapore?',
    'Bạn gửi bản quyết định đã nhận để xác định căn cứ pháp lý của vụ việc?',
])
def test_real_missing_facts_remain_valid_clarifications(text):
    assert not qa._asks_user_for_legal_rule(text)


def test_generate_retries_a_norm_question_but_preserves_fact_questions(monkeypatch):
    class Model:
        question='Có áp dụng quy tắc điều chỉnh ngày nghỉ cuối kỳ không?'
        async def ainvoke(self,messages):
            return type('Response',(),{'content':json.dumps({'needs_clarification':True,
                'clarification_question':self.question})})()
    monkeypatch.setattr(qa,'get_chat_model',lambda *a,**k:Model())
    state={**qa._qa_input('Hồ sơ nhận ngày 1/4/2024, thời hạn nào?','none','groq'), '_general_question':True}
    result=asyncio.run(qa._generate_node(state))
    assert not result['_parse_ok'] and 'messages' not in result
    assert 'Không hỏi người dùng' in result['_answer_feedback']
    assert qa._route_after_generate({**state,**result,'generate_attempts':qa._MAX_GENERATE_RETRIES})=='finalize'
    Model.question='Giấy hẹn ghi ngày trả kết quả là ngày nào?'
    result=asyncio.run(qa._generate_node(state))
    assert result['_parse_ok'] and result['needs_clarification']
    assert result['messages'][0].content==Model.question
