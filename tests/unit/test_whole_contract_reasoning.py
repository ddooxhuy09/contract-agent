import json
from types import SimpleNamespace

import pytest
from langchain_core.documents import Document

from app.agents import risk_flagger as rf
from app.agents.labor_completeness import assess_mandatory_fields


@pytest.mark.parametrize('label', ['law.D17.K1', '45/2019/QH14 | law.D17.K1', '[45/2019/QH14 | law.D17.K1 | topic_anchor]'])
def test_source_label_is_canonicalized_without_skipping_quote_validation(label):
    quote = 'Giữ bản chính văn bằng của người lao động.'
    docs = [Document(page_content=quote, metadata={'path':'law.D17.K1','doc_number':'45/2019/QH14','title':'Bộ luật Lao động','status_flag':1})]
    result = {'severity':'critical','evidence_paths':[label], 'legal_citations':[
        {'title':'Điều 17 Bộ luật Lao động','quote':quote,'evidence_path':label}]}
    rf._canonical_evidence_paths(result, docs)
    assert result['evidence_paths'] == ['law.D17.K1']
    assert not rf._citation_feedback(result, docs)
    result['legal_citations'][0]['quote'] = 'Một câu trích khác không có trong nguồn.'
    assert rf._citation_feedback(result, docs)


def test_unknown_or_ambiguous_source_labels_are_not_guessed():
    docs = [Document(page_content='nguồn', metadata={'path':p}) for p in ['law.D17.K1','law.D17.K2']]
    paths = ['unknown.D17.K1','law.D17.K1 | law.D17.K2']
    result = {'evidence_paths': paths.copy(), 'legal_citations': []}
    rf._canonical_evidence_paths(result, docs)
    assert result['evidence_paths'] == paths


def test_retention_violation_is_not_rejected_for_explaining_an_absent_exception():
    text = 'Công ty giữ bản chính bằng tốt nghiệp trong suốt thời gian làm việc.'
    result = {'severity':'critical','loai':'vi_pham','title':'Giữ bản chính bị cấm',
              'issue':'Công ty giữ bản chính văn bằng là hành vi bị cấm.', 'contract_quote':text,
              'missing_content':[], 'reasons':['Điều khoản không nêu việc chỉ xuất trình rồi trả ngay.']}
    assert not rf._judgement_feedback(result, text)
    result.update(issue='Hợp đồng không nêu thủ tục đối chiếu nên trái luật.')
    assert rf._judgement_feedback(result, text)


def test_laws_silence_is_not_classified_as_missing_contract_content():
    text = 'Bồi thường gấp hai lần chi phí đào tạo.'
    result = {'severity':'critical','loai':'vi_pham','title':'Chi phí đào tạo',
              'issue':'Bộ luật Lao động không quy định mức phạt này.', 'contract_quote':text,'missing_content':[]}
    # Citation/entailment still need checking; this is not an omission claim.
    assert not rf._judgement_feedback(result, text)
    result.update(issue='Hợp đồng không quy định nội dung chi phí đào tạo.')
    assert rf._judgement_feedback(result, text)


@pytest.mark.parametrize('original', [False, True])
def test_uncertain_paper_type_is_not_invented_but_real_original_retention_stays_flagged(original):
    text = 'Công ty bảo quản văn bằng, chứng chỉ của nhân viên.'
    if original:
        text += ' Công ty giữ bản chính đến khi hết hợp đồng.'
    else:
        text += ' Nhân viên nộp bản photo sao y.'
    result = {'severity':'warning','loai':'vi_pham','issue':'Công ty giữ bản chính văn bằng trái luật.'}
    assert bool(rf._retention_feedback(result,text)) is (not original)


def test_cross_article_paper_context_and_main_to_annex_pay_context(monkeypatch):
    contents = ['Điều 2. Lương\nLương công việc 20 triệu.',
                'Điều 3. Hồ sơ\nVăn bằng là bản photo sao y.',
                'Điều 4. Nghĩa vụ\nBảo quản văn bằng.',
                'PHỤ LỤC 01\nThưởng có điều kiện trả thêm ngoài lương.']
    monkeypatch.setattr(rf,'get_contract_chunks',lambda:SimpleNamespace(list_contents=lambda _:contents))
    context = rf._referenced_clauses(contents[2],'4','contract')
    assert 'photo sao y' in context and contents[2] not in context
    context = rf._referenced_clauses(contents[0],'2','contract')
    assert 'trả thêm ngoài lương' in context


