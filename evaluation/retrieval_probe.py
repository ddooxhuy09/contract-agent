"""Read-only corpus diagnostics in the isolated evaluation worker."""
import json
import os


def main():
    assert os.environ.get('CONTRACTLENS_EVAL_ISOLATED') == '1'
    from app.infrastructure.db.connection import get_db
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT column_name FROM information_schema.columns WHERE table_name='legal_embeddings'")
            print('embedding_columns', [r[0] for r in cur.fetchall()])
            cur.execute("SELECT d.doc_num,d.title,d.doc_type,d.status_flag,d.eff_from::text,d.eff_to::text, count(c.path), count(c.embedding),count(c.tsv),count(*) FILTER (WHERE c.is_effective) FROM legal_documents d LEFT JOIN legal_embeddings c ON c.doc_id=d.doc_id WHERE d.doc_num=ANY(%s) GROUP BY d.doc_id ORDER BY d.doc_num",
                (['91/2015/QH13','58/2010/QH12','129/2025/QH15','43/2019/QH14','52/2014/QH13','09/2017/QH14','54/2010/QH12','05/2022/QH15','57/2020/QH14','73/2021/QH14','104/2016/QH13','72/2020/QH14'],))
            print('corpus',json.dumps(cur.fetchall(),ensure_ascii=False,default=str))


if __name__=='__main__':
    main()
