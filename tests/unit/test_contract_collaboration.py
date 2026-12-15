"""Behavior checks for reviewed edits, version boundaries and retry safety."""

import asyncio
from copy import deepcopy
from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from app.application.use_cases.collaboration import (
    ContractCollaboration,
    apply_changes,
    prepare_change,
)
from app.domain.errors import ConflictError, NotFoundError, ValidationError
from app.domain.revisions import identify_report, revision_scope, selected_revision
from app.agents.qa_agent import _revision_messages, _memory_id, _linked_legal_citations

TEXT = "Điều 1. Lương\nTrả lương đúng hạn.\n\nĐiều 2. Nghỉ phép\nTheo luật.\n\nĐẠI DIỆN BÊN A\nKý tên"


def test_replace_and_insert_preserve_other_articles_and_signature():
    replace = prepare_change(
        TEXT,
        dict(
            kind="replace",
            clause_number="1",
            revised_text="Điều 1. Lương\nTrả lương ngày 5.",
        ),
    )
    insert = prepare_change(
        TEXT,
        dict(
            kind="insert",
            clause_number="3",
            after_clause="2",
            revised_text="Điều 3. Bảo hiểm\nTheo pháp luật.",
        ),
    )
    text = apply_changes(TEXT, [replace, insert])
    assert "Trả lương đúng hạn." not in text
    assert text.index("Điều 2.") < text.index("Điều 3.") < text.index("ĐẠI DIỆN BÊN A")
    assert text.endswith("Ký tên")


@pytest.mark.parametrize(
    "raw",
    [
        dict(kind="delete", clause_number="1", revised_text="Điều 1. Mới"),
        dict(kind="replace", clause_number="1", revised_text="Điều 2. Sai số"),
        dict(kind="replace", clause_number="1", revised_text="Điều 1. A\nĐiều 2. B"),
        dict(
            kind="insert",
            clause_number="2",
            after_clause="1",
            revised_text="Điều 2. Trùng",
        ),
        dict(
            kind="insert",
            clause_number="3",
            after_clause="9",
            revised_text="Điều 3. Mới",
        ),
    ],
)
def test_ambiguous_or_unsupported_edits_are_rejected(raw):
    with pytest.raises(ValidationError):
        prepare_change(TEXT, raw)


def test_overlap_and_changed_original_are_rejected():
    change = prepare_change(
        TEXT, dict(kind="replace", clause_number="1", revised_text="Điều 1. Mới")
    )
    with pytest.raises(ValidationError):
        apply_changes(TEXT, [change, change])
    with pytest.raises(ConflictError):
        apply_changes(TEXT.replace("đúng hạn", "hàng tháng"), [change])
    with pytest.raises(ValidationError):
        prepare_change(TEXT + "\nĐiều 1. Trùng", change)


def test_revision_scope_isolated_between_tasks_and_worker_threads():
    async def read(version):
        with revision_scope("c", version):
            await asyncio.sleep(0)
            assert selected_revision("other") is None
            return await asyncio.to_thread(selected_revision, "c")

    async def run():
        return await asyncio.gather(read("old"), read("new"))

    assert asyncio.run(run()) == ["old", "new"]
    assert selected_revision("c") is None


def test_old_messages_and_memory_do_not_become_new_version_evidence():
    old = [
        HumanMessage("old", additional_kwargs={"version_id": "v1"}),
        AIMessage("old conclusion", additional_kwargs={"version_id": "v1"}),
    ]
    current = HumanMessage("new", additional_kwargs={"version_id": "v2"})
    state = dict(
        contract_id="c",
        messages=[*old, current],
        collaboration=dict(thread_id="chat-a", version_id="v2"),
    )
    assert _revision_messages(state) == [current]
    assert _memory_id(state) == "chat-a:v2"
    state["collaboration"]["thread_id"] = "chat-b"
    assert _memory_id(state) == "chat-b:v2"