def test_ocr_quote_feedback_supplies_real_line_but_never_silently_changes_it():
    text = 'Công ty có quyền tạm hoãn chi trả cho đến khi hoàn tắt bàn giao.'
    result = {'severity':'critical','loai':'vi_pham','issue':'Tạm hoãn trả lương.',
              'contract_quote':text.replace('tắt','tất'),'missing_content':[]}
    feedback = rf._judgement_feedback(result,text)
    assert text in feedback and result['contract_quote'] != text


def test_retry_keeps_cross_reading_and_ocr_reasoning_instructions(monkeypatch):
    prompts = []
    responses = iter([{'severity':'invalid'}, {'severity':'ok','loai':'khong_co','issue':''}])
    def chat(prompt, **kwargs):
        prompts.append(prompt)
        return json.dumps(next(responses))
    monkeypatch.setattr(rf,'chat_completion',chat)
    rf._judge('nguồn','fake','1',verify_rule=True,contract_text='Nội dung.',clause_text='Nội dung.')
    assert len(prompts) == 2
    assert all('Không suy việc đang có hai số thành đã trả thiếu' in p for p in prompts)
    assert all('Giữ nguyên cả chữ lỗi OCR' in p for p in prompts)


@pytest.mark.parametrize('text,present', [
    ('Bên B làm việc theo Hợp đông lao động không thời hạn.', True),
    ('Bên B ký hợp đồng không thời hạn.', True),
    ('Nộp hồ sơ không thời hạn.', False),
])
def test_contract_term_synonym_does_not_create_an_ocr_missing_field(text,present):
    term = next(a for a in assess_mandatory_fields(text) if a.field.key == 'term')
    assert ('Loại hợp đồng' in term.found) is present


@pytest.mark.parametrize('contract_type,typed', [('HĐLĐ',True),('Hợp đồng dịch vụ',False)])
def test_labor_finding_schema_does_not_depend_on_retrieved_anchor(monkeypatch,contract_type,typed):
    from app.schemas.contract import Clause

    seen = []
    monkeypatch.setattr(rf,'_retrieve_legal',lambda *a,**kw:([Document(page_content='Luật',metadata={})],'Luật'))
    monkeypatch.setattr(rf,'_judge',lambda *a,**kw:seen.append(kw) or {'severity':'ok','issue':''})
    assert rf.evaluate_clause(Clause(clause_number='1',summary='Nội dung.'),contract_type=contract_type) is None
    assert seen[0]['verify_rule'] is typed


def test_paper_ambiguity_can_be_clarified_without_calling_it_a_mandatory_omission():
    text = 'Công ty bảo quản văn bằng, chứng chỉ của nhân viên.'
    result = {'severity':'info','loai':'gop_y','contract_quote':text,'missing_content':[],
              'issue':'Chưa nêu rõ loại bản; cần đối chiếu hồ sơ, nếu là bản chính thì bị cấm.'}
    assert not rf._judgement_feedback(result,text)
    result.update(loai='thieu_noi_dung',missing_content=['loại bản'])
    assert rf._judgement_feedback(result,text)


def test_multiple_contract_excerpts_must_each_be_verbatim():
    text = 'Làm việc 11 giờ/ngày.\nCông ty không trả tiền làm thêm giờ.'
    result = {'severity':'critical','loai':'vi_pham','issue':'Giờ làm và tiền làm thêm trái luật.',
              'contract_quote':text.splitlines(),'missing_content':[]}
    assert not rf._judgement_feedback(result,text)
    result['contract_quote'][1] = 'Công ty giữ bản chính bằng tốt nghiệp.'
    assert rf._judgement_feedback(result,text)


def test_both_contract_and_citation_errors_reach_the_same_retry(monkeypatch):
    prompts = []
    responses = iter([
        {'severity':'warning','loai':'vi_pham','issue':'Vi phạm.','contract_quote':'Không có trong nguồn.',
         'missing_content':[],'legal_citations':[]},
        {'severity':'ok','loai':'khong_co','issue':''},
    ])
    def chat(prompt, **kwargs):
        prompts.append(prompt)
        return json.dumps(next(responses))
    monkeypatch.setattr(rf,'chat_completion',chat)
    rf._judge('nguồn','fake','1',verify_rule=True,contract_text='Câu thật.',clause_text='Câu thật.',legal_docs=[])
    assert len(prompts) == 2
    assert 'contract_quote phải' in prompts[1] and 'Nhận xét cần legal_citations' in prompts[1]


