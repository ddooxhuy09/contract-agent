import asyncio
import json

import pytest

from app.agents import qa_agent as qa, risk_flagger as rf


@pytest.mark.parametrize('issue', [
    'Giữ bản chính hộ chiếu không có căn cứ pháp lý cho phép, trái Điều 17.',
    'Không có căn cứ pháp lý cho phép công ty cắt lương thay kỷ luật.',
])
def test_lack_of_permission_is_not_missing_citation(issue):
    body='Công ty giữ bản chính hộ chiếu trong 06 tháng.'
    result={'severity':'critical','loai':'vi_pham','title':'Hành vi bị cấm',
            'issue':issue,'missing_content':[],'contract_quote':body}
    assert rf._judgement_feedback(result,body)==''


@pytest.mark.parametrize('issue', [
    'Điều khoản thiếu căn cứ pháp lý vì không trích dẫn luật.',
    'Ngữ cảnh không có căn cứ pháp luật để đối chiếu.',
])
def test_missing_sources_still_cannot_become_contract_defects(issue):
    body='Trả lương đúng hạn.'
    result={'severity':'warning','issue':issue,'missing_content':[],'contract_quote':body}
    assert rf._judgement_feedback(result,body)


def test_period_qa_feedback_does_not_rewrite_or_hide_real_limits():
    body='Trong 06 tháng đầu, công ty đóng BHXH bắt buộc cho nhân viên.'
    bad='## Kết luận\n**Sai** - công ty chỉ đóng trong 06 tháng đầu.'
    assert qa._period_answer_feedback(bad,body)
    assert not qa._period_answer_feedback('Đúng. Không thể suy ra chỉ đóng trong 06 tháng đầu.',body)
    assert not qa._period_answer_feedback(bad,'Chỉ '+body)
    assert not qa._period_answer_feedback(bad,body+' Sau đó công ty ngừng đóng BHXH.')
    assert not qa._period_answer_feedback(bad,'Không có hợp đồng liên quan.')


def test_both_qa_guards_use_existing_retry_without_choosing_gold(monkeypatch):
    class Model:
        result={'answer':'## Kết luận\n**Sai** - công ty chỉ đóng trong 06 tháng đầu.',
                'cited_clauses':[], 'needs_clarification':False}
        async def ainvoke(self,messages):
            return type('Response',(),{'content':json.dumps(self.result)})()
    monkeypatch.setattr(qa,'get_chat_model',lambda *a,**k:Model())
    state={**qa._qa_input('Điều khoản đúng hay sai?','none','groq'),
           '_contract_context':'Trong 06 tháng đầu, công ty đóng BHXH bắt buộc cho nhân viên.'}
    out=asyncio.run(qa._generate_node(state))
    assert out['_parse_ok'] is False and 'messages' not in out
    assert 'loại trừ' in out['_answer_feedback']
    Model.result={'needs_clarification':True,'clarification_question':
                  'Theo quy định pháp luật, ngày nhận hồ sơ có được tính vào thời hạn hay không?'}
    out=asyncio.run(qa._generate_node({**state,'_general_question':True}))
    assert not out['_parse_ok'] and 'messages' not in out
    assert 'Không hỏi người dùng' in out['_answer_feedback']
    assert not qa._asks_user_for_legal_rule('Hồ sơ hợp lệ được nhận ngày nào?')


def test_clause_prompt_separates_context_and_global_completeness(monkeypatch):
    prompts=[]
    def complete(prompt,**kwargs):
        prompts.append(prompt)
        return json.dumps({'severity':'ok','issue':''})
    monkeypatch.setattr(rf,'chat_completion',complete)
    rf._judge('nguyên văn và luật','groq','1',contract_text='Người lao động 30 tuổi.')
    assert 'bước checklist riêng' in prompts[0]
    assert 'không chuyển lời thỏa thuận' in prompts[0]
    assert 'lời cho phép thực sự' in prompts[0]


