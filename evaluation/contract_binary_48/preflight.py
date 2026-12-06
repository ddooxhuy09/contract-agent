"""Read-only evaluation service checks. Never print credentials or driver errors."""
import json
import os


def main():
    assert os.environ.get('CONTRACTLENS_EVAL_ISOLATED') == '1'
    from app.core.settings import get_settings
    from app.infrastructure.db.connection import get_db
    s = get_settings()
    result = {'provider': s.llm_provider, 'model': s.groq_model,
              'groq_credential_present': bool(s.groq_api_key),
              'embedding_model': s.embedding_model}
    with get_db() as conn, conn.cursor() as cur:
        cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public'")
        tables = {r[0] for r in cur.fetchall()}
        result['tables'] = sorted(tables)
        for table in ('legal_documents', 'legal_nodes'):
            if table in tables:
                cur.execute(f'SELECT count(*) FROM {table}')
                result[table + '_count'] = cur.fetchone()[0]
        cur.execute("SELECT column_name FROM information_schema.columns WHERE table_name='uploaded_contracts'")
        result['current_version_column'] = 'current_version_id' in {r[0] for r in cur.fetchall()}
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
