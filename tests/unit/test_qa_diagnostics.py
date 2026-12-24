import asyncio
import json

import httpx
import pytest
from langchain_core.documents import Document
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import MemorySaver

from app.agents import llm_client
from app.agents import qa_agent as qa
from app.core.logging import diagnostic_event, diagnostic_stage, error_metadata


_grounding_feedback = qa._grounding_feedback


def _events(caplog):
    return [json.loads(record.message[5:]) for record in caplog.records if record.message.startswith('DIAG ')]


@pytest.fixture
def isolated_qa(monkeypatch):
    monkeypatch.setattr(qa, '_compiled_graph', None)
    monkeypatch.setattr(qa, 'get_checkpointer', lambda: MemorySaver())
    monkeypatch.setattr(qa, '_retrieve_contract_docs', lambda *a: [
        Document(page_content='PRIVATE_CONTRACT_TEXT', metadata={'clause_number': '2', 'score': .95}),
    ])
    monkeypatch.setattr(qa, 'retrieve_legal', lambda *a, **kw: [])
    monkeypatch.setattr(qa, 'augment_legal_evidence', lambda docs, *a, **kw: docs)

    async def no_memory(*args):
        return ''

    monkeypatch.setattr(qa, 'load_qa_memory', no_memory)
    monkeypatch.setattr(qa, 'save_qa_memory', no_memory)


@pytest.mark.parametrize('streaming', [False, True])
@pytest.mark.parametrize('citations,code', [([], 'contract_citations_missing'), (['99'], 'contract_citations_unverifiable'), (['2'], None)])
def test_locates_missing_contract_citations_without_changing_answer(monkeypatch, caplog, isolated_qa, streaming, citations, code):
    caplog.set_level('INFO', logger='contractlens')

    class Model:
        async def ainvoke(self, messages):
            return AIMessage(content=json.dumps({
                'answer': 'Nguyên văn Điều 2: PRIVATE_ANSWER_TEXT.',
                'cited_clauses': citations, 'proposals': [],
            }))

    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **kw: Model())

    async def run():
        context = {'thread_id': 'diag-thread', 'version_id': 'diag-version'}
        if streaming:
            frames = [frame async for frame in qa.stream_answer_events('Đọc nguyên văn Điều 2.', 'diag-contract', context=context)]
            assert frames[-1].startswith('event: done\n')
            result = json.loads(frames[-1].split('data: ', 1)[1])
        else:
            result = (await qa.answer_question('Đọc nguyên văn Điều 2.', 'diag-contract', context=context)).model_dump()
        assert result['source_clauses'] == (['2'] if citations == ['2'] else [])
        assert result['answer'] == 'Nguyên văn Điều 2: PRIVATE_ANSWER_TEXT.'

    asyncio.run(run())
    events = _events(caplog)
    assert len({event['trace_id'] for event in events}) == 1
    assert all(event['contract_id'] == 'diag-contract' and event['thread_id'] == 'diag-thread' for event in events)
    assert {'qa.request', 'qa.retrieve', 'qa.generate', 'llm.invoke', 'qa.remember'} <= {event['stage'] for event in events}
    citations_event = next(event for event in events if event['event'] == 'contract_citations')
    assert citations_event['retrieved_count'] == 1
    assert citations_event['verified_count'] == (1 if citations == ['2'] else 0)
    assert bool(citations_event['missing_clauses']) is bool(code)
    if code:
        assert code in {event.get('error_code') for event in events}
    assert 'PRIVATE_CONTRACT_TEXT' not in caplog.text
    assert 'PRIVATE_ANSWER_TEXT' not in caplog.text


@pytest.mark.parametrize('raw,code', [
    ('not json', 'checker_invalid_json'),
    ('{"type":"json_object"}', 'checker_schema_invalid'),
    ('{"in_scope":false}', 'checker_out_of_scope'),
    ('{"in_scope":true,"supported":false,"issues":["PRIVATE_FEEDBACK"]}', 'checker_unsupported'),
    ('{"in_scope":true,"supported":true,"issues":[],"legal_claims":[]}', None),
])
def test_checker_reports_specific_rejection_without_feedback_text(monkeypatch, caplog, raw, code):
    caplog.set_level('INFO', logger='contractlens')

    async def invoke(*args, **kwargs):
        return raw

    monkeypatch.setattr(qa, 'ainvoke_masked', invoke)
    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **kw: object())
    state = qa._qa_input('PRIVATE_QUESTION', 'diag-contract', 'standard')
    with diagnostic_stage('qa.request', contract_id='diag-contract'):
        feedback = asyncio.run(_grounding_feedback({'answer': 'Thông tin tham khảo.'}, state))
    assert bool(feedback) is bool(code)
    if code:
        assert code in {event.get('error_code') for event in _events(caplog)}
    assert 'PRIVATE_FEEDBACK' not in caplog.text and 'PRIVATE_QUESTION' not in caplog.text


