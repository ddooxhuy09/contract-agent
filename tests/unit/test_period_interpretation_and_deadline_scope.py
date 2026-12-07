from types import SimpleNamespace
from langchain_core.documents import Document
from app.agents import qa_evidence as evidence
from app.vectorstore import retriever


def test_interpretation_source_is_verified_current_and_deduplicated(monkeypatch):
    row=('civil','91/2015/QH13','Bộ luật Dân sự','Bộ luật',1,None,'2017-01-01',None,'2015-11-24','https://example.org')
    class Documents:
        def find_rows_by_title(self, name, as_of):
            assert name=='Bộ luật Dân sự'
            return [row]
    class Chunks:
        def find_article_chunks(self, doc_id, pattern, limit):
            assert doc_id=='civil'
            n=4 if pattern==r'\.D4(\.|$)' else 404
            return [(f'Điều {n}. Toàn điều có điều kiện.',f'civil.D{n}.K1')]
    monkeypatch.setattr(evidence,'get_legal_docs',lambda:Documents())
    monkeypatch.setattr(evidence,'get_legal_chunks',lambda:Chunks())
    originals=[Document(page_content='Nghĩa vụ BHXH',metadata={'doc_number':'45/2019/QH14','article':168})]
    docs=evidence.augment_contract_interpretation_evidence(originals,'2026-01-15')
    assert [d.metadata['article'] for d in docs]==[168,404]
    assert docs[0] is originals[0]
    assert docs[-1].metadata['evidence_paths']==['civil.D404.K1']
    assert len(evidence.augment_contract_interpretation_evidence(docs,'2026-01-15'))==2
    assert evidence.augment_contract_interpretation_evidence(originals,'2015-01-01') is originals


def test_absent_interpretation_source_never_implies_compliance(monkeypatch):
    monkeypatch.setattr(evidence,'get_legal_docs',lambda:None)
    monkeypatch.setattr(evidence,'get_legal_chunks',lambda:None)
    docs=[Document(page_content='Nghĩa vụ chưa đủ ngữ cảnh')]
    assert evidence.augment_contract_interpretation_evidence(docs,'2026-01-15') is docs


def test_date_in_administrative_question_does_not_inject_civil_deadline(monkeypatch):
    class Documents:
        def find_rows_by_title(self,name,as_of):
            assert name!='Bộ luật Dân sự','Date alone does not establish a civil relation'
            return []
    class Search:
        def search(self,*a,**k):return []
    monkeypatch.setattr(retriever,'get_legal_docs',lambda:Documents())
    monkeypatch.setattr(retriever,'get_legal_search',lambda:Search())
    monkeypatch.setattr(retriever,'get_legal_chunks',lambda:SimpleNamespace())
    assert retriever.retrieve_general_legal('Thời hạn thẩm định hồ sơ công nhận điểm du lịch ngày 1/4/2024?', ['Luật Du lịch'],'2024-04-01')==[]


def test_period_judge_requests_observed_exclusion_before_concluding(monkeypatch):
    import json
    from app.agents import risk_flagger as rf
    captured=[]
    def complete(prompt,**kwargs):
        captured.append(prompt)
        return json.dumps({'period_reading':{'commitment_quote':'Trong 06 tháng đầu, công ty đóng BHXH.','later_exclusion_quote':None},'severity':'ok','issue':''})
    monkeypatch.setattr(rf,'chat_completion',complete)
    result=rf._judge('nguyên văn và luật', 'groq','2',contract_text='Trong 06 tháng đầu, công ty đóng BHXH.')
    assert 'later_exclusion_quote' in captured[0]
    assert result['period_reading']['later_exclusion_quote'] is None


def test_semantic_rejection_retries_reasoning_instead_of_claiming_bad_json(monkeypatch):
    import json
    from app.agents import risk_flagger as rf
    prompts=[]
    outputs=iter([{'severity':'critical','loai':'vi_pham','issue':'Chỉ đóng trong 06 tháng đầu.'},
                  {'severity':'ok','loai':'khong_co','issue':''}])
    def complete(prompt,**kwargs):
        prompts.append(prompt)
        return json.dumps(next(outputs))
    monkeypatch.setattr(rf,'chat_completion',complete)
    result=rf._judge('Nguồn và sự kiện.', 'groq','2',verify_rule=True,contract_text='Trong 06 tháng đầu, công ty đóng BHXH.')
    assert result['severity']=='ok'
    assert 'không phải lỗi định dạng' in prompts[1]
    assert 'Lần trả lời trước không đọc được' not in prompts[1]
    assert 'Nhãn phân loại lần trước thiếu' not in prompts[1]


