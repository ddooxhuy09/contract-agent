import json

import pytest
from langchain_core.documents import Document

from app.agents import risk_flagger as rf


BODY = 'Công ty giữ lương đến khi bàn giao xong.'
LAW = 'Người sử dụng lao động phải trả lương trực tiếp, đầy đủ, đúng hạn.'


def verdict():
    return {'severity':'critical','loai':'vi_pham','title':'Giữ lương',
        'issue':'Giữ lương đến khi bàn giao trái nguyên tắc trả đúng hạn.',
        'contract_quote_ids':['H1'],'missing_content':[],
        'evidence_paths':['law.D94.K1'], 'legal_citations':[
            {'title':'Điều 94 Bộ luật Lao động','quote':LAW,'evidence_path':'law.D94.K1'}],
        'actions':['Bỏ điều kiện treo thanh toán.']}


def test_final_review_keeps_only_its_own_verified_findings_without_a_partial_draft(monkeypatch):
    good = {'title': 'Giữ lương', 'reason': 'Giữ lương đến bàn giao trái nguyên tắc trả đúng hạn.',
            'severity': 'critical', 'contract_quote': BODY,
            'legal_citations': verdict()['legal_citations'], 'evidence_paths': ['law.D94.K1']}
    first = {**verdict(), 'findings': [{**good, 'reason': 'Nhận định của bản nháp đầu, không dùng lại.'}]}
    last = {**verdict(), 'issue': 'Nhận xét phụ chưa có nguồn.', 'findings': [good, {
        **good, 'title': 'Nhận xét phụ', 'reason': 'Một nhận xét phụ.', 'contract_quote': 'Câu không có trong hợp đồng.'}],
        'revised_clause': 'Bản sửa có nhận xét chưa được chứng minh.'}
    outputs = iter([first, last])
    prompts = []

    def chat(prompt, **kwargs):
        prompts.append(prompt)
        return json.dumps(next(outputs))

    monkeypatch.setattr(rf, 'chat_completion', chat)
    docs = [Document(page_content='Điều 94. Nguyên tắc trả lương\n1. ' + LAW,
                     metadata={'path': 'law.D94.K1', 'doc_number': '45/2019/QH14',
                               'title': 'Bộ luật Lao động', 'status_flag': 1})]
    result = rf._judge('nguồn', 'fake', '6', verify_rule=True,
                       contract_text=BODY, clause_text=BODY, legal_docs=docs)
    assert len(prompts) == 2 and result['_semantic_review'] is True
    assert result['findings'] == [good] and result['_filtered_findings'] == 1
    assert result['issue'] == good['reason']
    assert result['actions'] == [] and result['revised_clause'] is None
    assert rf._verified_finding_subset({**last, 'confidence': 0}, BODY, docs, None, BODY)['confidence'] == 0
    assert rf._verified_finding_subset({**last, 'findings': [last['findings'][1]]}, BODY, docs, None, BODY) is None


def test_repair_receives_all_candidates_instead_of_only_the_rejected_finding(monkeypatch):
    good = {'title': 'Ứng viên độc lập cần giữ', 'reason': 'Giữ lương trái yêu cầu trả đúng hạn.',
            'severity': 'critical', 'contract_quote': BODY,
            'legal_citations': verdict()['legal_citations'], 'evidence_paths': ['law.D94.K1']}
    bad = {**good, 'title': 'Ứng viên có câu trích sai', 'contract_quote': 'Câu không có trong hợp đồng.'}
    outputs = iter([{**verdict(), 'findings': [good, bad]}, {**verdict(), 'findings': [good]}])
    prompts = []

    def chat(prompt, **kwargs):
        prompts.append(prompt)
        return json.dumps(next(outputs))

    monkeypatch.setattr(rf, 'chat_completion', chat)
    docs = [Document(page_content='Điều 94. Nguyên tắc trả lương\n1. ' + LAW,
                     metadata={'path': 'law.D94.K1', 'doc_number': '45/2019/QH14',
                               'title': 'Bộ luật Lao động', 'status_flag': 1})]
    result = rf._judge('nguồn', 'fake', '6', verify_rule=True,
                       contract_text=BODY, clause_text=BODY, legal_docs=docs)
    assert len(prompts) == 2 and result['findings'] == [good]
    assert good['title'] in prompts[1] and bad['title'] in prompts[1]
    assert result['_compact_retry'] is True


