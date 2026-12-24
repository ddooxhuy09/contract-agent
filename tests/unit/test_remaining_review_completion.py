import json
from types import SimpleNamespace

import pytest
from langchain_core.documents import Document

from app.agents import risk_flagger as rf
from app.agents import labor_red_flags as lrf
from app.core.prompts import CLAUSE_RISK_COMPACT_RETRY, CLAUSE_RISK_PROMPT
from app.schemas.contract import Clause
from app.domain.entities.search import RetrievedChunk
from app.infrastructure.retrieval.legal_graph_rag import LegalGraphRag
from app.agents.legal_citations import quote_is_complete_provision


@pytest.mark.parametrize('body,violates', [
    ('Bên A không giữ lại tiền lương và không yêu cầu Bên B thực hiện bất kỳ biện pháp bảo đảm bằng tiền hoặc tài sản.', False),
    ('Công ty không được yêu cầu người lao động trong bất kỳ trường hợp nào sử dụng biện pháp bảo đảm bằng tiền để làm việc.', False),
    ('Công ty không giữ bản chính giấy tờ, nhưng yêu cầu NLĐ thực hiện biện pháp bảo đảm bằng tiền để làm việc.', True),
    ('Công ty không giữ bản chính giấy tờ và yêu cầu NLĐ nộp tiền đặt cọc để bảo đảm thực hiện hợp đồng.', True),
    ('Công ty không yêu cầu NLĐ bảo đảm bằng tiền và tài sản cho việc thực hiện hợp đồng.', False),
    ('Công ty không đóng BHXH và yêu cầu NLĐ dùng biện pháp bảo đảm bằng tiền.', True),
    ('Công ty không giữ bản chính giấy tờ và nộp tiền đặt cọc để bảo đảm thực hiện hợp đồng.', True),
    ('Công ty không giữ bản chính giấy tờ, yêu cầu NLĐ dùng biện pháp bảo đảm bằng tiền.', True),
    ('Công ty không giữ bản chính giấy tờ và sau đó yêu cầu NLĐ dùng biện pháp bảo đảm bằng tiền.', True),
])
@pytest.mark.parametrize('enabled', [False, True])
def test_negation_follows_its_predicate_not_a_fixed_character_window(monkeypatch, body, violates, enabled):
    monkeypatch.setattr(lrf, '_negation_check', lambda: enabled)
    flag = next(f for f in lrf._FLAGS if f.key == 'employment_deposit')
    assert lrf._violates(flag, body) is violates
    if not violates:
        problems = lrf.revised_clause_problems('NLĐ phải nộp tiền đặt cọc để bảo đảm thực hiện hợp đồng.', body, check_facts=False)
        assert not any('employment_deposit' in problem for problem in problems)


def test_deposit_scoping_does_not_change_legacy_insurance_scan(monkeypatch):
    monkeypatch.setattr(lrf, '_negation_check', lambda: False)
    flag = next(f for f in lrf._FLAGS if f.key == 'no_bhxh')
    assert lrf._hits(flag, 'Công ty không giữ giấy tờ và không đóng BHXH bắt buộc.')


@pytest.mark.parametrize('key,body', [
    ('employment_deposit', 'Nếu người lao động không hoàn thành việc bàn giao theo đúng thời hạn đã thỏa thuận thì phải nộp tiền đặt cọc để bảo đảm thực hiện hợp đồng.'),
    ('fine_deduct_wage', 'Nếu người lao động không hoàn thành công việc đúng thời hạn đã thỏa thuận thì bị phạt tiền và khấu trừ lương.'),
])
def test_negated_condition_does_not_negate_a_positive_penalty(monkeypatch, key, body):
    monkeypatch.setattr(lrf, '_negation_check', lambda: True)
    assert lrf._violates(next(f for f in lrf._FLAGS if f.key == key), body)