def test_bare_bhxh_period_claim_stays_visible_advice_with_source_checks():
    from app.agents.risk_flagger import _period_scope_advice
    claim={'severity':'critical','loai':'vi_pham','issue':'Chỉ đóng BHXH trong 06 tháng đầu.',
           'evidence_paths':['labor.D168.K1']}
    law='Điều 168. Tham gia bảo hiểm xã hội.\nĐiều 404. Giải thích hợp đồng'
    for months in ('01','06','12'):
        body=f'Điều 2. Thỏa thuận\nTrong {months} tháng đầu làm việc hưởng đủ lương, công ty thực hiện đóng BHXH bắt buộc cho nhân viên.'
        result=_period_scope_advice(claim,body,law)
        assert result['severity']=='info' and result['loai']=='gop_y'
        assert result['revised_clause'] is None and result['_period_scope_review']
        assert 'Có thể' in result['actions'][0]
    body='Trong 06 tháng đầu, công ty đóng BHXH bắt buộc cho nhân viên.'
    assert _period_scope_advice(claim,body,'Điều 168. Tham gia bảo hiểm xã hội.') is None
    assert _period_scope_advice({**claim,'evidence_paths':[]},body,law) is None
    assert _period_scope_advice({'severity':'ok'},body,law) is None


def test_scope_advice_never_handles_real_exclusions_rates_delays_or_compound_terms():
    from app.agents.risk_flagger import _period_scope_advice
    claim={'severity':'critical','loai':'vi_pham','issue':'Giới hạn thời gian đóng BHXH.',
           'evidence_paths':['labor.D168.K1']}
    law='Điều 168. Tham gia bảo hiểm xã hội.\nĐiều 404. Giải thích hợp đồng'
    base='Trong 06 tháng đầu, công ty đóng BHXH bắt buộc cho nhân viên.'
    for body in ('Chỉ '+base,base+' Sau đó công ty ngừng đóng BHXH.',
                 base+' Mức đóng 1%.',base+' Nhân viên nộp giấy tờ gốc.',
                 'Trong 06 tháng đầu, công ty không đóng BHXH bắt buộc cho nhân viên.',
                 'Sau 06 tháng đầu, công ty đóng BHXH bắt buộc cho nhân viên.',
                 base.replace('06','00'),base.replace('BHXH','tiền lương')):
        assert _period_scope_advice(claim,body,law) is None,body


def test_scope_advice_is_applied_by_judge_without_clean_verdict(monkeypatch):
    import json
    from app.agents import risk_flagger as rf
    body='Trong 06 tháng đầu, công ty đóng BHXH bắt buộc cho nhân viên.'
    claim={'severity':'critical','loai':'vi_pham','issue':'Chỉ đóng trong 06 tháng đầu.',
           'evidence_paths':['labor.D168.K1']}
    monkeypatch.setattr(rf,'chat_completion',lambda *a,**k:json.dumps(claim))
    result=rf._judge('nguồn và hợp đồng','groq','2',verify_rule=True,contract_text=body,clause_text=body,
                     legal_text='Điều 168. Tham gia bảo hiểm xã hội.\nĐiều 404. Giải thích hợp đồng')
    assert result['severity']=='info' and result['loai']=='gop_y'
    assert result['_period_scope_review'] and result['issue']


def test_calendar_feedback_checks_inclusive_arithmetic_without_picking_label():
    from app.agents.qa_agent import _calendar_answer_feedback
    question='Hồ sơ ngày 1/4/2024, mốc 21/4/2024 đúng không?'
    assert _calendar_answer_feedback('Cộng 20 ngày (kể cả ngày nhận) = 21/4/2024.',question)
    assert not _calendar_answer_feedback('Đếm thời hạn 21 ngày, tính cả ngày đầu và cuối.',question)
    assert not _calendar_answer_feedback('Khoảng cách lịch là 20 ngày; hạn sau điều chỉnh cần nguồn.',question)


def test_calendar_feedback_rejects_silence_as_proof_but_keeps_uncertainty():
    from app.agents.qa_agent import _calendar_answer_feedback
    bad='Điều luật không quy định loại trừ ngày nghỉ cuối tuần; do đó Chủ nhật vẫn là ngày cuối hạn.'
    assert _calendar_answer_feedback(bad,'Ngày 1/4/2024 đến 21/4/2024?')
    good='Điều luật xác định 20 ngày. Mốc cộng lịch là 21/4; chưa xác minh quy tắc xử lý ngày nghỉ áp dụng cho thủ tục này.'
    assert not _calendar_answer_feedback(good,'Ngày 1/4/2024 đến 21/4/2024?')
