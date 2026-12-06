"""Add only contract-version structures required by current adapters to the isolated copy.

Never apply the whole application schema or modify any legal-corpus table.
"""
import hashlib
import json
import os
import re
from pathlib import Path


def main():
    assert os.environ.get('CONTRACTLENS_EVAL_ISOLATED') == '1'
    from app.core.settings import get_settings
    from app.infrastructure.db.connection import get_db
    from urllib.parse import urlparse
    assert urlparse(str(get_settings().database_url)).hostname == 'postgres'
    root = Path(__file__).resolve().parents[2]
    text = (root / 'schema.sql').read_text(encoding='utf-8')
    start = text.index('ALTER TABLE uploaded_contracts ADD COLUMN IF NOT EXISTS current_version_id')
    end = text.index('CREATE TABLE IF NOT EXISTS contract_proposals', start)
    ddl = text[start:end]
    assert not re.search(r'(?im)^\s*(DROP|DELETE|TRUNCATE|UPDATE|INSERT)\b', ddl)
    assert 'LEGAL_' not in ddl.upper()
    with get_db() as conn, conn.cursor() as cur:
        cur.execute(ddl)
    print(json.dumps({'isolated_contract_schema_ready': True, 'ddl_sha256': hashlib.sha256(ddl.encode()).hexdigest(),
                      'legal_corpus_modified': False}))


if __name__ == '__main__':
    main()