def test_checker_timeout_is_distinct_from_unsupported_answer(monkeypatch, caplog):
    caplog.set_level('INFO', logger='contractlens')

    async def invoke(*args, **kwargs):
        raise httpx.ReadTimeout('PRIVATE_PROVIDER_BODY')

    monkeypatch.setattr(qa, 'ainvoke_masked', invoke)
    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **kw: object())
    state = qa._qa_input('PRIVATE_QUESTION', 'diag-contract', 'standard')
    assert asyncio.run(_grounding_feedback({'answer': 'Thông tin.'}, state))
    unavailable = next(event for event in _events(caplog) if event['event'] == 'checker_unavailable')
    assert unavailable['error_code'] == 'timeout'
    assert 'PRIVATE_PROVIDER_BODY' not in caplog.text


@pytest.mark.parametrize('in_scope,uncovered', [(False, False), (True, True)])
def test_repair_gets_specific_checker_issue_without_weakening_rejection(coverage_partition, monkeypatch, caplog, in_scope, uncovered, checker_review):
    caplog.set_level('INFO', logger='contractlens')
    issue = 'PRIVATE_ISSUE: bỏ thông tin hai bên và chuyển sang thủ tục không được hỏi.'

    async def invoke(*args, **kwargs):
        return json.dumps(checker_review({'contract_facts_supported': True, 'in_scope': in_scope, 'supported': False, 'issues': [issue],
                           'provision_checks': coverage_partition([{'provision_id': 'L1.1', 'relevant': True, 'covered': not uncovered}])}, args[-1]))

    monkeypatch.setattr(qa, 'ainvoke_masked', invoke)
    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **kw: object())
    state = {**qa._qa_input('Liệt kê các nội dung cần có.', 'diag-contract', 'standard'),
             '_legal_provisions': {'L1.1': {'source_id': 'L1', 'text': 'PRIVATE_SOURCE'}}}
    feedback = asyncio.run(_grounding_feedback({'answer': 'Nháp [L1].'}, state))
    assert issue in feedback
    assert 'PRIVATE_ISSUE' not in caplog.text
    expected = 'checker_out_of_scope' if not in_scope else 'checker_relevant_provision_uncovered'
    assert expected in {event.get('error_code') for event in _events(caplog)}


@pytest.mark.parametrize('reviews,code', [
    ([], 'checker_coverage_schema'),
    ([{'provision_id': 'L1.1', 'relevant': True, 'covered': False}], 'checker_relevant_provision_uncovered'),
    ([{'provision_id': 'L1.1', 'relevant': True, 'covered': None}], 'checker_coverage_schema'),
])
def test_checker_positive_verdict_still_reports_missing_coverage(coverage_partition, monkeypatch, caplog, reviews, code, checker_review):
    caplog.set_level('INFO', logger='contractlens')

    async def invoke(*args, **kwargs):
        return json.dumps(checker_review({'contract_facts_supported': True, 'in_scope': True, 'supported': True, 'issues': [],
                           'legal_claims': [], 'provision_checks': coverage_partition(reviews)}, args[-1]))

    monkeypatch.setattr(qa, 'ainvoke_masked', invoke)
    monkeypatch.setattr(qa, 'get_chat_model', lambda *a, **kw: object())
    state = {**qa._qa_input('PRIVATE_QUESTION', 'diag-contract', 'standard'),
             '_legal_provisions': {'L1.1': {'source_id': 'L1', 'text': 'PRIVATE_SOURCE_TEXT'}}}
    assert asyncio.run(_grounding_feedback({'answer': 'Thông tin.', 'cited_legal_sources': ['L1']}, state))
    assert code in {event.get('error_code') for event in _events(caplog)}
    assert 'PRIVATE_SOURCE_TEXT' not in caplog.text


def test_truncated_model_output_has_metadata_only(caplog):
    caplog.set_level('INFO', logger='contractlens')

    class Model:
        async def ainvoke(self, messages):
            return AIMessage(content='PRIVATE_RAW_JSON', response_metadata={'finish_reason': 'length'})

    with diagnostic_stage('qa.generate'):
        assert asyncio.run(llm_client.ainvoke_masked(Model(), [AIMessage(content='PRIVATE_PROMPT')])) == 'PRIVATE_RAW_JSON'
    event = next(event for event in _events(caplog) if event['event'] == 'llm_response')
    assert event['error_code'] == 'model_output_truncated'
    assert event['parent_stage'] == 'qa.generate'
    assert 'PRIVATE_RAW_JSON' not in caplog.text and 'PRIVATE_PROMPT' not in caplog.text


