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


PAPER_LAW = 'Giữ bản chính giấy tờ tùy thân, văn bằng, chứng chỉ của người lao động.'


def _judge_papers(monkeypatch, body, answer):
    prompts = []
    monkeypatch.setattr(rf, 'chat_completion',
                        lambda prompt, **kw: prompts.append(prompt) or json.dumps(answer, ensure_ascii=False))
    docs = [Document(page_content=PAPER_LAW, metadata={'path': 'law.D17.K1', 'status_flag': 1})]
    result = rf._judge('Đánh giá', 'fake', '2', verify_rule=True, clause_text=body, contract_text=body,
                       quote_text=body, legal_text=PAPER_LAW, legal_docs=docs, as_of_date='2024-12-02')
    return prompts, result


def _paper_finding(body, severity, reason):
    return {'title': 'Hồ sơ xác minh và bản chính văn bằng', 'reason': reason, 'severity': severity,
            'contract_quote': body.splitlines(), 'evidence_paths': ['law.D17.K1'],
            'legal_citations': [{'title': '', 'quote': PAPER_LAW, 'evidence_path': 'law.D17.K1'}]}


SHOWN = 'b) Khi cần kiểm tra, bên B xuất trình bản chính văn bằng để đối chiếu.'
MOVED = 'i) Hồ sơ xác minh được chuyển đến bộ phận nhân sự quản lý tập trung trong thời gian xử lý.'
RETURNED = 'b) Bên B xuất trình bản chính văn bằng để đối chiếu; bên A đối chiếu và trả lại ngay.'
COPIES = 'i) Hồ sơ xác minh chỉ gồm bản sao, do bộ phận nhân sự quản lý.'
NOTE = 'Cần đọc ghép: bản chính giấy tờ'


@pytest.mark.parametrize('lines,gap', [
    ([SHOWN, MOVED], True),
    ([SHOWN], False),
    ([MOVED], False),
    ([RETURNED, MOVED], False),
    ([SHOWN, COPIES], False),
    ([SHOWN, MOVED, 'k) Bên A không lưu giữ bản chính văn bằng.'], False),
])
def test_paper_custody_gap_needs_both_lines_and_no_return_or_copy_only_wording(lines, gap):
    assert rf._paper_custody_gap('\n'.join(lines)) == (lines if gap else [])


def test_original_shown_then_file_moved_to_hr_is_reported_as_unclear(monkeypatch):
    body = SHOWN + '\n' + MOVED
    # Wording the live judge used; it was discarded as an unsupported omission claim.
    finding = _paper_finding(body, 'info', 'Điều khoản không ghi rõ bản chính được trả ngay sau đối chiếu, '
                             'nên chưa rõ có bị giữ lại hay không; cần làm rõ.')
    prompts, result = _judge_papers(monkeypatch, body, {
        'severity': 'info', 'loai': 'gop_y', 'issue': finding['reason'], 'missing_content': [], 'findings': [finding]})
    assert result['severity'] == 'info' and result['findings'][0]['contract_quote'] == [SHOWN, MOVED]
    assert len(prompts) == 2 and all(NOTE in p for p in prompts)
    # The same advice must survive beside a real violation, but not when it is raised to a violation itself.
    check = {**finding, 'issue': finding['reason'], 'loai': 'vi_pham', 'missing_content': []}
    assert not rf._judgement_feedback(check, body, PAPER_LAW)
    assert rf._judgement_feedback({**check, 'severity': 'warning'}, body, PAPER_LAW)


def test_original_returned_at_once_and_copies_kept_is_not_called_retention(monkeypatch):
    body = RETURNED + '\n' + COPIES
    finding = _paper_finding(body, 'warning', 'Bệnh viện giữ bản chính văn bằng của người lao động.')
    with pytest.raises(rf.JudgeUnparsable):
        _judge_papers(monkeypatch, body, {
            'severity': 'warning', 'loai': 'vi_pham', 'issue': finding['reason'], 'missing_content': [], 'findings': [finding]})
    prompts, result = _judge_papers(monkeypatch, body, {'severity': 'ok', 'loai': 'khong_co', 'issue': '', 'findings': []})
    assert result['severity'] == 'ok' and not any(NOTE in p for p in prompts)


DELAY = 'Kỳ hạn trả lương: từ 01 đến 15 hàng tháng; Bệnh viện được tạm hoãn thanh toán không quá 45 ngày.'
DELAY_LAW = ('4. Trường hợp vì lý do bất khả kháng mà người sử dụng lao động đã tìm mọi biện pháp khắc phục nhưng không thể '
             'trả lương đúng hạn thì không được chậm quá 30 ngày.')
# Both reasons are shortened from live judge findings that were discarded.
LIVE_1 = ('Hợp đồng cho phép tạm hoãn thanh toán không quá 45 ngày. Luật chỉ cho phép chậm trả lương không quá 30 ngày. '
          'Điều khoản không nêu điều kiện bất khả kháng và đã tìm mọi biện pháp khắc phục, nên mức 45 ngày vượt giới hạn luật định.')
