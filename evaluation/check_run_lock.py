"""Print only non-secret run-lock differences."""
import json

from evaluation.dual_benchmark import ROOT, DEFAULT_OUT, digest


def main():
    from app.core.settings import get_settings
    s = get_settings()
    out = DEFAULT_OUT.with_name(DEFAULT_OUT.name + '_v2')
    locked = json.loads((out / 'RUN_LOCK.json').read_text())
    for field, value in [('provider', s.llm_provider), ('model', s.groq_model), ('embedding_model', s.embedding_model),
                         ('retrieval_mode', s.legal_retrieval_mode), ('red_flag_llm_verify', s.red_flag_llm_verify),
                         ('similarity_threshold', s.similarity_threshold)]:
        if locked[field] != value:
            print(field, repr(locked[field]), repr(value))
    for key, value in locked['code'].items():
        actual = digest(ROOT / key)
        if value != actual:
            print('code', key, value, actual)
    for key, value in locked['inputs'].items():
        if digest(ROOT / key) != value:
            print('input changed', key)


if __name__ == '__main__':
    main()