@pytest.mark.parametrize('illegal_termination', [False, True])
def test_conditional_termination_remedy_cannot_prove_a_universal_training_limit(illegal_termination):
    quote = 'Phải hoàn trả chi phí đào tạo quy định tại Điều 62 của Bộ luật này.'
    text = 'Điều 40. Nghĩa vụ của người lao động khi đơn phương chấm dứt hợp đồng lao động trái pháp luật\n3. ' + quote
    docs = [Document(page_content=text,metadata={'path':'law.D40.K3','doc_number':'45/2019/QH14','title':'Bộ luật Lao động','status_flag':1})]
    result = {'severity':'critical','loai':'vi_pham','issue':'Mức hoàn trả đào tạo vượt giới hạn.',
              'evidence_paths':['law.D40.K3'],'legal_citations':[
                  {'title':'Điều 40 Bộ luật Lao động','quote':quote,'evidence_path':'law.D40.K3'}]}
    contract = 'NLĐ bỏ học phải hoàn trả chi phí đào tạo.'
    if illegal_termination:
        contract += ' NLĐ đơn phương chấm dứt hợp đồng trái pháp luật phải hoàn trả chi phí.'
    assert bool(rf._citation_feedback(result,docs,contract_text=contract)) is (not illegal_termination)


@pytest.mark.parametrize('valid_ids', [False,True])
def test_contract_quote_ids_resolve_original_ocr_without_guessing_unknown_ids(monkeypatch,valid_ids):
    text = 'Công ty tạm hoãn chỉ trả cho đến khi hoàn tắt bàn giao.'
    calls = []
    def chat(prompt, **kwargs):
        calls.append(prompt)
        return json.dumps({'severity':'critical','loai':'vi_pham','issue':'Hoãn trả lương.',
            'contract_quote_ids':['H1' if valid_ids else 'H999'],'missing_content':[]})
    monkeypatch.setattr(rf,'chat_completion',chat)
    if valid_ids:
        result = rf._judge('nguồn','fake','1',verify_rule=True,contract_text=text,clause_text=text)
        assert result['contract_quote'] == [text] and len(calls)==1
    else:
        with pytest.raises(rf.JudgeUnparsable):
            rf._judge('nguồn','fake','1',verify_rule=True,contract_text=text,clause_text=text)
        assert len(calls)==2 and 'contract_quote_ids phải' in calls[1]


@pytest.mark.parametrize('key,text,hit', [
    ('retain_id_papers','Công ty giữ bản chính bằng tốt nghiệp trong thời gian làm việc.',True),
    ('retain_id_papers','Công ty không giữ bản chính bằng tốt nghiệp.',False),
    ('retain_id_papers','Công ty giữ bản chính hợp đồng lao động.',False),
    ('retain_id_papers','Công ty giữ bản gốc biên bản bàn giao tài sản.',False),
    ('ot_unpaid','Công ty không thanh toán thêm bất kỳ khoản nào cho giờ làm thêm.',True),
    ('ot_unpaid','Không được thỏa thuận không thanh toán tiền cho giờ làm thêm.',False),
    ('withhold_pay_handover','Khi chấm dứt hợp đồng, công ty tạm hoãn chi trả tiền lương cho đến khi hoàn tất bàn giao.',True),
    ('withhold_pay_handover','Khi chấm dứt hợp đồng, công ty không được tạm hoãn chi trả tiền lương cho đến khi hoàn tất bàn giao.',False),
    ('withhold_pay_handover','Khi chấm dứt hợp đồng, công ty tạm hoãn chi trả tiền lương cho đến khi bàn giao nhưng không quá 14 ngày làm việc.',False),
    ('withhold_pay_handover','Khi chấm dứt hợp đồng. Trong thời gian bàn giao, NLĐ thuộc quyền quản lý của công ty. Nếu thực hiện đúng quy định trên, NSDLĐ mới thanh toán đầy đủ quyền lợi.',True),
    ('withhold_pay_handover','Trong thời gian bàn giao dự án, nếu thực hiện đúng quy định thì mới thanh toán chi phí nhà thầu.',False),
    ('withhold_pay_handover','Khi chấm dứt hợp đồng lao động, công ty tạm hoãn chi trả chi phí nhà thầu cho đến khi bàn giao dự án.',False),
    ('withhold_pay_handover','Điều 1. Dự án\nTrong thời gian bàn giao, nếu thực hiện đúng quy định thì mới thanh toán chi phí nhà thầu.\nĐiều 2. Chấm dứt\nThanh toán đúng thời hạn pháp luật.',False),
])
def test_equivalent_prohibited_wording_and_lawful_counterexamples(key,text,hit):
    from app.agents.labor_red_flags import _FLAGS,_hits
    flag = next(f for f in _FLAGS if f.key==key)
    assert _hits(flag,text) is hit
