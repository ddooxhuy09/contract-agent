from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: str = ""
    # Extra keys (GEMINI_API_KEY_1..3) let a long run continue on the next key once one
    # hits its per-day quota; see app/agents/llm_client.rotate_api_key_on_key_failure.
    gemini_api_key_1: str = ""
    gemini_api_key_2: str = ""
    gemini_api_key_3: str = ""
    gemini_model: str = "gemini-2.5-flash"

    # LLM_PROVIDER: "vilao" (default), "groq" (the configuration evaluated), or "gemini".
    llm_provider: str = "vilao"
    vilao_api_key: str = ""
    vilao_model: str = "chib/deepseek-v4.1-flash"
    groq_api_key: str = Field("", validation_alias=AliasChoices("GROG_KEY", "GROQ_API_KEY"))
    groq_model: str = "openai/gpt-oss-120b"

    # RED_FLAG_NEGATION_CHECK=true: the fixed-rule scan skips negated matches («không giữ bản gốc…»).
    # Off by default: on injection_v2 it cut recall 1.00 -> 0.50 at unchanged precision, and a screening
    # tool should not miss violations (see docs/NHAT_KY_THAY_DOI.md).
    red_flag_negation_check: bool = False

    # JUDGE_FINDING_TYPES=true: the judge also labels each finding vi_pham / thieu_noi_dung / gop_y and is told a
    # contract need not copy the law; non-violations are kept as severity "info" (shown, not counted as risks).
    # RED_FLAG_LLM_VERIFY=true: a Điều hit by a critical fixed rule is still sent to the judge as a candidate;
    # if the judge does not confirm a violation, the rule risk is downgraded to "info" instead of standing alone.
    # Both off by default (= the configuration evaluated in chapter 5); see docs/NHAT_KY_THAY_DOI.md.
    judge_finding_types: bool = False
    vilao_judge_reasoning_effort: Literal['provider_default', 'none', 'minimal', 'low', 'medium', 'high', 'xhigh', 'max'] = 'none'
    vilao_judge_max_tokens: int = Field(default=65536, ge=0)
    vilao_extraction_reasoning_effort: Literal['provider_default', 'none', 'minimal', 'low', 'medium', 'high', 'xhigh', 'max'] = 'none'
    vilao_extraction_max_tokens: int = Field(default=65536, ge=0)
    vilao_qa_planner_reasoning_effort: Literal['provider_default', 'none', 'minimal', 'low', 'medium', 'high', 'xhigh', 'max'] = 'none'
    vilao_qa_generation_reasoning_effort: Literal['provider_default', 'none', 'minimal', 'low', 'medium', 'high', 'xhigh', 'max'] = 'none'
    vilao_qa_checker_reasoning_effort: Literal['provider_default', 'none', 'minimal', 'low', 'medium', 'high', 'xhigh', 'max'] = 'none'
    red_flag_llm_verify: bool = False

    @property
    def gemini_api_keys(self) -> list[str]:
        """Configured Gemini keys in use order, de-duplicated, blanks dropped."""
        candidates = (self.gemini_api_key, self.gemini_api_key_1, self.gemini_api_key_2, self.gemini_api_key_3)
        return list(dict.fromkeys(key for key in (c.strip() for c in candidates) if key))

    # BAAI/bge-m3 via LangChain HuggingFaceEmbeddings
    embedding_model: str = "BAAI/bge-m3"
    embedding_dim: int = 1024
    embedding_device: str = "auto"  # CUDA if available, else CPU
    embedding_trust_remote_code: bool = True
    embedding_normalize: bool = True
    # Tokens the embedder reads; longer text is truncated. Contract chunks are cut to fit it.
    embedding_max_seq_length: int = 512

    database_url: str = "postgresql://contractlens:contractlens@localhost:5432/contractlens"
    db_pool_min_size: int = 2
    db_pool_max_size: int = 10
    db_pool_timeout: float = 10.0

    jwt_secret: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24 * 7

    upload_dir: str = "data/uploads"
    max_upload_mb: int = 20
    login_max_failures: int = 5
    login_window_seconds: int = 15 * 60
    # Comma-separated allowlist of frontend origins (no trailing slash). Local
    # Vite dev server by default; extend for deployed frontend domains.
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    top_k_retrieval: int = 5
    similarity_threshold: float = 0.6

    schema_sql_path: str = "schema.sql"

    # Retrieval experiments (see evaluation_results/reports/LABOR_EFFECTIVITY_RAG_RUN.md).
    rag_labor_scope: bool = True  # extra search inside the core labor-law instruments for labor queries

    # Legal retrieval variants (docs/NHAT_KY_THAY_DOI.md, "V1-V3"); defaults keep the original behaviour.
    legal_retrieval_mode: str = "vector"  # vector = vector search only (FTS leg off); hybrid = vector + FTS (RRF)
    legal_fts_query: str = "plain"  # plain = plainto_tsquery (AND of all words); or = to_tsquery over OR-joined words
    legal_article_chunks_only: bool = False  # drop chunks whose path has no Điều token (e.g. PREAMBLE)
    legal_rrf_weight_vector: float = 1.0
    legal_rrf_weight_fts: float = 1.0

    @property
    def upload_path(self) -> Path:
        path = Path(self.upload_dir)
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def async_database_url(self) -> str:
        url = self.database_url
        if url.startswith("postgresql://"):
            return "postgresql+psycopg://" + url[len("postgresql://") :]
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