@pytest.mark.parametrize('label', ['buổi tối', 'BUỔI TỐI'])
def test_evening_requires_condition_before_night_pay_claim(label):
    body = f'Người lao động làm thêm {label} và không được trả thêm tiền.'
    result = {'severity': 'critical', 'loai': 'vi_pham', 'contract_quote': body,
              'missing_content': [], 'issue': 'Hợp đồng không trả khoản cộng thêm cho làm thêm ban đêm.'}
    assert rf._judgement_feedback(result, body)
    result['issue'] = 'Không trả lương làm thêm; nếu giờ thực tế thuộc ban đêm thì còn phải trả các khoản cộng thêm.'
    assert not rf._judgement_feedback(result, body)
    for condition in ['chỉ khi', 'khi', 'trong trường hợp']:
        result['issue'] = f'Làm thêm không lương; {condition} giờ thực tế thuộc ban đêm mới phát sinh khoản cộng thêm.'
        assert not rf._judgement_feedback(result, body)
    explicit = body.replace(label, 'ban đêm')
    result.update(contract_quote=explicit, issue='Hợp đồng không trả khoản cộng thêm cho làm thêm ban đêm.')
    assert not rf._judgement_feedback(result, explicit)


@pytest.mark.parametrize('evidence', ['căn cứ xác định', 'dữ kiện để chứng minh', 'thông tin xác nhận'])
def test_unknown_exception_evidence_is_not_a_missing_contract_term(evidence):
    body = 'Bên thuê được tự ý ngừng thanh toán toàn bộ tiền thuê.'
    result = {'severity': 'critical', 'loai': 'vi_pham', 'contract_quote': body, 'missing_content': [],
              'issue': f'Thỏa thuận ngừng trả tiền trái nghĩa vụ thanh toán. Hợp đồng không nêu {evidence} điều kiện miễn nghĩa vụ.'}
    assert not rf._judgement_feedback(result, body)
    result['issue'] = 'Hợp đồng không nêu thời hạn thanh toán.'
    assert rf._judgement_feedback(result, body)


@pytest.mark.parametrize('proof', ['cho thấy', 'xác định', 'để chứng minh'])
def test_no_evidence_of_exception_is_not_a_claim_that_legal_sources_are_missing(proof):
    body = 'Bên thuê được tự ý ngừng trả tiền mà không cần lý do.'
    result = {'severity': 'critical', 'loai': 'vi_pham', 'contract_quote': body, 'missing_content': [],
              'issue': f'Thỏa thuận ngừng trả tiền trái nghĩa vụ thanh toán. Ngữ cảnh không có căn cứ {proof} bên thuê thuộc đối tượng được miễn nghĩa vụ.'}
    assert not rf._judgement_feedback(result, body)
    for issue in ['Hợp đồng thiếu căn cứ pháp lý.', 'Ngữ cảnh không có căn cứ pháp lý nên hợp đồng thiếu nội dung.']:
        assert rf._judgement_feedback({**result, 'issue': issue}, body)


def test_not_stating_exempt_status_is_not_a_required_contract_term():
    body = 'Bên thuê không phải thanh toán bất cứ tiền thuê nào.'
    issue = 'Thỏa thuận miễn tiền thuê trái nghĩa vụ thanh toán; hợp đồng không nêu bên thuê thuộc đối tượng loại trừ mà lại miễn mọi khoản tiền thuê.'
    result = {'severity': 'critical', 'loai': 'vi_pham', 'contract_quote': body, 'missing_content': [], 'issue': issue}
    assert not rf._judgement_feedback(result, body)
    assert rf._judgement_feedback({**result, 'loai': 'thieu_noi_dung', 'missing_content': ['Căn cứ miễn thanh toán']}, body)


def test_context_caveat_does_not_turn_independent_quantitative_conflict_into_missing_term():
    body = 'Mức giá thuê là 2.700.000 đồng/tháng.'
    issue = ('Hợp đồng không nêu địa bàn áp dụng bảng giá, nhưng mức thấp nhất trong bảng là 3.800.000 đồng/tháng, '
             'cao hơn giá đã thỏa thuận; do đó giá thấp hơn mọi mức sàn mà không phải đoán địa bàn.')
    result = {'severity': 'critical', 'loai': 'vi_pham', 'title': 'Giá thuê thấp hơn mức sàn',
              'contract_quote': body, 'missing_content': [], 'issue': issue}
    assert not rf._judgement_feedback(result, body)
    assert rf._judgement_feedback({**result, 'title': 'Không nêu địa bàn áp dụng'}, body)
    assert rf._judgement_feedback({**result, 'missing_content': ['Địa bàn áp dụng']}, body)
    assert rf._judgement_feedback({**result, 'issue': 'Hợp đồng không nêu địa bàn áp dụng nên trái quy định.'}, body)


