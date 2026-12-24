import asyncio
import copy
import json
import logging
import threading

import pytest
from langchain_core.documents import Document

from app.agents import qa_agent as qa
from app.core.logging import diagnostic_stage
from app.domain.revisions import revision_scope, selected_revision


def test_source_io_does_not_block_memory_or_mix_concurrent_versions(monkeypatch, caplog):
    caplog.set_level(logging.INFO, logger='contractlens')

    async def scenario():
        loop = asyncio.get_running_loop()
        loop_thread = threading.get_ident()
        versions = ['version-a', 'version-b']
        contract_started = {v: asyncio.Event() for v in versions}
        memory_started = {v: threading.Event() for v in versions}
        legal_started = {v: asyncio.Event() for v in versions}
        memory_ids = {f'chat-{v}:{v}': v for v in versions}
        calls = []

        def worker_context():
            assert threading.get_ident() != loop_thread
            version = selected_revision('c')
            assert version in versions
            return version

        def contract(query, contract_id):
            version = worker_context()
            assert contract_id == 'c'
            loop.call_soon_threadsafe(contract_started[version].set)
            assert memory_started[version].wait(3), 'Synchronous contract IO blocked the event loop'
            calls.append(('contract', version))
            return [Document(page_content=f'Nguyên văn riêng {version}.',
                             metadata={'clause_number': '2', 'score': 0.9})]

        async def memory(memory_id):
            version = memory_ids[memory_id]
            assert selected_revision('c') == version
            await contract_started[version].wait()
            memory_started[version].set()
            # The planner/legal workflow must proceed without waiting for memory.
            await legal_started[version].wait()
            calls.append(('memory', version))
            return f'Ký ức riêng {version}.'

        def plan(question, provider, docs, reference):
            version = worker_context()
            assert docs[0].page_content == f'Nguyên văn riêng {version}.'
            calls.append(('plan', version))
            return {'query': question, 'relevant_contract_clauses': ['2']}

        def legal(*args, **kwargs):
            version = worker_context()
            calls.append(('legal', version))
            loop.call_soon_threadsafe(legal_started[version].set)
            text = f'Nguồn đầy đủ và ngoại lệ riêng {version}.'
            return [Document(page_content=text, metadata={
                'path': f'fixture.{version}.D1.K1', 'article': 1, 'role': 'topic_anchor',
                'evidence_chunks': [(text, f'fixture.{version}.D1.K1')],
            })]

        def augment(docs, *args, **kwargs):
            version = worker_context()
            assert version in docs[0].page_content
            calls.append(('augment', version))
            return docs

        monkeypatch.setattr(qa, '_retrieve_contract_docs', contract)
        monkeypatch.setattr(qa, 'load_qa_memory', memory)
        monkeypatch.setattr(qa, 'is_qa_followup', lambda question: True)
        monkeypatch.setattr(qa, '_general_legal_query', plan)
        monkeypatch.setattr(qa, 'retrieve_legal', legal)
        monkeypatch.setattr(qa, 'complete_legal_articles', lambda docs, as_of: docs)
        monkeypatch.setattr(qa, 'augment_legal_evidence', augment)
        monkeypatch.setattr(qa, 'augment_insurance_evidence', lambda docs, *args: docs)

        async def turn(version):
            state = qa._qa_input('Điều 2 thì sao?', 'c', 'configured', context={
                'thread_id': f'chat-{version}', 'version_id': version,
            })
            original = copy.deepcopy(state)
            with revision_scope('c', version), diagnostic_stage('qa.request', version_id=version):
                result = await qa._retrieve_node(state)
            assert state == original
            assert result['_has_context'] is True
            assert result['_long_term_memory'] == f'Ký ức riêng {version}.'
            assert version in result['_contract_context'] and version in result['_legal_context']
            assert result['_valid_clause_numbers'] == ['2']
            assert result['_legal_provisions']['L1.1']['text'] == f'Nguồn đầy đủ và ngoại lệ riêng {version}.'

        await asyncio.wait_for(asyncio.gather(*(turn(v) for v in versions)), 5)
        for version in versions:
            assert [phase for phase, v in calls if v == version and phase != 'memory'] == [
                'contract', 'plan', 'legal', 'augment']

    asyncio.run(scenario())
    events = [json.loads(record.getMessage()[5:]) for record in caplog.records
              if record.getMessage().startswith('DIAG ')]
    traces = {v: {e['trace_id'] for e in events if e.get('version_id') == v}
              for v in ['version-a', 'version-b']}
    assert len(traces['version-a']) == len(traces['version-b']) == 1
    assert traces['version-a'].isdisjoint(traces['version-b'])


@pytest.mark.parametrize('failure', ['source_error', 'cancel'])
def test_retrieve_drains_parallel_jobs_and_preserves_original_error(monkeypatch, failure):
    async def scenario():
        source_started, memory_started = asyncio.Event(), asyncio.Event()
        source_closed, memory_closed = asyncio.Event(), asyncio.Event()
        original_error = RuntimeError('synthetic source failure')

        async def sources(state):
            source_started.set()
            try:
                await memory_started.wait()
                if failure == 'source_error':
                    raise original_error
                await asyncio.Event().wait()
            finally:
                source_closed.set()

        async def memory(memory_id):
            memory_started.set()
            try:
                await asyncio.Event().wait()
            finally:
                memory_closed.set()

        monkeypatch.setattr(qa, '_retrieve_sources', sources)
        monkeypatch.setattr(qa, 'load_qa_memory', memory)
        monkeypatch.setattr(qa, 'is_qa_followup', lambda question: True)
        state = qa._qa_input('Điều 2 thì sao?', 'c', 'configured')
        task = asyncio.create_task(qa._retrieve_node(state))
        await source_started.wait()
        await memory_started.wait()
        if failure == 'cancel':
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        else:
            with pytest.raises(RuntimeError) as caught:
                await task
            assert caught.value is original_error
        assert source_closed.is_set() and memory_closed.is_set()

    asyncio.run(scenario())
