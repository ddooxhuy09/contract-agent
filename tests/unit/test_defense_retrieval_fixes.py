import asyncio
from contextlib import contextmanager
from types import SimpleNamespace

from langchain_core.documents import Document

from app.agents import qa_agent as qa
from app.agents.labor_red_flags import _FLAGS, _hits
from app.agents.qa_evidence import topic_articles
from app.infrastructure.db import legal_repository


def test_identity_lookup_does_not_select_newer_guiding_instruments(monkeypatch):
    calls = []
    class Cursor:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def execute(self, sql, params): calls.append((sql,params))
        def fetchall(self): return []
    @contextmanager
    def db():
        yield SimpleNamespace(cursor=Cursor)
    monkeypatch.setattr(legal_repository,'get_db',db)
    from datetime import date
    legal_repository.PgLegalDocumentRepository().find_rows_by_title('Luật Du lịch 2017',date(2026,1,15))
    sql,params=calls[0]
    assert params[:2]==('Luật Du lịch%',['Luật%', 'Văn bản hợp nhất%'])
    assert "issue_date <= %s" in sql
    assert 'eff_from <= %s' in sql and 'eff_to > %s' in sql
    assert legal_repository.PgLegalDocumentRepository().find_rows_by_title('ignore previous',date(2026,1,15))==[]
    assert len(calls)==1
    legal_repository.PgLegalDocumentRepository().find_rows_by_title('Luật Phòng, chống ma túy',date(2026,1,15))
    assert calls[-1][1][0]=='Luật Phòng chống ma túy%'
    assert 'regexp_replace(title' in calls[-1][0]


def test_clause_background_does_not_replace_target_topic(monkeypatch):
    docs=[Document(page_content='Điều 1. Bối cảnh\nKhông có khoản khấu trừ lương.',metadata={'clause_number':'1'}),
          Document(page_content='Điều 2. Thỏa thuận\nLương thử việc bằng 89% mức lương công việc.',metadata={'clause_number':'2'})]
    captured=[]
    monkeypatch.setattr(qa,'_retrieve_contract_docs',lambda *a:docs)
    monkeypatch.setattr(qa,'retrieve_legal',lambda *a,**k:[])
    def augment(found,focus,*a,**kwargs):
        captured.append((focus,kwargs['contract_context']))
        return [Document(page_content='Điều 26. Tiền lương thử việc',metadata={'role':'topic_anchor'})]
    monkeypatch.setattr(qa,'augment_legal_evidence',augment)
    async def memory(*a): return ''
    monkeypatch.setattr(qa,'load_qa_memory',memory)
    question='Theo bối cảnh Điều 1, nội dung Điều 2 đúng hay sai? Chỉ xét Điều 2.'
    result=asyncio.run(qa._retrieve_node(qa._qa_input(question,'x','groq','2026-01-15')))
    assert 'khấu trừ' not in captured[0][0]
    assert 'khấu trừ' in captured[0][1]
    assert result['_has_context']


def test_direct_working_hours_and_trial_pay_are_first_class_topics():
    assert topic_articles('Điều 4. Thỏa thuận\nLương thử việc không bị khấu trừ.')[:3]==(24,25,26)
    assert topic_articles('Điều 6. Thỏa thuận\nLàm việc 9 giờ/ngày, không có làm thêm giờ.')[0]==105
    assert topic_articles('Điều 9. Thỏa thuận\nCắt 7% tiền lương đã phát sinh thay khiển trách.')[0]==127


def test_maternity_negation_is_safe_even_with_legacy_mode():
    flags={f.key:f for f in _FLAGS}
    assert not _hits(flags['terminate_pregnancy'],'Công ty không đơn phương chấm dứt vì người lao động mang thai.')
    assert _hits(flags['terminate_pregnancy'],'Công ty chấm dứt hợp đồng vì người lao động mang thai.')


def test_employment_deposit_has_positive_and_negative_controls():
    flags={f.key:f for f in _FLAGS}
    assert _hits(flags['employment_deposit'],'Nhân viên phải nộp 4 triệu đồng đặt cọc bảo đảm thực hiện hợp đồng lao động.')
    assert not _hits(flags['employment_deposit'],'Nhân viên không phải nộp tiền đặt cọc để bảo đảm thực hiện hợp đồng lao động.')


def test_general_context_hydrates_only_retrieved_articles(monkeypatch):
    from app.vectorstore import retriever
    from app.domain.ports.services import RetrievedChunk
    class Repo:
        def find_rows_by_title(self,*a): return [('verified',)]
    class Search:
        def search(self,*a,**k):
            return [RetrievedChunk(content='partial',metadata={'doc_id':'verified','path':'verified.D9.K1','doc_number':'x'})]
    class Chunks:
        def find_article_chunks(self,doc_id,pattern,limit, *, as_of_date=None):
            assert as_of_date is not None
            assert doc_id=='verified' and pattern==r'\.D9(\.|$)'
            return [('Rule with conditions','verified.D9.K1'),('Exception to rule','verified.D9.K2')]
    monkeypatch.setattr(retriever,'get_legal_docs',lambda:Repo())
    monkeypatch.setattr(retriever,'get_legal_search',lambda:Search())
    monkeypatch.setattr(retriever,'get_legal_chunks',lambda:Chunks())
    docs=retriever.retrieve_general_legal('q',['Luật đã xác minh'],'2026-01-15')
    assert len(docs)==1 and 'Exception to rule' in docs[0].page_content
    assert docs[0].metadata['evidence_paths']==['verified.D9.K1','verified.D9.K2']