def test_conditional_documented_cost_review_is_not_a_requirement_to_attach_records_to_contract():
    body = 'Bên thuê phải bồi thường chi phí sửa chữa bằng 20 triệu đồng khi chấm dứt trước hạn.'
    law = 'Chi phí sửa chữa được xác định theo các khoản chi có chứng từ hợp lệ.'
    result = {'severity': 'warning', 'loai': 'vi_pham', 'contract_quote': body, 'missing_content': [],
              'issue': 'Điều khoản không nêu chi phí thực tế mà ấn định số tiền cố định. Cần đối chiếu chứng từ; nếu chi phí thực tế khác thì khoản này cần điều chỉnh.'}
    assert not rf._judgement_feedback(result, body, law)
    caution = {**result, 'issue': 'Hợp đồng không nêu chứng từ chi phí. Cần xác minh thực tế. Mức cố định có rủi ro không tương ứng với chi phí có chứng từ; chưa đủ căn cứ kết luận.'}
    assert not rf._judgement_feedback(caution, body, law)
    assert rf._judgement_feedback({**caution, 'severity': 'critical'}, body, law)
    assert rf._judgement_feedback({**result, 'issue': 'Hợp đồng không nêu chứng từ. Mức chi phí trái luật chắc chắn.'}, body, law)
    assert rf._judgement_feedback(result, body, 'Nguồn không yêu cầu chứng từ.')
    assert rf._judgement_feedback({**result, 'severity': 'critical'}, body, law)
    assert rf._judgement_feedback({**result, 'missing_content': ['Chứng từ sửa chữa']}, body, law)
    assert rf._judgement_feedback({**result, 'loai': 'thieu_noi_dung'}, body, law)
    required = {**result, 'issue': result['issue'] + ' Bắt buộc ghi chứng từ vào hợp đồng.'}
    assert rf._judgement_feedback(required, body, law)
    result.update(issue='Thiếu dữ kiện bắt buộc.', missing_content=['Thời hạn thanh toán'])
    assert rf._judgement_feedback(result, body)


def test_critical_summary_preserves_individually_verified_conditional_warning(monkeypatch):
    paper = 'Công ty giữ bản chính giấy tờ.'
    cost = 'NLĐ bồi thường chi phí đào tạo bằng 4 tháng lương khi nghỉ trước hạn.'
    body = paper + '\n' + cost
    paper_law = 'Người sử dụng lao động không được giữ bản chính giấy tờ của người lao động.'
    cost_law = 'Chi phí đào tạo gồm các khoản chi có chứng từ hợp lệ.'
    docs = [Document(page_content=paper_law, metadata={'path': 'law.D17.K1', 'status_flag': 1}),
            Document(page_content=cost_law, metadata={'path': 'law.D62.K3', 'status_flag': 1})]
    findings = []
    for title, reason, quote, severity, law, path in [
        ('Giữ giấy tờ', 'Giữ bản chính giấy tờ trái điều cấm.', paper, 'critical', paper_law, 'law.D17.K1'),
        ('Chi phí cần xác minh', 'Điều khoản không nêu chi phí thực tế mà ấn định 4 tháng lương. Cần đối chiếu chứng từ; nếu chi phí khác thì khoản này cần điều chỉnh.', cost, 'warning', cost_law, 'law.D62.K3'),
    ]:
        findings.append({'title': title, 'reason': reason, 'contract_quote': quote, 'severity': severity,
                         'legal_citations': [{'title': '', 'quote': law, 'evidence_path': path}], 'evidence_paths': [path]})
    answer = {'severity': 'critical', 'loai': 'vi_pham', 'issue': 'Tóm tắt AI cần kiểm lại.',
              'missing_content': [], 'findings': findings, 'revised_clause': None}
    monkeypatch.setattr(rf, 'chat_completion', lambda *a, **kw: json.dumps(answer))
    result = rf._judge('Đánh giá', 'fake', '8', verify_rule=True, clause_text=body,
                       contract_text=body, quote_text=body, legal_docs=docs, as_of_date='2026-01-02')
    assert '_filtered_findings' not in result
    assert len(result['findings']) == 2
    assert result['findings'][1]['severity'] == 'warning'
    assert result['title'] == 'Giữ giấy tờ · Chi phí cần xác minh'