LIVE_2 = ('Luật chỉ cho phép chậm tối đa 30 ngày, và chỉ khi vì lý do bất khả kháng; hợp đồng không nêu điều kiện bất khả kháng '
          'và đặt mốc 45 ngày cao hơn trần luật định.')


@pytest.mark.parametrize('quote,law,reason,kept', [
    (DELAY, DELAY_LAW, LIVE_1, True),
    (DELAY, DELAY_LAW, LIVE_2, True),
    # The contract stays within the cap, so only the absence claim is left.
    (DELAY.replace('45', '20'), DELAY_LAW, LIVE_2.replace('45', '20'), False),
    # The cited law contains no cap.
    (DELAY, 'Người sử dụng lao động phải trả lương đúng hạn.', LIVE_2, False),
    # The number is not in the contract excerpt.
    ('Bệnh viện được tạm hoãn thanh toán.', DELAY_LAW, LIVE_2, False),
    # A monthly rate is not a duration.
    ('Người lao động làm việc 45 ngày/tháng.', DELAY_LAW, LIVE_2, False),
    # Proven numbers do not excuse a separate claim that wording is mandatory.
    (DELAY, DELAY_LAW, LIVE_1 + ' Hợp đồng không nêu lãi chậm trả là thiếu nội dung bắt buộc.', False),
])
def test_unstated_condition_does_not_discard_a_duration_over_the_cited_cap(quote, law, reason, kept):
    result = {'severity': 'critical', 'loai': 'vi_pham', 'title': 'Tạm hoãn trả lương quá thời hạn', 'issue': reason,
              'contract_quote': quote, 'missing_content': [],
              'legal_citations': [{'title': 'Điều 97 khoản 4', 'quote': law, 'evidence_path': 'law.D97.K4'}]}
    assert (not rf._judgement_feedback(result, quote, law)) is kept


QUIT = 'b) Trường hợp bên B vi phạm nghĩa vụ thì bên A có quyền đơn phương chấm dứt thực hiện hợp đồng và yêu cầu bồi thường.'
QUIT_LAW = '1. Người sử dụng lao động có quyền đơn phương chấm dứt hợp đồng lao động trong trường hợp sau đây:'
# Shortened from live judge findings that were discarded.
QUIT_LIVE = ('Bên A được đơn phương chấm dứt khi bên B vi phạm nghĩa vụ, không giới hạn vào các trường hợp tại khoản 1 Điều 36 '
             'và không nêu thời hạn báo trước.')
QUIT_ADVICE = ("Quyền chấm dứt khi bên B 'vi phạm nghĩa vụ' không dẫn chiếu các trường hợp tại khoản 1 Điều 36. "
               'Hợp đồng không nêu các căn cứ này; cần sửa để dẫn chiếu đầy đủ.')


@pytest.mark.parametrize('quote,law,reason,severity,kept', [
    (QUIT, QUIT_LAW, QUIT_LIVE, 'warning', True),
    (QUIT, QUIT_LAW, QUIT_ADVICE, 'info', True),
    # Missing references alone are advice, never a violation.
    (QUIT, QUIT_LAW, QUIT_ADVICE, 'warning', False),
    (QUIT, QUIT_LAW, 'Điều khoản không nêu thời hạn báo trước.', 'warning', False),
    # The contract already limits the right by law.
    ('Bên A có quyền đơn phương chấm dứt hợp đồng trong các trường hợp do pháp luật quy định.', QUIT_LAW, QUIT_LIVE, 'warning', False),
    # The right belongs to the employee.
    ('Người lao động có quyền đơn phương chấm dứt hợp đồng khi Công ty vi phạm nghĩa vụ.', QUIT_LAW, QUIT_LIVE, 'warning', False),
    # The cited law does not list the grounds.
    (QUIT, 'Hợp đồng lao động chấm dứt khi hết hạn.', QUIT_LIVE, 'warning', False),
    (QUIT, QUIT_LAW, QUIT_LIVE + ' Hợp đồng không nêu báo trước là thiếu nội dung bắt buộc.', 'warning', False),
])
def test_termination_right_broader_than_listed_grounds_survives_an_unstated_notice_remark(quote, law, reason, severity, kept):
    result = {'severity': severity, 'loai': 'gop_y' if severity == 'info' else 'vi_pham', 'title': 'Căn cứ đơn phương chấm dứt',
              'issue': reason, 'contract_quote': quote, 'missing_content': [],
              'legal_citations': [{'title': 'Điều 36 khoản 1', 'quote': law, 'evidence_path': 'law.D36.K1'}]}
    assert (not rf._judgement_feedback(result, quote, law)) is kept


