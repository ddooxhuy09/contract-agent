"""Token counts with the embedding model's own tokenizer, so chunks are cut to what it can read."""

from functools import lru_cache

from app.core.logging import logger
from app.core.settings import get_settings


@lru_cache
def _tokenizer():
    from transformers import AutoTokenizer

    settings = get_settings()
    try:
        return AutoTokenizer.from_pretrained(settings.embedding_model, trust_remote_code=settings.embedding_trust_remote_code)
    except Exception as e:  # offline without the model cache: fall back to the upper bound below
        logger.warning("Tokenizer for %s unavailable (%s); counting characters instead", settings.embedding_model, e)
        return None


def count_tokens(text: str) -> int:
    """Tokens the embedding model sees for ``text``, special tokens included.

    Without the tokenizer: ``len(text) + 2``. A SentencePiece token never covers less than one
    character, so that bound keeps chunks within the model limit (only smaller than needed).
    """
    tok = _tokenizer()
    if tok is None:
        return len(text) + 2
    return len(tok(text, add_special_tokens=True)["input_ids"])