@pytest.mark.parametrize('removed_severity,change_advice,unsafe,keep', [('info', False, False, True), ('info', True, False, False), ('warning', False, False, False), ('info', False, True, False)])
def test_final_draft_survives_only_optional_advice_about_an_unchanged_verbatim_passage(removed_severity, change_advice, unsafe, keep):
    duty = 'Bên thuê không phải thanh toán tiền thuê.'
    advice = 'Quyền khác khi có nhu cầu và theo thỏa thuận hai bên.'
    body = duty + '\n' + advice
    law = 'Bên thuê có nghĩa vụ thanh toán đầy đủ tiền thuê theo thỏa thuận.'
    docs = [Document(page_content=law, metadata={'path': 'law.D8.K1', 'status_flag': 1})]
    good = {'title': 'Không thanh toán', 'reason': 'Thỏa thuận miễn thanh toán trái nghĩa vụ trả tiền thuê.',
            'contract_quote': duty, 'severity': 'critical', 'evidence_paths': ['law.D8.K1'],
            'legal_citations': [{'title': '', 'quote': law, 'evidence_path': 'law.D8.K1'}]}
    rejected = {'title': 'Góp ý cần làm rõ', 'reason': 'Cụm khi có nhu cầu cần làm rõ.',
                'contract_quote': advice, 'severity': removed_severity, 'legal_citations': [], 'evidence_paths': []}
    candidate = 'Bên thuê thanh toán đầy đủ tiền thuê theo thỏa thuận.\n' + (advice if not change_advice else 'Bên thuê tự quyết định các quyền khác.')
    if unsafe:
        docs.append(Document(page_content='Không được giữ bản chính giấy tờ tùy thân của người lao động.', metadata={'path': 'law.D17.K1', 'status_flag': 1}))
        candidate += '\nCông ty hoàn trả bản chính hộ chiếu khi kết thúc hợp đồng.'
    result = {'severity': 'critical', 'loai': 'vi_pham', 'findings': [good, rejected], 'revised_clause': candidate}
    checked = rf._verified_finding_subset(result, body, docs, '2026-01-02', body, quote_text=body)
    assert checked is not None and checked['findings'] == [good]
    assert checked['actions'] == [] and checked['recommendation'] is None
    assert checked['revised_clause'] == (candidate if keep else None)
    if keep:
        for malformed in [[], None, 'Một câu không có trong hợp đồng.']:
            result['findings'][1] = {**rejected, 'contract_quote': malformed}
            assert rf._verified_finding_subset(result, body, docs, '2026-01-02', body, quote_text=body)['revised_clause'] is None


def test_time_period_definition_is_retrieved_without_assuming_evening_is_night(monkeypatch):
    seen = []
    monkeypatch.setattr(rf, '_retrieve_legal_raw', lambda *a: [])
    monkeypatch.setattr(rf, 'augment_legal_evidence', lambda docs, *a, **kw: seen.append(kw) or [])
    rf._retrieve_legal(Clause(clause_number='8', title='Lịch làm', summary='Làm thêm buổi tối.'),
                       'Làm thêm buổi tối.', 'HĐLĐ', '2026-01-02', clause_text='Làm thêm buổi tối.')
    assert 106 in seen[0]['articles']


@pytest.mark.parametrize('as_of,expected', [('2020-06-01', ['old', 'live']), ('2026-06-01', ['live', 'future'])])
def test_judge_sources_exclude_instruments_invalid_at_review_date(monkeypatch, as_of, expected):
    docs = [Document(page_content='Quy định nguồn ' + key, metadata=meta | {'path': key + '.D8'})
            for key, meta in [
                ('old', {'status_flag': 2, 'eff_from': '2018-01-01', 'eff_to': '2022-01-01'}),
                ('live', {'status_flag': 1, 'eff_from': '2018-01-01'}),
                ('future', {'status_flag': 3, 'eff_from': '2025-01-01'}),
            ]]
    monkeypatch.setattr(rf, '_retrieve_legal_raw', lambda *a: docs)
    monkeypatch.setattr(rf, 'augment_legal_evidence', lambda sources, *a, **kw: sources)
    monkeypatch.setattr(rf, 'filter_sector_mismatches', lambda sources, *a, **kw: (sources, []))
    actual, context = rf._retrieve_legal(Clause(clause_number='9', summary='Một nghĩa vụ.'), '', 'HĐLĐ', as_of)
    assert [d.metadata['path'].split('.')[0] for d in actual] == expected
    for key in ['old', 'live', 'future']:
        assert ('Quy định nguồn ' + key in context) == (key in expected)