def test_report_item_identity_stays_stable_after_sorting_and_is_version_bound():
    risks = [dict(clause_ref="Điều 1", issue="x"), dict(clause_ref="Điều 2", issue="y")]
    _, first = identify_report({}, deepcopy(risks), "v1", "r1")
    _, second = identify_report({}, list(reversed(deepcopy(risks))), "v1", "r1")
    assert first[0]["item_id"] == second[1]["item_id"]
    _, newer = identify_report({}, deepcopy(risks), "v1", "r2")
    assert newer[0]["item_id"] != first[0]["item_id"]


def test_graph_only_receives_verified_sources_not_every_retrieved_chunk():
    sources = [
        dict(
            path="law.a1",
            article="1",
            doc_number="X",
            quote="one",
            deep_link="https://example.org/1",
        ),
        dict(
            path="law.a2",
            article="2",
            doc_number="X",
            quote="two",
            deep_link="https://example.org/2",
        ),
    ]
    verified = []
    _linked_legal_citations("Điều 2 [L2]", sources, [], verified)
    assert [s["path"] for s in verified] == ["law.a2"]


class Store:
    def __init__(self):
        self.head = "v1"
        self.operation = None
        self.busy = False
        self.published = []
        self.staged = []
        self.proposals = {
            "p": dict(
                **prepare_change(
                    TEXT,
                    dict(
                        kind="replace",
                        clause_number="1",
                        revised_text="Điều 1. Lương mới",
                    ),
                ),
                proposal_id="p",
                conversation_id="chat",
                version_id="v1",
                reviewed=True,
            )
        }

    def current(self, c):
        return dict(version_id=self.head)

    def conversation(self, c, cid):
        if cid != "chat":
            raise NotFoundError("foreign")
        return dict(conversation_id=cid, thread_id="t", perspective="neutral")

    def version(self, c, v):
        return dict(version_id=v, full_text=TEXT)

    def proposal(self, c, p):
        return self.proposals[p]

    def begin_application(self, c, op, fp):
        if self.operation and self.operation[0] != fp:
            raise ConflictError("different")
        if self.operation and self.operation[1]:
            return self.operation[1]
        self.operation = (fp, None)

    def claim_conversation(self, c, busy, token=None):
        self.busy = busy
        return "claim" if busy else None

    def stage(self, *args):
        self.staged.append(args)

    def fail_application(self, op, attempt_id=None):
        pass

    def publish(self, c, v, parent, analysis, risks, cid, pids, op, attempt_id=None):
        if self.head != parent:
            raise ConflictError("stale")
        self.head = v
        result = dict(version_id=v, analysis=analysis, risks=risks)
        self.published.append(result)
        self.operation = (self.operation[0], result)
        return result


def service(store=None, pipeline=None):
    store = store or Store()
    contracts = SimpleNamespace(
        get_owned=lambda c, u: SimpleNamespace(analysis={}) if u == "owner" else None
    )

    async def run(text, c, p):
        assert selected_revision(c) == store.staged[-1][1]
        return dict(clauses=[{"clause_number": "1"}]), []

    return ContractCollaboration(
        contracts,
        store,
        None,
        pipeline or SimpleNamespace(run=run),
        SimpleNamespace(embed_documents=lambda texts: [[0.0] * 1024 for _ in texts]),
    )


@pytest.mark.parametrize('terminal', ['done', 'error'])
def test_stream_finishes_graph_and_releases_lock_before_publishing_terminal(terminal):
    store = Store()
    store.touch = lambda *args: None
    svc = service(store)
    finished = []

    async def stream(*args, **kwargs):
        yield 'event: step\ndata: {"node":"generate"}\n\n'
        if terminal == 'done':
            yield 'event: done\ndata: {"answer":"Đã kiểm chứng","proposals":[]}\n\n'
        else:
            yield 'event: error\ndata: {"message":"Chưa kiểm chứng được","recoverable":true}\n\n'
        finished.append(True)

    svc.qa = SimpleNamespace(stream=stream)

    async def run():
        context = await svc.prepare_stream('c', 'owner', conversation_id='chat', version_id='v1')
        events = []
        async for frame in svc.stream('c', context, 'Q', 'standard'):
            event = frame.splitlines()[0]
            events.append(event)
            if event == 'event: step':
                assert store.busy
            else:
                assert finished == [True]
                assert not store.busy
        assert events == ['event: step', 'event: ' + terminal]

    asyncio.run(run())