def test_requirement_list_point_inherits_only_its_own_paragraph():
    point='đ) Mức lương theo công việc, hình thức trả lương;'
    law='Điều 21. Nội dung hợp đồng\n1. Hợp đồng lao động phải có những nội dung chủ yếu sau đây:\n'+point
    body='Hợp đồng dẫn chiếu pháp luật.'
    result={'severity':'info','loai':'thieu_noi_dung','issue':'Chưa ghi mức lương.',
            'missing_content':['mức lương'],'contract_quote':body,'contract_requirement_quote':point}
    assert rf._judgement_feedback(result,body,law)==''
    assert not rf._contract_requirement_supported(point,law.replace(point,'e) Địa điểm làm việc;'))
    assert not rf._contract_requirement_supported(point,law.replace('\n'+point,'\n2. Các bên có thể thỏa thuận:\n'+point))
    assert not rf._contract_requirement_supported(point,law.replace('\n'+point,'\nĐiều 22. Thực hiện hợp đồng\n'+point))
    duty='Người sử dụng lao động phải trả lãi khi trả chậm.'
    assert not rf._contract_requirement_supported(duty,law+'\nĐiều 97. Trả lương\n'+duty)


def test_quote_cannot_come_from_applicability_context_instead_of_clause():
    body='Người lao động 30 tuổi.'
    other='Công ty phạt tiền khi đi muộn.'
    result={'severity':'critical','issue':'Phạt tiền trái luật.','missing_content':[],
            'contract_quote':other}
    assert rf._judgement_feedback(result,body+'\n'+other,quote_text=body)
    assert rf._judgement_feedback(result,body+'\n'+other,quote_text=body+'\n'+other)==''


def test_semantic_retry_uses_original_sources_and_same_two_attempts(monkeypatch):
    prompts=[]
    wrong={'severity':'warning','issue':'Hợp đồng thiếu căn cứ vì không trích dẫn luật.',
           'contract_quote':'Người lao động 30 tuổi.','missing_content':[]}
    outputs=iter([wrong,{'severity':'ok','issue':''}])
    def complete(prompt,**kwargs):
        prompts.append(prompt)
        return json.dumps(next(outputs))
    monkeypatch.setattr(rf,'chat_completion',complete)
    result=rf._judge('schema và nguồn ban đầu','groq','1',contract_text='Người lao động 30 tuổi.',
        clause_text='Người lao động 30 tuổi.',source_context='[Nguồn thật] Điều 21. Hợp đồng...')
    assert result['severity']=='ok' and len(prompts)==2
    assert 'current_clause' in prompts[1] and '[Nguồn thật]' in prompts[1]
    assert 'chỉ dùng thông tin' in prompts[1].lower()
    assert 'quote_source' in prompts[1] and 'Không coi việc hợp đồng' in prompts[1]


@pytest.mark.parametrize('answer', [
    'Vì không có quy định loại trừ ngày nghỉ cuối tuần, hạn chót là ngày 20/4/2024.',
    'Điều luật không nêu ngày nghỉ; vì vậy Chủ nhật vẫn là ngày cuối hạn.',
])
def test_calendar_silence_guard_covers_claim_before_or_after_connector(answer):
    assert qa._calendar_answer_feedback(answer,'Ngày 1/4/2024 đến 21/4/2024?')
    assert not qa._calendar_answer_feedback(
        'Nguồn không có quy định ngày nghỉ; chưa thể khẳng định hạn chót là Chủ nhật.',
        'Ngày 1/4/2024 đến 21/4/2024?')


def test_company_context_does_not_copy_a_later_operating_clause():
    from app.agents.labor_completeness import extract_job_context
    text=('Công ty Cổ phần Công nghệ ABC\nĐiều 1. Bối cảnh\nNgười lao động 30 tuổi.\n'
          'Điều 2. Thỏa thuận\nCông ty phạt tiền khi đi muộn.')
    result=extract_job_context(text)
    assert 'Công nghệ ABC' in result and '30 tuổi' in result
    assert 'phạt tiền' not in result
    assert 'phạt tiền' not in extract_job_context(text.split('\n',1)[1])