@pytest.mark.parametrize('alias', ['issue', 'explanation'])
def test_finding_issue_alias_still_checks_original_quote_and_source(monkeypatch, alias):
    finding = {'title': 'Giữ lương', 'issue': 'Giữ lương trái yêu cầu trả đúng hạn.',
               'severity': 'critical', 'contract_quote': BODY,
               'legal_citations': verdict()['legal_citations'], 'evidence_paths': ['law.D94.K1']}
    finding[alias] = finding.pop('issue')
    outputs = iter([{**verdict(), 'findings': [finding]}, {**verdict(), 'findings': [finding]}])
    monkeypatch.setattr(rf, 'chat_completion', lambda *a, **kw: json.dumps(next(outputs)))
    docs = [Document(page_content='Điều 94. Nguyên tắc trả lương\n1. ' + LAW,
                     metadata={'path': 'law.D94.K1', 'doc_number': '45/2019/QH14',
                               'title': 'Bộ luật Lao động', 'status_flag': 1})]
    result = rf._judge('nguồn', 'fake', '6', verify_rule=True,
                       contract_text=BODY, clause_text=BODY, legal_docs=docs)
    assert result['findings'][0]['reason'] == finding[alias]
    result['findings'][0]['contract_quote'] = 'Câu không có trong hợp đồng.'
    assert rf._findings_feedback(result, BODY, docs, None)


def test_legacy_string_findings_keep_claims_and_need_overall_sources(monkeypatch):
    value = {**verdict(), 'findings': ['Giữ lương làm mất quyền nhận lương đúng hạn.']}
    monkeypatch.setattr(rf, 'chat_completion', lambda *a, **kw: json.dumps(value))
    docs = [Document(page_content='Điều 94. Nguyên tắc trả lương\n1. ' + LAW,
                     metadata={'path': 'law.D94.K1', 'doc_number': '45/2019/QH14',
                               'title': 'Bộ luật Lao động', 'status_flag': 1})]
    result = rf._judge('nguồn', 'fake', '6', verify_rule=True,
                       contract_text=BODY, clause_text=BODY, legal_docs=docs)
    assert result['findings'] == [] and result['reasons'] == value['findings']
    value['legal_citations'][0]['quote'] = 'Luật không có câu này trong nguồn.'
    with pytest.raises(rf.JudgeUnparsable):
        rf._judge('nguồn', 'fake', '6', verify_rule=True,
                  contract_text=BODY, clause_text=BODY, legal_docs=docs)


def test_summary_evidence_is_derived_only_when_every_finding_is_verified(monkeypatch):
    finding = {'title': 'Giữ lương', 'reason': 'Giữ lương trái yêu cầu trả đúng hạn.',
               'severity': 'critical', 'contract_quote': BODY,
               'legal_citations': verdict()['legal_citations'], 'evidence_paths': ['law.D94.K1']}
    value = {**verdict(), 'findings': [finding], 'contract_quote_ids': [],
             'contract_quote': 'Tóm tắt ... không phải nguyên văn.', 'legal_citations': [],
             'revised_clause': 'Công ty trả lương đầy đủ, đúng hạn theo pháp luật.'}
    monkeypatch.setattr(rf, 'chat_completion', lambda *a, **kw: json.dumps(value))
    docs = [Document(page_content='Điều 94. Nguyên tắc trả lương\n1. ' + LAW,
                     metadata={'path': 'law.D94.K1', 'doc_number': '45/2019/QH14',
                               'title': 'Bộ luật Lao động', 'status_flag': 1})]
    result = rf._judge('nguồn', 'fake', '6', verify_rule=True,
                       contract_text=BODY, clause_text=BODY, legal_docs=docs)
    assert result['contract_quote'] == [BODY]
    assert result['legal_citations'] == finding['legal_citations']
    assert result['revised_clause'] == value['revised_clause']
    value['findings'][0]['contract_quote'] = 'Câu không có trong hợp đồng.'
    with pytest.raises(rf.JudgeUnparsable):
        rf._judge('nguồn', 'fake', '6', verify_rule=True,
                  contract_text=BODY, clause_text=BODY, legal_docs=docs)


