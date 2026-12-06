"""Read-only evidence/context probe; no labels or answer generation."""
import json
import os

from evaluation.dual_benchmark import DEFAULT_OUT, CONTRACTS, rows


def main():
    assert os.environ.get('CONTRACTLENS_EVAL_ISOLATED') == '1'
    from app.agents.qa_evidence import augment_legal_evidence, topic_articles
    from app.agents.labor_code_resolver import resolve_labor_code_document
    from app.agents.labor_completeness import extract_job_context
    from app.schemas.contract import ContractAnalysis
    from app.infrastructure.retrieval.context import get_legal_chunks
    from app.infrastructure.db.contract_chunk_repository import PgContractChunkRepository
    mapping = json.loads((DEFAULT_OUT.with_name(DEFAULT_OUT.name + '_v2') / 'contract_map.json').read_text())
    contract_chunks = PgContractChunkRepository()
    law = resolve_labor_code_document('2026-01-15')
    print('law', law)
    for number in [24, 25, 26, 113, 137]:
        chunks = get_legal_chunks().find_article_chunks(law['doc_id'], rf'\.D{number}(\.|$)', 64)
        print('article', number, 'chunks', len(chunks))
    results = {r['id']: r for r in rows(DEFAULT_OUT.with_name(DEFAULT_OUT.name + '_v2') / 'workflow.jsonl')}
    for item in rows(CONTRACTS / 'inputs.jsonl'):
        if item['id'] not in ['C010', 'C021', 'C041', 'C048']:
            continue
        analysis = ContractAnalysis.model_validate(results[item['id']]['analysis'])
        ctx = extract_job_context(item['text'], analysis)
        clause = next(c for c in analysis.clauses if c.clause_number == '2')
        body = contract_chunks.get_text_by_clause(mapping[item['id']], clause.clause_number) or clause.summary
        focus = f'{clause.title}\n{body}'
        docs = augment_legal_evidence([], focus, '2026-01-15', contract_context=f'{analysis.contract_type}\n{body} {ctx}')
        print(json.dumps({'id':item['id'], 'context':ctx, 'articles':topic_articles(focus),
            'actual':[(d.metadata.get('article'), d.metadata.get('role')) for d in docs]}, ensure_ascii=False))


if __name__ == '__main__':
    main()