def test_nonperiodic_wage_is_a_positive_conflict_not_a_missing_quote():
    body='Tiền lương tháng được trả khi công ty có lợi nhuận, không có kỳ hạn cố định.'
    result={'severity':'critical','loai':'vi_pham','issue':'Thỏa thuận không quy định kỳ trả lương cố định.',
            'missing_content':['thời điểm trả lương định kỳ'],'contract_quote':body}
    law='Điều 97. Thời điểm trả lương phải được ấn định vào một thời điểm có tính chu kỳ.'
    assert rf._judgement_feedback(result,body,law)==''
    assert rf._judgement_feedback(result,body,'Nguồn không liên quan.')
    assert rf._judgement_feedback(result,'Trả lương theo quy định.',law)
    assert rf._judgement_feedback({**result,'loai':'thieu_noi_dung'},body,law)


def test_deadline_silence_guard_handles_reverse_causality():
    answer=('Đúng. Thời hạn kết thúc vào ngày 21/4/2024, bất kể đó là Chủ nhật '
            'vì luật không quy định điều chỉnh ngày nghỉ.')
    assert qa._calendar_answer_feedback(answer,'Ngày 1/4/2024 đến 21/4/2024?')
    assert not qa._calendar_answer_feedback(
        'Nguồn không quy định ngày nghỉ; chưa thể chốt hạn chót.',
        'Ngày 1/4/2024 đến 21/4/2024?')


def test_first_day_claim_requires_matching_source_instead_of_assumption():
    answer='Ngày nhận hồ sơ là ngày thứ nhất, nên hạn chót là ngày 20/4/2024.'
    question='Hồ sơ nhận ngày 1/4/2024, hạn đến 21/4/2024?'
    assert qa._calendar_answer_feedback(answer,question,'Trong thời hạn 20 ngày kể từ ngày nhận hồ sơ.')
    assert not qa._calendar_answer_feedback(answer,question,'Quy định áp dụng: ngày nhận hồ sơ là ngày thứ nhất.')
    assert qa._calendar_answer_feedback(
        'Luật không quy định điều chỉnh ngày cuối kỳ khi rơi vào cuối tuần, vì vậy hạn chót không kéo dài.',
        question)


def test_norm_question_including_receipt_date_is_not_missing_fact():
    assert qa._asks_user_for_legal_rule(
        'Trong quy định pháp luật, thời hạn 20 ngày kể từ ngày nhận được hồ sơ được tính bao gồm ngày nhận hồ sơ hay không?')
    assert qa._asks_user_for_legal_rule('Thời hạn có tính cả ngày nộp hồ sơ không?')
    assert not qa._asks_user_for_legal_rule('Cơ quan xác nhận nhận đủ hồ sơ ngày nào?')


def test_semantic_retry_demands_comparison_and_typed_lists_without_waiving_validation(monkeypatch):
    outputs=iter([
        {'severity':'info','loai':'gop_y','issue':'Không nêu mức tối thiểu làm thêm.',
         'missing_content':['mức tối thiểu'],'contract_quote':'Tỷ lệ tính trên tiền lương giờ.'},
        {'severity':'info','loai':'thieu_noi_dung','issue':'Thiếu nội dung mức tối thiểu.',
         'missing_content':'mức tối thiểu','contract_quote':'Tỷ lệ tính trên tiền lương giờ.'},
    ])
    prompts=[]
    def complete(prompt,**kwargs):
        prompts.append(prompt)
        return json.dumps(next(outputs))
    monkeypatch.setattr(rf,'chat_completion',complete)
    with pytest.raises(rf.JudgeUnparsable):
        rf._judge('nguyên văn và luật','groq','1',verify_rule=True,
                  contract_text='Tỷ lệ tính trên tiền lương giờ.',clause_text='Tỷ lệ tính trên tiền lương giờ.',
                  legal_text='Làm thêm được trả ít nhất 150%.')
    assert len(prompts)==2
    assert '"missing_content": []' in prompts[1]
    assert '"requires_writing_in_contract_quote"' in prompts[1]
    assert '"conflicting_law_quote"' in prompts[1]
