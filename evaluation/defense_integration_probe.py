"""Read-only retrieval smoke checks in the isolated evaluation database."""
import asyncio
import json
import os
import re
from datetime import date

from evaluation.dual_benchmark import CONTRACTS, DEFAULT_OUT, bind, rows


async def main():
    assert os.environ.get('CONTRACTLENS_EVAL_ISOLATED')=='1'
    bind()
    from app.agents import qa_agent as qa
    from app.infrastructure.retrieval.context import get_legal_docs
    repo=get_legal_docs()
    for title in ('Luật Du lịch','Luật Điện ảnh','Luật Viên chức'):
        found=repo.find_rows_by_title(title,date(2026,1,15))
        assert found and all(str(r[3]).casefold().startswith('luật') for r in found),(title,found)
        print('identity_verified',title,[r[1] for r in found],flush=True)
    async def no_memory(*a):return ''
    qa.load_qa_memory=no_memory
    mapping=json.loads((DEFAULT_OUT.with_name(DEFAULT_OUT.name+'_v4')/'contract_map.json').read_text())
    inputs={r['id']:r for r in rows(CONTRACTS/'inputs.jsonl')}
    for uid,expected in [('C007',105),('C014',105),('C019',26),('C021',26),('C031',127),('C037',17)]:
        item=inputs[uid]
        state=await qa._retrieve_node(qa._qa_input(item['question'],mapping[uid],'groq',item['as_of_date']))
        assert re.search(rf'\bĐiều\s+{expected}\b',state['_legal_context']),(uid,expected)
        assert any(str(e.get('article'))==str(expected) for e in state['_legal_evidence']),(uid,expected)
        print('actual_context_verified',uid,expected,flush=True)


if __name__=='__main__':
    asyncio.run(main())