@pytest.mark.parametrize('illegal', [False, True])
def test_training_review_does_not_get_unusable_illegal_termination_cost_cap_source(monkeypatch, illegal):
    conditional = Document(page_content='Nghĩa vụ khi đơn phương chấm dứt hợp đồng lao động trái pháp luật. Phải hoàn trả chi phí đào tạo.', metadata={'path': 'law.D8'})
    general = Document(page_content='Chi phí đào tạo gồm các khoản chi có chứng từ hợp lệ.', metadata={'path': 'law.D9'})
    monkeypatch.setattr(rf, '_retrieve_legal_raw', lambda *a: [conditional, general])
    monkeypatch.setattr(rf, 'augment_legal_evidence', lambda docs, *a, **kw: docs)
    monkeypatch.setattr(rf, 'filter_sector_mismatches', lambda docs, *a, **kw: (docs, []))
    body = 'NLĐ đơn phương chấm dứt hợp đồng lao động ' + ('trái pháp luật ' if illegal else '') + 'thì hoàn trả chi phí đào tạo.'
    docs, context = rf._retrieve_legal(Clause(clause_number='8', summary=body), '', 'HĐLĐ', '2026-01-02', clause_text=body)
    assert (conditional in docs) is illegal
    assert general in docs
    assert ('Nghĩa vụ khi' in context) is illegal


@pytest.mark.parametrize('existing_end,expected_end', [(None, '2022-01-01'), ('2020-01-01', '2020-01-01'), ('2024-01-01', '2022-01-01')])
def test_full_repeal_relation_overrides_stale_partial_status_without_losing_history(existing_end, expected_end):
    old = RetrievedChunk(content='Quy định cũ.', metadata={'path': 'old.D8', 'doc_id': 'old',
                         'status_flag': 4, 'eff_from': '2018-01-01', 'eff_to': existing_end})
    partial = RetrievedChunk(content='Văn bản chỉ sửa một phần.', metadata={'path': 'partial.D8', 'doc_id': 'partial',
                             'status_flag': 4, 'eff_from': '2018-01-01'})
    chunks = SimpleNamespace(expand_paths=lambda *a: {'repeal_boundaries': {'old': '2022-01-01'}},
                             get_texts_by_paths=lambda *a: {}, get_meta_by_paths=lambda *a: {})
    graph = LegalGraphRag(SimpleNamespace(), chunks)
    graph._expand_seeds({'old.D8': old, 'partial.D8': partial}, 'Một nghĩa vụ.')
    assert old.metadata['eff_to'] == expected_end
    assert graph._validity_key(old, '2019-06-01')[0] == 0
    assert graph._validity_key(old, '2026-06-01')[0] == 99
    assert graph._validity_key(partial, '2026-06-01')[0] == 0
    assert 'eff_to' not in partial.metadata


def test_applicability_summary_is_not_added_to_verbatim_contract_quote_source(monkeypatch):
    body = 'Các bên thực hiện nghĩa vụ trong điều khoản này.'
    related = 'Điều khác chứa nguyên văn thỏa thuận liên quan.'
    summary = 'Tóm tắt do máy trích: công việc chuyên môn.'
    seen = []
    monkeypatch.setattr(rf, '_resolve_clause_text', lambda *a: body)
    monkeypatch.setattr(rf, '_referenced_clauses', lambda *a: related)
    monkeypatch.setattr(rf, '_retrieve_legal', lambda *a, **kw: ([Document(page_content='Luật', metadata={})], 'Luật'))
    monkeypatch.setattr(rf, '_judge', lambda *a, **kw: seen.append(kw) or {'severity': 'ok', 'issue': ''})
    assert rf.evaluate_clause(Clause(clause_number='8', summary=body), job_context=summary) is None
    assert summary in seen[0]['contract_text']
    assert related in seen[0]['quote_text'] and summary not in seen[0]['quote_text']