def test_repair_request_keeps_the_probation_reading_rule(monkeypatch):
    # The repair request drops the main prompt, so the rule must live in the shared reasoning text.
    body = '4. Trong thời gian thử việc, nếu bên B không đáp ứng được yêu cầu thì bên A có quyền chấm dứt hợp đồng trước thời hạn.'
    prompts, outputs = [], iter([
        {'severity': 'warning', 'loai': 'vi_pham', 'issue': 'Không nêu thời hạn báo trước.', 'contract_quote': body,
         'missing_content': [], 'findings': []},
        {'severity': 'ok', 'loai': 'khong_co', 'issue': '', 'findings': []}])
    monkeypatch.setattr(rf, 'chat_completion',
                        lambda prompt, **kw: prompts.append(prompt) or json.dumps(next(outputs), ensure_ascii=False))
    result = rf._judge('Đánh giá', 'fake', '4', verify_rule=True, clause_text=body, contract_text=body, quote_text=body)
    assert result['severity'] == 'ok'
    assert len(prompts) == 2 and all('Quyền chấm dứt TRONG thời gian thử việc' in p for p in prompts)


_VAGUE = '4. Trong thời gian thử việc, nếu bên B không đáp ứng được yêu cầu thì bên A có quyền chấm dứt hợp đồng trước thời hạn.'


def _final_review(monkeypatch, final, first=None):
    """Run the judge with a rejected or given first answer, then the final review."""
    first = first or {'severity': 'warning', 'loai': 'vi_pham', 'issue': 'Hợp đồng chưa nêu tiêu chí đánh giá.',
                      'contract_quote': _VAGUE, 'missing_content': [], 'findings': []}
    outputs = iter([first, final])
    monkeypatch.setattr(rf, 'chat_completion', lambda *a, **k: json.dumps(next(outputs), ensure_ascii=False))
    law = 'Trong thời gian thử việc, mỗi bên có quyền hủy bỏ hợp đồng mà không cần báo trước và không phải bồi thường.'
    docs = [Document(page_content=law, metadata={'path': 'x.D27.K2', 'doc_number': '45/2019/QH14', 'article': 27})]
    return rf._judge('Đánh giá', 'fake', '4', verify_rule=True, clause_text=_VAGUE, contract_text=_VAGUE,
                     quote_text=_VAGUE, legal_text=law, legal_docs=docs)


def _advice(**changes):
    return {'severity': 'info', 'loai': 'gop_y', 'title': 'Làm rõ tiêu chí', 'issue': 'Khoản 4 chưa nêu tiêu chí đánh giá.',
            'contract_quote': _VAGUE, 'missing_content': [], 'findings': [], 'actions': ['Bổ sung tiêu chí.'], **changes}


def test_clause_is_reviewed_when_the_final_review_leaves_only_unsupported_advice(monkeypatch):
    result = _final_review(monkeypatch, _advice())
    assert (result['severity'], result['loai'], result['issue'], result['actions']) == ('ok', 'khong_co', '', [])


@pytest.mark.parametrize('final', [
    _advice(severity='warning', loai='vi_pham'),
    _advice(severity='warning'),
    _advice(missing_content=['tiêu chí đánh giá']),
    _advice(findings=[{'severity': 'warning', 'title': 'Thiếu tiêu chí', 'reason': 'Khoản 4 chưa nêu tiêu chí đánh giá.',
                       'contract_quote': _VAGUE}]),
    _advice(contract_quote_ids=['H99']),
])
def test_rejected_violation_or_omission_never_clears_the_clause(monkeypatch, final):
    with pytest.raises(rf.JudgeUnparsable):
        _final_review(monkeypatch, final)


@pytest.mark.parametrize('reason,citations,severity,cleared', [
    ('Định nghĩa quá rộng; đây là rủi ro hợp đồng chứ chưa phải vi phạm pháp luật.', [], 'warning', True),
    ('Định nghĩa quá rộng, trái quy định về thử việc.', [], 'warning', False),
    ('Đây chưa phải vi phạm pháp luật.', [{'title': 'Điều 27', 'quote': 'x', 'evidence_path': 'x.D27.K2'}], 'warning', False),
    ('Đây chưa phải vi phạm pháp luật.', [], 'critical', False),
])
def test_only_a_finding_that_disclaims_a_violation_without_law_counts_as_advice(reason, citations, severity, cleared):
    result = _advice(severity=severity, loai='vi_pham', findings=[
        {'severity': severity, 'title': 'Định nghĩa rộng', 'reason': reason, 'contract_quote': _VAGUE, 'legal_citations': citations}])
    assert (rf._without_unsupported_advice(result, None, _VAGUE) is not None) is cleared


def test_verified_critical_draft_is_not_cleared_by_rejected_advice():
    assert rf._without_unsupported_advice(_advice(), {'severity': 'critical'}, _VAGUE) is None
    assert rf._without_unsupported_advice(_advice(), {'severity': 'warning'}, _VAGUE)['severity'] == 'ok'