def test_no_omission_null_normalizes_without_relaxing_quote_checks(monkeypatch):
    value = {**verdict(), 'missing_content': None}
    monkeypatch.setattr(rf, 'chat_completion', lambda *a, **kw: json.dumps(value))
    result = rf._judge('nguồn', 'fake', '6', verify_rule=True, contract_text=BODY, clause_text=BODY)
    assert result['missing_content'] == []
    value['contract_quote_ids'] = []
    value['contract_quote'] = 'Câu không có trong hợp đồng.'
    with pytest.raises(rf.JudgeUnparsable):
        rf._judge('nguồn', 'fake', '6', verify_rule=True, contract_text=BODY, clause_text=BODY)


@pytest.mark.parametrize('valid_quote', [True, False])
def test_empty_findings_uses_existing_grounded_flat_verdict_compatibility(monkeypatch, valid_quote):
    value = {**verdict(), 'findings': [], 'contract_quote_ids': [],
             'contract_quote': BODY if valid_quote else 'Câu không có trong hợp đồng.'}
    monkeypatch.setattr(rf, 'chat_completion', lambda *a, **kw: json.dumps(value))
    docs = [Document(page_content='Điều 94. Nguyên tắc trả lương\n1. ' + LAW,
                     metadata={'path': 'law.D94.K1', 'doc_number': '45/2019/QH14',
                               'title': 'Bộ luật Lao động', 'status_flag': 1})]
    if valid_quote:
        result = rf._judge('nguồn', 'fake', '6', verify_rule=True,
                           contract_text=BODY, clause_text=BODY, legal_docs=docs)
        assert result['issue'] == value['issue'] and result['_semantic_review'] is True
    else:
        with pytest.raises(rf.JudgeUnparsable):
            rf._judge('nguồn', 'fake', '6', verify_rule=True,
                      contract_text=BODY, clause_text=BODY, legal_docs=docs)


@pytest.mark.parametrize('initial_clean', [False, True])
def test_valid_quotes_and_clean_verdicts_still_receive_semantic_review(monkeypatch,initial_clean):
    first = {'severity':'ok','loai':'khong_co','issue':''} if initial_clean else {
        **verdict(),'actions':['Đối trừ vào lương theo mức do công ty lựa chọn.']}
    corrected = {**verdict(),'revised_clause':'Công ty thanh toán đầy đủ đúng hạn; bàn giao không làm đình chỉ thanh toán.'}
    outputs = iter([first,corrected])
    prompts, efforts = [], []
    def chat(prompt, **kwargs):
        prompts.append(prompt)
        efforts.append(kwargs.get('reasoning_effort'))
        return json.dumps(next(outputs))
    monkeypatch.setattr(rf,'chat_completion',chat)
    docs = [Document(page_content='Điều 94. Nguyên tắc trả lương\n1. '+LAW,
                     metadata={'path':'law.D94.K1','doc_number':'45/2019/QH14','title':'Bộ luật Lao động','status_flag':1})]
    original_prompt = 'nguyên văn và nguồn; full_original_verdict_schema'
    result = rf._judge(original_prompt,'fake','6',verify_rule=True,contract_text=BODY,
        clause_text=BODY,legal_text=LAW,source_context='[law.D94.K1] '+LAW,legal_docs=docs)
    assert len(prompts)==2 and result['_semantic_review'] is True
    assert result['actions']==['Bỏ điều kiện treo thanh toán.']
    assert 'draft_to_verify' in prompts[1] and 'Kiểm cả vấn đề bị bản nháp bỏ sót' in prompts[1]
    assert 'Mọi điều kiện/giới hạn trong khuyến nghị cũng phải có căn cứ' in prompts[1]
    assert '_compact_retry' not in result
    assert prompts[1].count(rf.CLAUSE_RISK_SEMANTIC_REVIEW) == 1
    assert efforts == ['none', 'none']
    assert result['revised_clause']==corrected['revised_clause']
    assert 'full_original_verdict_schema' in prompts[1]
    assert 'Khung JSON phần nội dung dưới đây chưa có kết luận' not in prompts[1]
    assert 'Chỉ giữ hoặc chỉnh revised_clause' in prompts[1]