def test_output_example_and_retry_do_not_force_partial_or_draftless_answers():
    prompt = CLAUSE_RISK_PROMPT.format(clause_number='8', clause_title_suffix='', clause_text='Gốc',
                                     clause_summary='', referenced_clauses='', legal_context='Nguồn')
    output = prompt.split('## Output')[-1]
    json.loads(output[output.index('{'):])
    assert 'tối đa 3 mục' not in CLAUSE_RISK_COMPACT_RETRY
    assert 'không giới hạn số findings/reasons' in CLAUSE_RISK_COMPACT_RETRY


def test_repair_keeps_system_legal_date_without_inventing_signature_date(monkeypatch):
    prompts = []

    def chat(prompt, **kwargs):
        prompts.append(prompt)
        if len(prompts) == 1:
            return json.dumps({'severity': 'critical', 'loai': 'vi_pham', 'issue': 'Nhận định cần kiểm.',
                               'contract_quote': 'Câu không có trong hợp đồng.', 'missing_content': []})
        return '{"severity":"ok","loai":"khong_co","issue":"","missing_content":[]}'

    monkeypatch.setattr(rf, 'chat_completion', chat)
    rf._judge('Đánh giá', 'fake', '9', verify_rule=True, clause_text='Điều khoản gốc.',
              contract_text='Điều khoản gốc.', as_of_date='2023-09-17')
    assert len(prompts) == 2
    for prompt in prompts:
        assert '2023-09-17' in prompt
        assert 'không lấy ngày bắt đầu thay ngày ký' in prompt
    assert '"legal_as_of_date":"2023-09-17"' in prompts[1].replace(': ', ':')
    for prompt in prompts:
        assert 'Phân biệt thời điểm huy động với số lượng' in prompt


def test_draft_preserves_independent_training_agreement_conditions():
    law = 'Hợp đồng đào tạo nghề có chi phí đào tạo và trách nhiệm hoàn trả chi phí đào tạo.'
    draft = 'NLĐ đã được đào tạo và đơn phương chấm dứt hợp đồng trái pháp luật thì hoàn trả chi phí đào tạo có chứng từ.'
    assert rf._draft_entitlement_feedback({'revised_clause': draft}, law)
    complete = ('Điều kiện hoàn trả được xác định theo thỏa thuận đào tạo hợp pháp và pháp luật; '
                'chi phí được đối chiếu chứng từ, không tự ấn định theo tháng lương.')
    assert not rf._draft_entitlement_feedback({'revised_clause': complete}, law)
    assert not rf._draft_entitlement_feedback({'revised_clause': None}, law)


@pytest.mark.parametrize('paper', ['bản chính hộ chiếu', 'bản gốc chứng chỉ', 'bản chính văn bằng'])
def test_draft_cannot_delay_returning_original_documents_until_contract_ends(paper):
    law = 'Người sử dụng lao động không được giữ bản chính giấy tờ tùy thân, văn bằng, chứng chỉ của người lao động.'
    delayed = f'Công ty không giữ {paper}; Công ty hoàn trả {paper} (nếu đã nhận) khi chấm dứt hợp đồng.'
    assert rf._draft_entitlement_feedback({'revised_clause': delayed}, law)
    immediate = delayed.replace('khi chấm dứt hợp đồng', 'ngay sau khi đối chiếu')
    assert not rf._draft_entitlement_feedback({'revised_clause': immediate}, law)
    assert not rf._draft_entitlement_feedback({'revised_clause': 'Công ty bàn giao bản sao hồ sơ khi hợp đồng kết thúc.'}, law)


@pytest.mark.parametrize('rate', ['85', '27', '41,5'])
def test_other_obligation_rate_does_not_turn_statutory_night_pay_reference_into_formula(rate):
    law = 'Người lao động làm thêm giờ vào ban đêm còn được trả thêm 20% tiền lương.'
    draft = (f'Tiền lương thử việc bằng {rate}% mức lương công việc.\n'
             'Làm thêm giờ và làm việc ban đêm được trả lương đầy đủ theo Điều 98 Bộ luật Lao động.')
    assert not rf._draft_entitlement_feedback({'revised_clause': draft}, law)
    incomplete = draft + '\nLàm việc ban đêm được trả thêm 30% tiền lương.'
    assert rf._draft_entitlement_feedback({'revised_clause': incomplete}, law)
    # An unrelated 20% cannot supply the missing night overtime entitlement either.
    assert rf._draft_entitlement_feedback({'revised_clause': incomplete + '\nPhụ cấp trách nhiệm bằng 20% lương.'}, law)
    complete = incomplete + '\nLàm thêm giờ vào ban đêm còn được trả thêm 20% theo luật.'
    assert not rf._draft_entitlement_feedback({'revised_clause': complete}, law)


