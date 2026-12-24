import json

import pytest

from app.agents import risk_flagger as risk
from app.vectorstore import retriever


INSPECTION='Nhân viên xuất trình bản chính giấy căn cước để đối chiếu; công ty trả lại ngay sau kiểm tra.'


def allegation():
    return {'severity':'critical','loai':'vi_pham','title':'Giữ giấy tờ',
            'issue':'Công ty giữ bản chính giấy căn cước của nhân viên.',
            'contract_quote':INSPECTION,'missing_content':[]}


def test_immediate_inspection_is_not_evidence_of_retention():
    assert risk._retention_feedback(allegation(),INSPECTION)
    real='Nhân viên giao bản chính giấy căn cước cho công ty giữ đến hết hợp đồng.'
    assert risk._retention_feedback(allegation(),real)==''
    assert risk._retention_feedback({'severity':'critical','loai':'vi_pham','issue':'Yêu cầu đặt cọc tiền.'},INSPECTION)==''
    assert not risk._document_inspection_return('Nhân viên xuất trình hộ chiếu để đối chiếu. Công ty trả ngay khoản tiền tạm ứng.')


def test_reading_error_is_corrected_inside_existing_two_attempts(monkeypatch):
    calls=[]
    outputs=iter([allegation(),{'severity':'ok','loai':'khong_co','issue':''}])
    def complete(prompt,**kwargs):
        calls.append(prompt)
        return json.dumps(next(outputs),ensure_ascii=False)
    monkeypatch.setattr(risk,'chat_completion',complete)
    result=risk._judge('p','groq','8',verify_rule=True,contract_text=INSPECTION)
    assert result['severity']=='ok' and len(calls)==2
    assert 'trả lại ngay' in calls[1]
    assert 'Đọc đúng chủ thể' in calls[0]


def test_persistent_false_claim_is_unchecked_not_automatically_clean(monkeypatch):
    monkeypatch.setattr(risk,'chat_completion',lambda *a,**k:json.dumps(allegation(),ensure_ascii=False))
    with pytest.raises(risk.JudgeUnparsable):
        risk._judge('p','groq','8',verify_rule=True,contract_text=INSPECTION)


def test_explicit_article_uses_verified_instrument_even_without_vector_hit(monkeypatch):
    law=('law','1/2020/QH14','Luật thử nghiệm','Luật',1,None,None,None,None,'https://official.invalid')
    class Repo:
        def find_rows_by_title(self,*a):return [law]
    class Search:
        def search(self,*a,**kw):return []
    calls=[]
    class Chunks:
        def find_article_chunks(self,doc_id,pattern,limit, *, as_of_date=None):
            assert as_of_date is not None
            calls.append((doc_id,pattern))
            return [('Điều 8. Quyền công dân\nNội dung quyền được quy định đầy đủ tại Điều này.','law.D8.K1')]
    monkeypatch.setattr(retriever,'get_legal_docs',lambda:Repo())
    monkeypatch.setattr(retriever,'get_legal_search',lambda:Search())
    monkeypatch.setattr(retriever,'get_legal_chunks',lambda:Chunks())
    docs=retriever.retrieve_general_legal('Điều 8 quy định thế nào?',['Luật thử nghiệm'],'2026-01-15',requested_articles=(8,))
    assert docs[0].metadata['article']==8 and docs[0].metadata['role']=='requested_article'
    assert calls==[('law',r'\.D8(\.|$)')]


def test_unverified_primary_does_not_silently_become_secondary_law(monkeypatch):
    from app.domain.ports.services import RetrievedChunk
    class Repo:
        def find_rows_by_title(self,name,*a):return [] if name=='Luật Tên gợi ý sai' else [('secondary',)]
    calls=[]
    class Search:
        def search(self,query,**kwargs):
            calls.append(kwargs)
            return [RetrievedChunk(content='Primary law recovered from corpus',metadata={'doc_id':'real-primary'})] if kwargs.get('doc_type_hint')=='Luật' else []
    monkeypatch.setattr(retriever,'get_legal_docs',lambda:Repo())
    monkeypatch.setattr(retriever,'get_legal_search',lambda:Search())
    monkeypatch.setattr(retriever,'get_legal_chunks',lambda:None)
    docs=retriever.retrieve_general_legal('original facts',['Luật Tên gợi ý sai','Luật Liên quan'],'2026-01-15')
    assert docs[0].metadata['doc_id']=='real-primary'
    assert calls[0]['doc_ids']==['secondary']
    assert any(call.get('doc_type_hint') == 'Luật' for call in calls)


def test_root_instrument_hint_excludes_guiding_documents(monkeypatch):
    from app.infrastructure.vector import pg_search
    monkeypatch.setattr(pg_search,'get_settings',lambda:type('Settings',(),{'legal_article_chunks_only':False})())
    search=pg_search.PgLegalVectorSearch(None)
    sql,params=search._base_where('Luật',None)
    assert 'd.doc_type ILIKE ANY' in sql and 'd.title ILIKE' not in sql
    assert ['Luật%','Bộ luật%'] in params


def test_verified_title_with_no_chunks_still_recovers_primary_evidence(monkeypatch):
    from app.domain.ports.services import RetrievedChunk
    class Repo:
        def find_rows_by_title(self,*args):return [('empty-title',)]
    class Search:
        def search(self,*args,**kwargs):
            return [] if kwargs.get('doc_ids') else [RetrievedChunk(content='Verified substantive source',metadata={'doc_id':'substantive'})]
    monkeypatch.setattr(retriever,'get_legal_docs',lambda:Repo())
    monkeypatch.setattr(retriever,'get_legal_search',lambda:Search())
    monkeypatch.setattr(retriever,'get_legal_chunks',lambda:None)
    assert retriever.retrieve_general_legal('meaningful query',['Luật Có tên nhưng thiếu nội dung'],'2026-01-15')[0].metadata['doc_id']=='substantive'