@pytest.mark.parametrize('field,value', [
    ('legal_citations', 7),
    ('evidence_paths', 'law.D94.K1'),
    ('evidence_paths', [{'path': 'law.D94.K1'}]),
])
def test_malformed_citation_fields_use_the_existing_repair_call(monkeypatch, field, value):
    first = verdict()
    first[field] = value
    outputs = iter([first, {'severity': 'ok', 'loai': 'khong_co', 'issue': ''}])
    prompts = []

    def chat(prompt, **kwargs):
        prompts.append(prompt)
        return json.dumps(next(outputs))

    monkeypatch.setattr(rf, 'chat_completion', chat)
    docs = [Document(page_content='Điều 94. Nguyên tắc trả lương\n1. ' + LAW,
                     metadata={'path': 'law.D94.K1', 'doc_number': '45/2019/QH14',
                               'title': 'Bộ luật Lao động', 'status_flag': 1})]
    result = rf._judge('nguồn', 'fake', '6', verify_rule=True,
                       contract_text=BODY, clause_text=BODY, legal_docs=docs)
    assert len(prompts) == 2 and result['_compact_retry'] is True
    assert '_semantic_review' not in result


def test_failed_second_review_never_falls_back_to_the_unreviewed_draft(monkeypatch):
    wrong = verdict()
    wrong['legal_citations'][0]['quote'] = 'Một quy định không có trong nguồn đã cung cấp.'
    outputs = iter([verdict(),wrong])
    calls = []
    def chat(prompt, **kwargs):
        calls.append(prompt)
        return json.dumps(next(outputs))
    monkeypatch.setattr(rf,'chat_completion',chat)
    docs = [Document(page_content='Điều 94. Nguyên tắc trả lương\n1. '+LAW,
                     metadata={'path':'law.D94.K1','doc_number':'45/2019/QH14','title':'Bộ luật Lao động','status_flag':1})]
    with pytest.raises(rf.JudgeUnparsable):
        rf._judge('nguồn','fake','6',verify_rule=True,contract_text=BODY,clause_text=BODY,legal_docs=docs)
    assert len(calls)==2


def test_historical_topics_and_explicit_article_numbers_are_kept_distinct(monkeypatch):
    from datetime import date
    from types import SimpleNamespace
    from app.agents import qa_evidence as evidence

    law = {'doc_id':'old','doc_num':'10/2012/QH13','title':'Bộ luật Lao động 2012','status_flag':2,
           'eff_from':'2013-05-01','eff_to':'2021-01-01'}
    queries = []
    def chunks(doc_id,pattern,limit,**kwargs):
        queries.append((pattern,kwargs['as_of_date']))
        return [('Nội dung nguyên văn của luật lịch sử.', 'old.D'+('104' if '104' in pattern else '22'))]
    monkeypatch.setattr(evidence,'resolve_labor_code_document',lambda _:law)
    monkeypatch.setattr(evidence,'get_legal_chunks',lambda:SimpleNamespace(find_article_chunks=chunks))
    evidence.augment_legal_evidence([], 'Hợp đồng lao động', '2019-05-20',articles=(20,105),native_articles=(20,))
    assert [q[0] for q in queries]==[r'\.D20(\.|$)',r'\.D22(\.|$)',r'\.D104(\.|$)']
    assert all(q[1]==date(2019,5,20) for q in queries)