@pytest.mark.parametrize('days,point', [('03', 'b'), ('05', 'e')])
def test_employer_notice_draft_keeps_source_specific_notice_exception(days, point):
    law = f'c) Ít nhất {days} ngày làm việc với hợp đồng ngắn hạn và đối với trường hợp quy định tại điểm {point} khoản 1 Điều này;'
    draft = 'Bên A phải báo trước ít nhất 30 ngày, trừ các trường hợp không phải báo trước theo luật.'
    assert rf._draft_entitlement_feedback({'revised_clause': draft}, law)
    complete = draft + f' Trường hợp tại điểm {point} khoản 1 thì Bên A báo trước ít nhất {days} ngày làm việc.'
    assert not rf._draft_entitlement_feedback({'revised_clause': complete}, law)
    assert not rf._draft_entitlement_feedback({'revised_clause': 'Bên A thực hiện căn cứ, thời hạn báo trước và các ngoại lệ theo Điều luật được dẫn chiếu.'}, law)
    assert not rf._draft_entitlement_feedback({'revised_clause': 'Bên B báo trước ít nhất 30 ngày, trừ các trường hợp luật định.'}, law)
    assert not rf._draft_entitlement_feedback({'revised_clause': 'Bên A được người lao động báo trước ít nhất 30 ngày khi nghỉ việc.'}, law)
    split = 'b) Bên A có quyền chấm dứt theo luật và phải báo trước cho Bên B; đối với hợp đồng dài hạn, thời hạn báo trước là ít nhất 30 ngày.'
    assert rf._draft_entitlement_feedback({'revised_clause': split}, law)
    assert not rf._draft_entitlement_feedback({'revised_clause': split + f' Trường hợp điểm {point} khoản 1 thì báo trước {days} ngày làm việc.'}, law)
    claim = {'severity': 'critical', 'loai': 'vi_pham', 'missing_content': [], 'contract_quote': 'Bên A chấm dứt không cần báo trước.',
             'issue': 'Với hợp đồng dài hạn, Bên A phải báo trước ít nhất 30 ngày trong mọi trường hợp.'}
    assert rf._judgement_feedback(claim, claim['contract_quote'], law)


@pytest.mark.parametrize('rate', ['27', '41,5', '63'])
def test_finding_explains_its_own_contractual_rate(rate):
    body = f'Công ty giữ {rate}% lương bảo đảm hợp đồng.'
    finding = {'severity': 'critical', 'contract_quote': body, 'reason': 'Giữ tiền bảo đảm trái quy định.'}
    result = {'severity': 'critical', 'loai': 'vi_pham', 'findings': [finding]}
    assert rf._findings_feedback(result, body, None, None)
    finding['reason'] = f'Giữ {rate}% lương để bảo đảm không thuộc trường hợp được khấu trừ.'
    assert not rf._findings_feedback(result, body, None, None)


def test_other_obligation_rate_in_broad_quote_does_not_invalidate_document_retention():
    body = 'Công ty hỗ trợ 5% thay bảo hiểm. Công ty giữ bản chính giấy tờ.'
    finding = {'severity': 'critical', 'contract_quote': body,
               'reason': 'Giữ bản chính giấy tờ là hành vi bị cấm.'}
    assert not rf._findings_feedback({'severity': 'critical', 'loai': 'vi_pham', 'findings': [finding]},
                                     body, None, None)


@pytest.mark.parametrize('other_path', ['law.D8.K3', 'other.D8.K2', 'law.D9.K2'])
def test_citation_alignment_never_guesses_ambiguous_or_other_article(other_path):
    quote = 'Người sử dụng lao động không được giữ giấy tờ bản chính.'
    docs = [Document(page_content='1. Nội dung khác.', metadata={'path': 'law.D8.K1'}),
            Document(page_content='2. ' + quote, metadata={'path': 'law.D8.K2'}),
            Document(page_content='3. ' + quote, metadata={'path': other_path})]
    result = {'legal_citations': [{'title': 'Điều 8', 'quote': quote, 'evidence_path': 'law.D8.K1'}],
              'evidence_paths': ['law.D8.K1']}
    # Another article/instrument is excluded; two sibling matches are ambiguous.
    if other_path != 'law.D8.K3':
        docs.pop(1)
    rf._canonical_evidence_paths(result, docs)
    assert result['legal_citations'][0]['evidence_path'] == 'law.D8.K1'