def test_error_after_pipeline_done_cannot_publish_success_then_error():
    store = Store()
    store.touch = lambda *args: None
    svc = service(store)

    async def stream(*args, **kwargs):
        yield 'event: done\ndata: {"answer":"Đã kiểm chứng","proposals":[]}\n\n'
        raise RuntimeError('PRIVATE_DRIVER_ERROR')

    svc.qa = SimpleNamespace(stream=stream)

    async def run():
        context = await svc.prepare_stream('c', 'owner', conversation_id='chat', version_id='v1')
        frames = [frame async for frame in svc.stream('c', context, 'Q', 'standard')]
        assert len(frames) == 1 and frames[0].startswith('event: error\n')
        assert 'PRIVATE_DRIVER_ERROR' not in frames[0]
        assert not store.busy

    asyncio.run(run())


def test_stream_disconnect_releases_conversation_without_a_terminal_answer():
    store = Store()
    svc = service(store)

    async def stream(*args, **kwargs):
        yield 'event: step\ndata: {"node":"retrieve"}\n\n'
        pytest.fail('Disconnected stream must not continue generation')

    svc.qa = SimpleNamespace(stream=stream)

    async def run():
        context = await svc.prepare_stream('c', 'owner', conversation_id='chat', version_id='v1')
        frames = svc.stream('c', context, 'Q', 'standard')
        assert (await anext(frames)).startswith('event: step\n') and store.busy
        await frames.aclose()
        assert not store.busy

    asyncio.run(run())


def test_unlock_failure_never_publishes_done_or_driver_details():
    store = Store()
    store.touch = lambda *args: None
    claim = store.claim_conversation

    def lock(conversation_id, busy, token=None):
        if not busy:
            raise RuntimeError('PRIVATE_UNLOCK_ERROR')
        return claim(conversation_id, busy, token)

    store.claim_conversation = lock
    svc = service(store)

    async def stream(*args, **kwargs):
        yield 'event: done\ndata: {"answer":"Đã kiểm chứng","proposals":[]}\n\n'

    svc.qa = SimpleNamespace(stream=stream)

    async def run():
        context = await svc.prepare_stream('c', 'owner', conversation_id='chat', version_id='v1')
        frames = [frame async for frame in svc.stream('c', context, 'Q', 'standard')]
        assert len(frames) == 1 and frames[0].startswith('event: error\n')
        assert 'PRIVATE_UNLOCK_ERROR' not in frames[0]

    asyncio.run(run())


def test_apply_is_atomic_and_retry_returns_same_result(monkeypatch):
    from langchain_core.documents import Document

    monkeypatch.setattr(
        "app.application.use_cases.collaboration.chunk_by_clause",
        lambda text, c: [Document(page_content=text, metadata={"clause_number": "1"})],
    )
    uc = service()
    first = asyncio.run(uc.apply("c", "owner", "chat", "v1", ["p"], "op", "fake"))
    second = asyncio.run(uc.apply("c", "owner", "chat", "v1", ["p"], "op", "fake"))
    assert first == second and len(uc.store.published) == 1 and not uc.store.busy


def test_failed_analysis_keeps_current_version_and_releases_conversation(monkeypatch):
    monkeypatch.setattr(
        "app.application.use_cases.collaboration.chunk_by_clause", lambda *a: []
    )

    async def fail(*args):
        raise RuntimeError("model unavailable")

    uc = service(pipeline=SimpleNamespace(run=fail))
    with pytest.raises(RuntimeError):
        asyncio.run(uc.apply("c", "owner", "chat", "v1", ["p"], "op", "fake"))
    assert uc.store.head == "v1" and not uc.store.published and not uc.store.busy


