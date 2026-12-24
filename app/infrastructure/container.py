from app.infrastructure.db.collaboration_repository import PgCollaborationRepository
from app.domain.ports.repositories import CollaborationRepository
from dataclasses import dataclass, field

from app.application.use_cases.analysis_processes import AnalysisProcesses

from app.domain.ports.repositories import (
    ContractChunkRepository,
    ContractRepository,
    LegalChunkRepository,
    LegalDocumentRepository,
    LegalGraphRepository,
    UserRepository,
)
from app.domain.ports.services import (
    AnalyzePipeline,
    ChatModel,
    ContractVectorSearch,
    Embedder,
    LegalVectorSearch,
    ObjectStorage,
    PasswordHasher,
    QaPipeline,
    TokenService,
)
from app.infrastructure.auth.jwt_tokens import JwtTokenService
from app.infrastructure.auth.password import BcryptPasswordHasher
from app.infrastructure.db.contract_chunk_repository import PgContractChunkRepository
from app.infrastructure.db.contract_repository import PgContractRepository
from app.infrastructure.db.legal_repository import PgLegalChunkRepository, PgLegalDocumentRepository
from app.infrastructure.db import legal_graph_repository
from app.infrastructure.db.user_repository import PgUserRepository
from app.infrastructure.storage.local_storage import LocalObjectStorage
from app.infrastructure.storage.chat_images import LocalChatImages
from app.domain.ports.services import ChatImages
from app.infrastructure.vector.pg_search import PgContractVectorSearch, PgLegalVectorSearch


@dataclass
class AppContainer:
    users: UserRepository
    contracts: ContractRepository
    contract_chunks: ContractChunkRepository
    legal_docs: LegalDocumentRepository
    legal_chunks: LegalChunkRepository
    embedder: Embedder
    chat_model: ChatModel
    storage: ObjectStorage
    password_hasher: PasswordHasher
    tokens: TokenService
    contract_search: ContractVectorSearch
    legal_search: LegalVectorSearch
    analyze_pipeline: AnalyzePipeline | None = None
    qa_pipeline: QaPipeline | None = None
    legal_graph: LegalGraphRepository = legal_graph_repository
    collaboration: CollaborationRepository | None = None
    chat_images: ChatImages | None = None
    analysis_processes: AnalysisProcesses = field(default_factory=AnalysisProcesses)


def build_container() -> AppContainer:
    # Lazy imports keep test collection light when torch/HF not needed
    from app.infrastructure.embeddings.hf_embedder import HuggingFaceEmbedder
    from app.infrastructure.llm.gemini_chat import GeminiChatModel

    embedder = HuggingFaceEmbedder()
    return AppContainer(
        chat_images=LocalChatImages(),
        collaboration=PgCollaborationRepository(),
        users=PgUserRepository(),
        contracts=PgContractRepository(),
        contract_chunks=PgContractChunkRepository(),
        legal_docs=PgLegalDocumentRepository(),
        legal_chunks=PgLegalChunkRepository(),
        embedder=embedder,
        chat_model=GeminiChatModel(),
        storage=LocalObjectStorage(),
        password_hasher=BcryptPasswordHasher(),
        tokens=JwtTokenService(),
        contract_search=PgContractVectorSearch(embedder),
        legal_search=PgLegalVectorSearch(embedder),
    )