@pytest.mark.parametrize('quote,body,path', [
    ('Cách chức.', 'Điều 8. Hình thức\n3. Cách chức.\n4. Sa thải.', 'law.D8.K3'),
    ('Không.', 'Điều 8. Lựa chọn\n1. Không.\n2. Có.', 'law.D8.K1'),
    ('Đồng ý.', 'Điều 8. Lựa chọn\n1. Lựa chọn:\na) Phản đối.\nb) Đồng ý.\nc) Khác.', 'law.D8.K1.b'),
])
def test_short_quote_is_accepted_only_for_entire_addressed_provision(quote, body, path):
    assert quote_is_complete_provision(quote, body, path)
    docs = [Document(page_content=body, metadata={'path': path, 'status_flag': 1})]
    result = {'severity': 'warning', 'legal_citations': [{'title': '', 'quote': quote, 'evidence_path': path}],
              'evidence_paths': [path]}
    assert not rf._citation_feedback(result, docs, as_of_date='2026-01-02')
    assert not quote_is_complete_provision(quote[:-2], body, path)
    assert not quote_is_complete_provision(quote, body, 'law.D8')
    assert rf._citation_feedback({**result, 'legal_citations': [{'title': '', 'quote': quote[:-2], 'evidence_path': path}]}, docs)


def test_aligned_path_does_not_overwrite_a_conflicting_provision_title():
    quote = 'Phạt tiền, cắt lương thay việc xử lý kỷ luật lao động.'
    docs = [Document(page_content='Điều 127. Hành vi bị cấm\n1. Nội dung khác.',
                     metadata={'path': 'law.D127.K1', 'doc_number': '45/2019/QH14', 'title': 'Bộ luật Lao động', 'status_flag': 1}),
            Document(page_content='Điều 127. Hành vi bị cấm\n2. ' + quote,
                     metadata={'path': 'law.D127.K2', 'doc_number': '45/2019/QH14', 'title': 'Bộ luật Lao động', 'status_flag': 1})]
    result = {'severity': 'warning', 'legal_citations': [{'title': 'Khoản 1 Điều 127 Bộ luật Lao động',
               'quote': quote, 'evidence_path': 'law.D127.K1'}], 'evidence_paths': ['law.D127.K1']}
    rf._canonical_evidence_paths(result, docs)
    assert result['legal_citations'][0]['evidence_path'] == 'law.D127.K2'
    assert result['legal_citations'][0]['title'].startswith('Khoản 1')
    assert rf._citation_feedback(result, docs, as_of_date='2026-01-02')


def test_unstated_exception_does_not_discard_a_prohibited_act():
    body = 'Trường hợp Bên B mang thai, Bên A có quyền chấm dứt hợp đồng ngay lập tức.'
    unstated = 'Điều khoản không nêu các ngoại lệ này và cho quyền chấm dứt vô điều kiện.'
    result = {'severity': 'critical', 'loai': 'vi_pham', 'contract_quote': body, 'missing_content': [],
              'title': 'Chấm dứt hợp đồng ngay khi người lao động mang thai',
              'issue': 'Khoản 3 Điều 4 cho Bên A quyền chấm dứt hợp đồng ngay lập tức khi Bên B mang thai. Điều 137 khoản 3 '
                       'BLLĐ 2019 cấm người sử dụng lao động đơn phương chấm dứt vì lý do mang thai, trừ trường hợp đặc biệt. '
                       + unstated}
    assert not rf._judgement_feedback(result, body)
    # Still rejected: nothing but the omission, or a clause that already contains the prohibition.
    assert rf._judgement_feedback({**result, 'issue': unstated}, body)
    lawful = 'Bên A không được chấm dứt hợp đồng khi Bên B mang thai.'
    assert rf._judgement_feedback({**result, 'contract_quote': lawful}, lawful)