@pytest.mark.parametrize('has_priority_rule,amendment', [(True,False),(False,False),(True,True)])
def test_annex_ambiguity_requires_distinguishing_priority_from_proved_underpayment(has_priority_rule,amendment):
    text = 'Phụ lục chỉ diễn giải, không sửa đổi hợp đồng. Lương tại phụ lục khác hợp đồng.'
    if amendment:
        text = 'Phụ lục sửa đổi mức lương, có chữ ký hai bên.'
    result = {'severity':'warning','loai':'vi_pham','issue':'Hai mức lương mâu thuẫn nên trái luật.',
              'contract_quote':text,'missing_content':[]}
    law = 'Trường hợp cách hiểu khác thì thực hiện theo nội dung của hợp đồng lao động.' if has_priority_rule else ''
    assert bool(rf._judgement_feedback(result,text,law)) is (has_priority_rule and not amendment)


def test_main_salary_article_fetches_annex_priority_when_reading_its_annex(monkeypatch):
    from app.schemas.contract import Clause

    seen = []
    monkeypatch.setattr(rf,'_retrieve_legal_raw',lambda *a:[])
    monkeypatch.setattr(rf,'augment_legal_evidence',lambda docs,*a,**kw:seen.append(kw) or [])
    rf._retrieve_legal(Clause(clause_number='2',title='Lương',summary='Lương công việc.'),
        'Lương công việc.','HĐLĐ','2026-01-15',clause_text='Lương công việc.',
        referenced_text='PHỤ LỤC 01. Chỉ diễn giải, không sửa đổi hợp đồng.')
    assert 22 in seen[0]['articles'] and 90 in seen[0]['articles']


@pytest.mark.parametrize("related", ["Vị trí cần trình độ chuyên môn bậc đại học.", "Phụ lục ghi khoản tiền khác để diễn giải hợp đồng."])
def test_related_contract_quote_passes_only_with_explicit_quote_source(related):
    body = "Nội dung điều khoản đang xem xét."
    finding = {"title": "Vấn đề cần đối chiếu", "reason": "Thỏa thuận cần đối chiếu.",
               "severity": "warning", "contract_quote": [body, related]}
    result = {"severity": "warning", "loai": "vi_pham", "findings": [finding]}
    context = body + "\n" + related
    assert rf._findings_feedback(result, body, None, None, contract_context=context)
    assert not rf._findings_feedback(result, body, None, None, contract_context=context, quote_text=context)
    finding["contract_quote"] = [body, "Câu không được cung cấp trong hợp đồng."]
    assert rf._findings_feedback(result, body, None, None, contract_context=context, quote_text=context)


@pytest.mark.parametrize("parent_path", ["law.D40", "law.D40.K3"])
def test_conditional_legal_scope_survives_a_provision_without_its_article_heading(monkeypatch, parent_path):
    body = "Chi phí đã chi phải được hoàn lại nếu người học không tiếp tục làm việc."
    clause = "3. Phải hoàn trả cho người sử dụng lao động chi phí đào tạo quy định tại Điều 62 của Bộ luật này."
    doc = Document(page_content="Điều 40. Nghĩa vụ của người lao động khi đơn phương chấm dứt hợp đồng lao động trái pháp luật\n" + clause,
                   metadata={"path": parent_path, "evidence_chunks": [(clause, "law.D40.K3")]})
    result = {"severity": "warning", "loai": "vi_pham", "issue": "Phải hạn chế hoàn trả đào tạo trong mọi trường hợp.",
              "legal_citations": [{"title": "Nguồn", "quote": clause, "evidence_path": "law.D40.K3"}],
              "evidence_paths": ["law.D40.K3"]}
    monkeypatch.setattr(rf, "ground_citations", lambda *args, **kwargs: [object()])
    assert "TRÁI PHÁP LUẬT" in rf._citation_feedback(result, [doc], contract_text=body)
    conditional = "Khi người lao động đơn phương chấm dứt hợp đồng lao động trái pháp luật thì hoàn trả chi phí đào tạo."
    assert not rf._citation_feedback(result, [doc], contract_text=conditional)
    # A condition in another article cannot restrict this provision merely because it shares a document.
    other_article = Document(page_content=doc.page_content, metadata={"path": "law.D99.K1", "evidence_chunks": [(clause, "law.D40.K3")]})
    assert not rf._citation_feedback(result, [other_article], contract_text=body)