def test_model_token_diagnostics_do_not_log_reasoning_or_extra_usage_fields(caplog):
    caplog.set_level('INFO', logger='contractlens')

    class Model:
        async def ainvoke(self, messages):
            return AIMessage(content='PRIVATE_ANSWER', response_metadata={
                'reasoning_chars': 900, 'reasoning_content': 'PRIVATE_REASONING',
                'token_usage': {'prompt_tokens': 500, 'completion_tokens': 300,
                                'prompt_cache_hit_tokens': 400, 'secret': 'PRIVATE_USAGE',
                                'completion_tokens_details': {'reasoning_tokens': 250}},
            }, usage_metadata={'input_tokens': 500, 'output_tokens': 300, 'total_tokens': 800})

    asyncio.run(llm_client.ainvoke_masked(Model(), [AIMessage(content='PRIVATE_PROMPT')]))
    event = next(event for event in _events(caplog) if event['event'] == 'llm_response')
    assert {key: event[key] for key in ('input_tokens', 'output_tokens', 'reasoning_tokens', 'cache_hit_tokens', 'reasoning_chars')} == {
        'input_tokens': 500, 'output_tokens': 300, 'reasoning_tokens': 250, 'cache_hit_tokens': 400, 'reasoning_chars': 900}
    assert not any(value in caplog.text for value in ('PRIVATE_ANSWER', 'PRIVATE_PROMPT', 'PRIVATE_REASONING', 'PRIVATE_USAGE'))


@pytest.mark.parametrize('usage', [None, [], {'completion_tokens_details': 'unknown'}])
def test_optional_usage_metadata_cannot_break_a_completed_response(usage):
    class Model:
        async def ainvoke(self, messages):
            return AIMessage(content='ok', response_metadata={'token_usage': usage})

    assert asyncio.run(llm_client.ainvoke_masked(Model(), [AIMessage(content='test')])) == 'ok'


def test_concurrent_traces_and_thread_context_do_not_leak(caplog):
    caplog.set_level('INFO', logger='contractlens')

    async def request(contract_id):
        with diagnostic_stage('qa.request', contract_id=contract_id):
            await asyncio.sleep(0)
            await asyncio.to_thread(diagnostic_event, 'thread_probe')

    async def run():
        await asyncio.gather(request('one'), request('two'))

    asyncio.run(run())
    diagnostic_event('after_request')
    probes = [event for event in _events(caplog) if event['event'] == 'thread_probe']
    assert {event['contract_id'] for event in probes} == {'one', 'two'}
    assert len({event['trace_id'] for event in probes}) == 2
    assert 'trace_id' not in _events(caplog)[-1]


def test_stage_failure_logs_location_without_exception_text_and_cleans_context(caplog):
    caplog.set_level('INFO', logger='contractlens')
    error = RuntimeError('PRIVATE_SQL_AND_CREDENTIAL')
    with pytest.raises(RuntimeError) as raised:
        with diagnostic_stage('qa.retrieve.legal'):
            raise error
    assert raised.value is error
    failed = next(event for event in _events(caplog) if event['status'] == 'failed')
    assert failed['stage'] == 'qa.retrieve.legal'
    assert failed['error_type'] == 'RuntimeError'
    assert failed['error_file'] == 'test_qa_diagnostics.py'
    assert failed['elapsed_ms'] >= 0 and failed['error_line'] > 0
    diagnostic_event('after_failure')
    assert 'trace_id' not in _events(caplog)[-1]
    assert 'PRIVATE_SQL_AND_CREDENTIAL' not in caplog.text


@pytest.mark.parametrize('error,code', [
    (httpx.ReadTimeout('PRIVATE'), 'timeout'),
    (httpx.HTTPStatusError('PRIVATE', request=httpx.Request('POST', 'https://example.test'), response=httpx.Response(429)), 'rate_limit'),
    (httpx.HTTPStatusError('PRIVATE', request=httpx.Request('POST', 'https://example.test'), response=httpx.Response(403)), 'provider_access_denied'),
    (ValueError('PRIVATE'), 'unexpected_error'),
])
def test_transport_failure_classification(error, code):
    assert error_metadata(error)['error_code'] == code
