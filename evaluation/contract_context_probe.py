"""Read-only check of synthetic evaluation contract versions and clause availability."""
import json
import os

from evaluation.dual_benchmark import DEFAULT_OUT


def main():
    assert os.environ.get('CONTRACTLENS_EVAL_ISOLATED') == '1'
    from app.infrastructure.container import build_container
    from app.infrastructure.db.connection import get_db
    cont = build_container()
    path = DEFAULT_OUT.with_name(DEFAULT_OUT.name + '_v2') / 'contract_map.json'
    mapping = json.loads(path.read_text())
    for uid, cid in mapping.items():
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute('SELECT current_version_id FROM uploaded_contracts WHERE contract_id=%s', (cid,))
                version = cur.fetchone()
        clause = cont.contract_chunks.get_text_by_clause(cid, '2')
        print(uid, version, len(clause or ''))


if __name__ == '__main__':
    main()