@pytest.mark.parametrize("nested", [True, False])
def test_repair_does_not_choose_a_nested_verdict_over_conflicting_outer_fields(monkeypatch, nested):
    first = {**verdict(), "contract_quote_ids": ["unknown"]}
    final = {**verdict(), "comparison": "Nghĩa vụ giữ lương mâu thuẫn nguyên tắc trả đúng hạn."}
    if nested:
        final = {"severity": "warning", "loai": "vi_pham", "comparison": final}
    answers = iter([first, final])
    calls = []
    def chat(prompt, **kwargs):
        calls.append(prompt)
        return json.dumps(next(answers))
    monkeypatch.setattr(rf, "chat_completion", chat)
    monkeypatch.setattr(rf, "ground_citations", lambda *args, **kwargs: [object()])
    docs = [Document(page_content=LAW, metadata={"path": "law.D94.K1"})]
    if nested:
        with pytest.raises(rf.JudgeUnparsable):
            rf._judge("nguồn", "fake", "6", verify_rule=True, contract_text=BODY,
                      clause_text=BODY, legal_docs=docs)
    else:
        result = rf._judge("nguồn", "fake", "6", verify_rule=True, contract_text=BODY,
                           clause_text=BODY, legal_docs=docs)
        assert result["severity"] == "critical" and result["contract_quote"] == [BODY]
    assert len(calls) == 2


@pytest.mark.parametrize("monthly", ["7 giờ/ngày, 22 ngày/tháng", "8 giờ/ngày, 27 ngày mỗi tháng"])
def test_monthly_schedule_does_not_prove_a_weekly_violation_without_weekly_facts(monthly):
    result = {"severity": "warning", "loai": "vi_pham", "title": "Vượt trần tuần", "issue": "Lịch tháng vượt giới hạn giờ làm mỗi tuần.",
              "contract_quote": monthly, "missing_content": [], "reasons": []}
    assert "bốn tuần" in rf._judgement_feedback(result, monthly)
    weekly = monthly + "; làm việc 70 giờ/tuần."
    assert not rf._judgement_feedback({**result, "contract_quote": weekly}, weekly)
    safe = {**result, "loai": "gop_y", "severity": "info", "issue": "Cần đối chiếu lịch từng tuần, chưa xác định đã vượt.", "title": "Cần xác minh lịch"}
    assert not rf._judgement_feedback(safe, monthly)
@pytest.mark.parametrize('main,title,caveat,accepted', [
    ('Mức 60% thấp hơn tối thiểu 85%. ', 'Tiền lương thử việc', None, True),
    ('', 'Thời gian thử việc', None, False),
    ('Mức 60% có thể thấp hơn 85%. ', 'Tiền lương thử việc', None, False),
    ('Mức 60% không thấp hơn 85%. ', 'Tiền lương thử việc', None, False),
    ('Mức 60% thấp hơn tối thiểu 85%. ', 'Thiếu thông tin trình độ', None, False),
    ('Mức 60% thấp hơn tối thiểu 85%. ', 'Tiền lương thử việc',
     'HĐ không nêu trình độ chuyên môn nên vi phạm yêu cầu ghi nội dung hợp đồng.', False),
])
def test_factual_caveat_is_separate_from_a_proven_rate_conflict(main, title, caveat, accepted):
    body = 'Thời gian thử việc 90 ngày, tiền lương thử việc bằng 60% mức lương công việc.'
    law = 'Tiền lương thử việc ít nhất phải bằng 85% mức lương của công việc đó.'
    caveat = caveat or ('HĐ chỉ nêu vị trí Điều dưỡng, không nêu trình độ chuyên môn, '
                        'nên chưa đủ dữ kiện để khẳng định vượt mức 60 ngày; cần xác minh trình độ công việc.')
    result = {'severity': 'critical', 'loai': 'vi_pham', 'title': title,
              'issue': main + caveat, 'contract_quote': body, 'missing_content': []}
    message = rf._judgement_feedback(result, body, law)
    assert (not bool(message)) == accepted