def test_stale_or_unreviewed_proposals_and_foreign_user_cannot_apply():
    uc = service()
    uc.store.head = "v2"
    with pytest.raises(ConflictError):
        asyncio.run(uc.apply("c", "owner", "chat", "v1", ["p"], "op", "fake"))
    assert not uc.store.staged
    uc = service()
    uc.store.proposals["p"]["reviewed"] = False
    with pytest.raises(ConflictError):
        asyncio.run(uc.apply("c", "owner", "chat", "v1", ["p"], "op", "fake"))
    with pytest.raises(NotFoundError):
        asyncio.run(uc.apply("c", "stranger", "chat", "v1", ["p"], "op", "fake"))


def test_edited_or_old_proposal_is_reviewed_against_current_text():
    uc = service()
    uc.store.proposals['p']['version_id'] = 'old-version'
    uc.store.save_proposal = lambda p: p
    captured = {}
    async def answer(contract_id, question, provider, context=None):
        captured.update(question=question,context=context)
        return dict(answer='Vẫn cần xác nhận ngày trả lương.',legal_sources=[{'path':'law.a1'}],needs_clarification=False)
    uc.qa = SimpleNamespace(answer=answer)
    result=asyncio.run(uc.review('c','owner','chat',[{'proposal_id':'p','revised_text':'Điều 1. Câu chữ người dùng đã sửa'}],'fake'))
    assert 'Câu chữ người dùng đã sửa' in captured['question']
    assert captured['context']['version_id']=='v1'
    assert captured['context']['thread_id'].startswith('review:')
    proposal=result['proposals'][0]
    assert proposal['reviewed'] and proposal['version_id']=='v1'
    assert proposal['source_proposal_id']=='p'
    assert proposal['original_text'].startswith('Điều 1. Lương')


def test_missing_evidence_cannot_make_an_edit_ready_for_application():
    uc=service()
    saved=[]
    uc.store.save_proposal=lambda p:saved.append(p)
    async def answer(*args,**kwargs):return dict(answer='Chưa có nguồn',legal_sources=[])
    uc.qa=SimpleNamespace(answer=answer)
    with pytest.raises(ValidationError):
        asyncio.run(uc.review('c','owner','chat',[{'proposal_id':'p','revised_text':'Điều 1. Mới'}],'fake'))
    assert not saved


def test_another_version_published_during_analysis_is_not_overwritten(monkeypatch):
    from langchain_core.documents import Document
    monkeypatch.setattr('app.application.use_cases.collaboration.chunk_by_clause',lambda text,c:[Document(page_content=text,metadata={'clause_number':'1'})])
    store=Store()
    async def run(*args):
        store.head='other-version'
        return dict(clauses=[{'clause_number':'1'}]),[]
    uc=service(store=store,pipeline=SimpleNamespace(run=run))
    with pytest.raises(ConflictError):asyncio.run(uc.apply('c','owner','chat','v1',['p'],'op','fake'))
    assert store.head=='other-version' and not store.published and not store.busy


def test_grouped_and_list_citations_resolve_to_verified_links():
    evidence=[dict(path='law.D102',article=102,doc_number='X',quote='Wage deductions',deep_link='https://example.org/102'),dict(path='law.D129',article=129,doc_number='X',quote='Compensation',deep_link='https://example.org/129')]
    verified=[]
    answer=_linked_legal_citations('Điều 102 và Điều 129 (L1, L2)\n- **L2**: Điều 129.',evidence,[],verified)
    assert '(L1, L2)' not in answer and '**L2**' not in answer
    assert 'https://example.org/129' in answer
    assert [s['article'] for s in verified]==[102,129]


def test_history_has_one_transition_per_version_not_per_analysis():
    uc = service()
    uc.store.versions = lambda c: [
        dict(report_id='r3', version_id='v2', created_at='3', reason='applied', conversation_id='chat'),
        dict(report_id='r2', version_id='v2', created_at='2', reason='applied', conversation_id='chat'),
        dict(report_id='r1', version_id='v1', created_at='1', reason='upload', conversation_id=None),
    ]

    async def history(*args, **kwargs):
        return []

    uc.qa = SimpleNamespace(history=history)
    result = asyncio.run(uc.history('c', 'owner', 'chat'))
    assert [r['report_id'] for r in result['transitions']] == ['r2']
    assert [r['version_id'] for r in result['transitions']] == ['v2']
