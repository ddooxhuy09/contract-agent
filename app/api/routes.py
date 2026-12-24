from app.application.use_cases.collaboration import ContractCollaboration
from typing import Literal
from uuid import UUID
from urllib.parse import quote

import psycopg
import psycopg2
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, EmailStr, Field

from app.agents.llm_client import DEFAULT_PROVIDER, get_providers, resolve_provider
from app.api.deps import get_container_dep, get_current_user_id
from app.api.login_throttle import LoginThrottle
from app.application.use_cases.auth import MIN_PASSWORD_LENGTH, LoginUser, RegisterUser
from app.application.use_cases.contracts import (
    AnalyzeContract,
    ChatWithContract,
    GetChatHistory,
    GetChatStates,
    ListContracts,
    ResumeAnalysisReview,
    RewindChat,
    UploadContract,
    DeleteContract,
    GetOriginalContract,
)
from app.application.use_cases.report import BuildContractReport, BuildRevisedContract, BuildWorkingContract, render_markdown
from app.document.docx_preview import docx_preview
from app.document.export import contract_blocks, markdown_blocks, to_docx, to_html
from app.application.use_cases.legal_graph import BrowseLegalGraph
from app.core.logging import logger
from app.core.settings import get_settings
from app.domain.errors import AnalysisFailedError, AuthError, ConflictError, NotFoundError, ValidationError
from app.domain.analysis_control import AnalysisCancelled
from app.domain.chat_images import MAX_IMAGES, MAX_IMAGE_BYTES, image_limits
from app.infrastructure.container import AppContainer
from app.schemas.contract import (
    AnalyzeResponse,
    AnalyzeReviewResponse,
    ChatHistoryResponse,
    ChatResponse,
    ChatRewindRequest,
    ChatRewindResponse,
    ChatStatesResponse,
    ContractListResponse,
    ResumeAnalysisRequest,
    ResumeAnalysisResponse,
    UploadResponse,
)

router = APIRouter(prefix="/api/v1")


_DB_UNAVAILABLE_ERRORS = (
    psycopg.OperationalError,
    psycopg.InterfaceError,
    psycopg2.OperationalError,
    psycopg2.InterfaceError,
)


def _http_error(e: Exception) -> HTTPException:
    """Map an unhandled exception to a client-safe HTTPException.

    Never echo ``str(e)`` back: a driver error carries the failing SQL, column
    names and the database host. A dropped/recycled Postgres connection is a
    transient condition, so it maps to 503 (retryable) rather than 500.
    """
    if isinstance(e, NotFoundError):
        return HTTPException(status_code=404, detail=str(e))
    if isinstance(e, ConflictError):
        return HTTPException(status_code=409, detail=str(e))
    if isinstance(e, ValidationError):
        return HTTPException(status_code=400, detail=str(e))
    if isinstance(e, _DB_UNAVAILABLE_ERRORS):
        logger.exception("Database unavailable")
        return HTTPException(
            status_code=503,
            detail="Dịch vụ tạm thời không khả dụng, vui lòng thử lại.",
        )
    logger.exception("Unhandled error")
    return HTTPException(status_code=500, detail="Đã xảy ra lỗi nội bộ.")


def _analysis_failed(e: AnalysisFailedError) -> HTTPException:
    logger.error("Analysis failed: %s", e)
    return HTTPException(
        status_code=502,
        detail="Không trích xuất được điều khoản từ hợp đồng. Vui lòng thử lại hoặc kiểm tra nội dung tệp.",
    )


class AnalyzeRequest(BaseModel):
    contract_id: str
    provider: str = DEFAULT_PROVIDER
    force: bool = False
    review_mode: bool = False
    process_id: UUID | None = None


class AnalysisControlRequest(BaseModel):
    contract_id: str
    process_id: UUID
    action: Literal["pause", "continue", "cancel"]


class ChatImageRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    data_url: str = Field(max_length=4 * ((MAX_IMAGE_BYTES + 2) // 3) + 30)


class ChatRequest(BaseModel):
    images: list[ChatImageRequest] = Field(default_factory=list, max_length=MAX_IMAGES)
    conversation_id: str | None = None
    version_id: str | None = None
    report_context: dict | None = None
    contract_id: str
    question: str = Field(min_length=1, max_length=40000)
    provider: str = DEFAULT_PROVIDER
    checkpoint_id: str | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)  # no length floor: accounts made under the old 6-char rule must still log in


class RegisterRequest(LoginRequest):
    password: str = Field(min_length=MIN_PASSWORD_LENGTH)


_login_throttle = LoginThrottle(get_settings().login_max_failures, get_settings().login_window_seconds)


@router.get("/models")
async def list_models():
    """Public list of analysis modes. Aliases only — never leak vendor model names."""
    return [
        {
            "provider": info.get("public_id") or key,
            "label": info.get("alias", "Chuẩn"),
        }
        for key, info in get_providers().items()
    ]


@router.post("/auth/register")
async def register(req: RegisterRequest, container: AppContainer = Depends(get_container_dep)):
    try:
        return RegisterUser(container.users, container.password_hasher, container.tokens).execute(
            req.email, req.password
        )
    except ConflictError as e:
        # Same wording as any other refusal: do not confirm which emails already have an account.
        logger.info("Register refused: %s", e)
        raise HTTPException(
            status_code=400, detail="Không thể đăng ký với thông tin này. Nếu đã có tài khoản, hãy đăng nhập."
        ) from e
    except AuthError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.post("/auth/login")
async def login(req: LoginRequest, request: Request, container: AppContainer = Depends(get_container_dep)):
    key = f"{request.client.host if request.client else '?'}|{req.email.lower()}"
    wait = _login_throttle.retry_after(key)
    if wait:
        raise HTTPException(
            status_code=429,
            detail="Đăng nhập sai quá nhiều lần. Vui lòng thử lại sau ít phút.",
            headers={"Retry-After": str(wait)},
        )
    try:
        result = LoginUser(container.users, container.password_hasher, container.tokens).execute(
            req.email, req.password
        )
    except AuthError as e:
        _login_throttle.record_failure(key)
        raise HTTPException(status_code=401, detail=str(e)) from e
    _login_throttle.reset(key)
    return result


@router.post("/upload", response_model=UploadResponse)
async def upload(
    file: UploadFile = File(...),
    user_id: UUID = Depends(get_current_user_id),
    container: AppContainer = Depends(get_container_dep),
):
    max_mb = get_settings().max_upload_mb
    data = await file.read(max_mb * 1024 * 1024 + 1)  # never pull more than the cap into memory
    if len(data) > max_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"Tệp quá lớn (tối đa {max_mb} MB).")
    try:
        result = await UploadContract(
            container.contracts,
            container.contract_chunks,
            container.storage,
            container.embedder,
        ).execute(data, file.filename or "unknown", user_id)
        return UploadResponse(**result)
    except ValidationError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise _http_error(e) from e


@router.post("/analyze", response_model=AnalyzeResponse | AnalyzeReviewResponse)
async def analyze(
    req: AnalyzeRequest,
    request: Request,
    user_id: UUID = Depends(get_current_user_id),
    container: AppContainer = Depends(get_container_dep),
):
    try:
        assert container.analyze_pipeline is not None
        use_case = AnalyzeContract(
            container.contracts,
            container.contract_chunks,
            container.analyze_pipeline,
        )
        result = await container.analysis_processes.run(
            container.contracts, req.contract_id, user_id, req.process_id,
            lambda: use_case.execute(req.contract_id, user_id, resolve_provider(req.provider), req.force, req.review_mode),
            is_disconnected=request.is_disconnected,
        )
        if result.get("status") == "awaiting_review":
            return AnalyzeReviewResponse(**result)
        return AnalyzeResponse(**result)
    except AnalysisCancelled:
        return JSONResponse(status_code=409, content={"detail": "Đã hủy phân tích hợp đồng.", "code": "analysis_cancelled"})
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except AnalysisFailedError as e:
        raise _analysis_failed(e) from e
    except Exception as e:
        raise _http_error(e) from e


@router.post("/analyze/control")
async def control_analysis(
    req: AnalysisControlRequest,
    user_id: UUID = Depends(get_current_user_id),
    container: AppContainer = Depends(get_container_dep),
):
    try:
        return container.analysis_processes.execute(
            container.contracts, req.contract_id, user_id, req.process_id, req.action,
        )
    except Exception as e:
        raise _http_error(e) from e


@router.post("/analyze/resume", response_model=ResumeAnalysisResponse)
async def resume_analysis(
    req: ResumeAnalysisRequest,
    user_id: UUID = Depends(get_current_user_id),
    container: AppContainer = Depends(get_container_dep),
):
    try:
        assert container.analyze_pipeline is not None
        result = await ResumeAnalysisReview(
            container.contracts,
            container.analyze_pipeline,
        ).execute(req.contract_id, req.review_id, user_id, req.approved, req.edits)
        return ResumeAnalysisResponse(**result)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except AnalysisFailedError as e:
        raise _analysis_failed(e) from e
    except Exception as e:
        raise _http_error(e) from e


@router.get("/contracts", response_model=ContractListResponse)
async def contracts(
    user_id: UUID = Depends(get_current_user_id),
    container: AppContainer = Depends(get_container_dep),
):
    try:
        return ContractListResponse(**ListContracts(container.contracts).execute(user_id))
    except Exception as e:
        raise _http_error(e) from e


_DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@router.get("/contracts/{contract_id}/original")
def original_contract(
    contract_id: str,
    user_id: UUID = Depends(get_current_user_id),
    container: AppContainer = Depends(get_container_dep),
    preview: bool = False,
):
    try:
        original = GetOriginalContract(container.contracts, container.storage).execute(contract_id, user_id)
        headers = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}
        if preview and original["media_type"] == _DOCX_TYPE:
            return Response(docx_preview(original["path"]), media_type="text/html", headers=headers)
        return FileResponse(
            **original,
            content_disposition_type="attachment" if original["media_type"] == _DOCX_TYPE else "inline",
            headers=headers,
        )
    except Exception as e:
        raise _http_error(e) from e


@router.get("/contracts/{contract_id}/report")
async def contract_report(
    contract_id: str,
    fmt: Literal["json", "md", "docx", "html"] = Query("json", alias="format"),
    kind: Literal["report", "revised", "working"] = Query("report"),
    report_id: str | None = Query(None),
    user_id: UUID = Depends(get_current_user_id),
    container: AppContainer = Depends(get_container_dep),
):
    """Download the findings report (JSON/Markdown/DOCX/HTML) or the contract with every suggested fix applied
    (DOCX/HTML). HTML is the printable page the browser saves as PDF."""
    if kind in ("revised", "working") and fmt not in ("docx", "html"):
        raise HTTPException(status_code=400, detail="Hợp đồng đã sửa chỉ xuất được dạng DOCX hoặc PDF.")
    try:
        if kind in ("revised", "working"):
            builder = BuildWorkingContract if kind == "working" else BuildRevisedContract
            revised = builder(container.contracts, container.collaboration).execute(contract_id, user_id, report_id)
            filename = revised["filename"].rsplit(".", 1)[0]
            title, blocks = filename, contract_blocks(revised["text"])
        else:
            report = BuildContractReport(container.contracts,container.collaboration).execute(contract_id, user_id,report_id)
            filename = report["contract"]["filename"].rsplit(".", 1)[0]
            title = filename
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        raise _http_error(e) from e
    suffix = {"revised": "-de-xuat-chua-duyet", "working": "-da-chot", "report": "-bao-cao"}[kind]
    download_name = quote(f"{filename}{suffix}.{fmt}", safe="")
    headers = {"Content-Disposition": f'attachment; filename="contractlens{suffix}.{fmt}"; filename*=UTF-8\'\'{download_name}'}
    if kind == "report" and fmt in ("docx", "html"):
        blocks = markdown_blocks(render_markdown(report))
    if fmt == "docx":
        return Response(to_docx(blocks, title), media_type=_DOCX_TYPE, headers=headers)
    if fmt == "html":
        return Response(to_html(blocks, title), media_type="text/html; charset=utf-8")
    if fmt == "md":
        return Response(render_markdown(report), media_type="text/markdown; charset=utf-8", headers=headers)
    return JSONResponse(report, headers=headers)


@router.post("/chat", response_model=ChatResponse)
async def chat(
    req: ChatRequest,
    user_id: UUID = Depends(get_current_user_id),
    container: AppContainer = Depends(get_container_dep),
):
    try:
        assert container.qa_pipeline is not None
        if container.collaboration is not None:
            result = await _collaboration(container).answer(req.contract_id,user_id,req.question,resolve_provider(req.provider),req.checkpoint_id,req.conversation_id,req.version_id,req.report_context, [image.model_dump() for image in req.images], container.chat_images)
        else:
            if req.images:
                raise ValidationError("Máy chủ chưa cấu hình ảnh trong thảo luận.")
            result = await ChatWithContract(container.contracts, container.qa_pipeline).execute(
                req.contract_id, req.question, user_id, resolve_provider(req.provider), req.checkpoint_id
            )
        return ChatResponse(**result)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        raise _http_error(e) from e


@router.post("/chat/stream")
async def chat_stream(
    req: ChatRequest,
    user_id: UUID = Depends(get_current_user_id),
    container: AppContainer = Depends(get_container_dep),
):
    try:
        assert container.qa_pipeline is not None
        # Ownership check must happen before streaming starts so a 404 is a real
        # HTTP error, not a broken SSE stream.
        if container.contracts.get_owned(req.contract_id, user_id) is None:
            raise NotFoundError(f"No documents found for contract: {req.contract_id}")

        if container.collaboration is not None:
            collaboration = _collaboration(container)
            context = await collaboration.prepare_stream(req.contract_id,user_id,req.checkpoint_id,req.conversation_id,req.version_id,req.report_context)
        else:
            collaboration, context = None, None
            if req.images:
                raise ValidationError("Máy chủ chưa cấu hình ảnh trong thảo luận.")

        async def event_gen():
            if collaboration is not None:
                async for frame in collaboration.stream(req.contract_id,context,req.question,resolve_provider(req.provider),req.checkpoint_id, [image.model_dump() for image in req.images], container.chat_images):
                    yield frame
            else:
                async for frame in container.qa_pipeline.stream(req.contract_id,req.question,resolve_provider(req.provider),req.checkpoint_id):
                    yield frame

        return StreamingResponse(
            event_gen(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
                "Connection": "keep-alive",
            },
        )
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        raise _http_error(e) from e


@router.get("/chat/{contract_id}/history", response_model=ChatHistoryResponse)
async def chat_history(
    contract_id: str,
    conversation_id: str | None = None,
    user_id: UUID = Depends(get_current_user_id),
    container: AppContainer = Depends(get_container_dep),
):
    try:
        assert container.qa_pipeline is not None
        if container.collaboration is not None:
            result = await _collaboration(container).history(contract_id,user_id,conversation_id)
        else:
            result = await GetChatHistory(container.contracts, container.qa_pipeline).execute(contract_id,user_id)
        return ChatHistoryResponse(**result)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        raise _http_error(e) from e


@router.get("/chat/{contract_id}/states", response_model=ChatStatesResponse)
async def chat_states(
    contract_id: str,
    conversation_id: str | None = Query(None),
    user_id: UUID = Depends(get_current_user_id),
    container: AppContainer = Depends(get_container_dep),
):
    try:
        assert container.qa_pipeline is not None
        if conversation_id and container.collaboration is not None:
            result = await _collaboration(container).states(contract_id,user_id,conversation_id)
        else:
            result = await GetChatStates(container.contracts,container.qa_pipeline).execute(contract_id,user_id)
        return ChatStatesResponse(**result)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        raise _http_error(e) from e


@router.post("/chat/{contract_id}/rewind", response_model=ChatRewindResponse)
async def chat_rewind(
    contract_id: str,
    req: ChatRewindRequest,
    conversation_id: str | None = Query(None),
    user_id: UUID = Depends(get_current_user_id),
    container: AppContainer = Depends(get_container_dep),
):
    try:
        assert container.qa_pipeline is not None
        if conversation_id and container.collaboration is not None:
            result = await _collaboration(container).rewind(contract_id,user_id,conversation_id,req.checkpoint_id)
        else:
            result = await RewindChat(container.contracts,container.qa_pipeline).execute(contract_id,req.checkpoint_id,user_id)
        return ChatRewindResponse(**result)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        raise _http_error(e) from e


# Read-only legal knowledge graph. Plain `def`: FastAPI runs the blocking queries in a threadpool.
@router.get("/legal-graph/network", dependencies=[Depends(get_current_user_id)])
def legal_graph_network(
    limit: int = Query(80, ge=1, le=100), offset: int = Query(0, ge=0),
    container: AppContainer = Depends(get_container_dep),
):
    try:
        return BrowseLegalGraph(container.legal_graph).network(limit, offset)
    except Exception as e:
        raise _http_error(e) from e


@router.get("/legal-graph/search", dependencies=[Depends(get_current_user_id)])
def legal_graph_search(
    q: str = Query(..., min_length=1, max_length=200), limit: int = Query(25, ge=1, le=100),
    container: AppContainer = Depends(get_container_dep),
):
    try:
        return BrowseLegalGraph(container.legal_graph).search(q, limit)
    except Exception as e:
        raise _http_error(e) from e


@router.get("/legal-graph/provisions", dependencies=[Depends(get_current_user_id)])
def legal_graph_provisions(
    path: list[str] = Query(..., description="Đường dẫn điều khoản được trích dẫn (evidence_path)"),
    container: AppContainer = Depends(get_container_dep),
):
    try:
        return BrowseLegalGraph(container.legal_graph).provisions(path)
    except ValidationError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise _http_error(e) from e


@router.get("/legal-graph/nodes/{doc_id}/neighborhood", dependencies=[Depends(get_current_user_id)])
def legal_graph_neighborhood(
    doc_id: str, per_group: int = Query(50, ge=1, le=100),
    container: AppContainer = Depends(get_container_dep),
):
    try:
        return BrowseLegalGraph(container.legal_graph).neighborhood(doc_id, per_group)
    except Exception as e:
        raise _http_error(e) from e


class ConversationRequest(BaseModel):
    perspective: Literal['neutral','party_a','party_b'] = 'neutral'

class ProposalEdit(BaseModel):
    proposal_id: str = Field(min_length=1, max_length=200)
    revised_text: str = Field(min_length=1, max_length=40000)

class ReviewProposalsRequest(BaseModel):
    conversation_id: str
    edits: list[ProposalEdit] = Field(min_length=1, max_length=8)
    provider: str = DEFAULT_PROVIDER

class ApplyProposalsRequest(BaseModel):
    conversation_id: str
    version_id: str
    proposal_ids: list[str] = Field(min_length=1, max_length=8)
    operation_id: str = Field(min_length=1, max_length=200)
    provider: str = DEFAULT_PROVIDER


def _collaboration(container):
    if container.collaboration is None:
        raise RuntimeError('Collaboration repository not configured')
    return ContractCollaboration(container.contracts,container.collaboration,container.qa_pipeline,container.analyze_pipeline,container.embedder)


@router.get('/chat/image-limits', dependencies=[Depends(get_current_user_id)])
def chat_image_limits():
    return image_limits()


@router.delete('/contracts/{contract_id}')
def delete_contract(contract_id: str, user_id: UUID = Depends(get_current_user_id), container: AppContainer = Depends(get_container_dep)):
    try:
        return DeleteContract(container.contracts, container.storage).execute(contract_id, user_id)
    except Exception as e:
        raise _http_error(e) from e


@router.delete('/contracts/{contract_id}/conversations/{conversation_id}')
def delete_contract_conversation(contract_id: str, conversation_id: str, user_id: UUID = Depends(get_current_user_id), container: AppContainer = Depends(get_container_dep)):
    try:
        _collaboration(container).delete_conversation(contract_id, user_id, conversation_id)
        return {'deleted': True}
    except Exception as e:
        raise _http_error(e) from e


@router.get('/contracts/{contract_id}/versions')
def contract_versions(contract_id: str, user_id: UUID = Depends(get_current_user_id), container: AppContainer = Depends(get_container_dep)):
    try:
        return _collaboration(container).versions(contract_id,user_id)
    except Exception as e:
        raise _http_error(e) from e


@router.get('/contracts/{contract_id}/reports/{report_id}')
def contract_report_snapshot(contract_id: str, report_id: str, user_id: UUID = Depends(get_current_user_id), container: AppContainer = Depends(get_container_dep)):
    try:
        return _collaboration(container).report(contract_id,user_id,report_id)
    except Exception as e:
        raise _http_error(e) from e


@router.get('/contracts/{contract_id}/conversations')
def contract_conversations(contract_id: str, user_id: UUID = Depends(get_current_user_id), container: AppContainer = Depends(get_container_dep)):
    try:
        return {'conversations': _collaboration(container).conversations(contract_id,user_id)}
    except Exception as e:
        raise _http_error(e) from e


@router.post('/contracts/{contract_id}/conversations')
def new_contract_conversation(contract_id: str, req: ConversationRequest, user_id: UUID = Depends(get_current_user_id), container: AppContainer = Depends(get_container_dep)):
    try:
        return _collaboration(container).create_conversation(contract_id,user_id,req.perspective)
    except Exception as e:
        raise _http_error(e) from e


@router.post('/contracts/{contract_id}/proposals/review')
async def review_contract_proposals(contract_id: str, req: ReviewProposalsRequest, user_id: UUID = Depends(get_current_user_id), container: AppContainer = Depends(get_container_dep)):
    try:
        return await _collaboration(container).review(contract_id,user_id,req.conversation_id,[e.model_dump() for e in req.edits],resolve_provider(req.provider))
    except Exception as e:
        raise _http_error(e) from e


@router.post('/contracts/{contract_id}/proposals/apply')
async def apply_contract_proposals(contract_id: str, req: ApplyProposalsRequest, user_id: UUID = Depends(get_current_user_id), container: AppContainer = Depends(get_container_dep)):
    try:
        return await _collaboration(container).apply(contract_id,user_id,req.conversation_id,req.version_id,req.proposal_ids,req.operation_id,resolve_provider(req.provider))
    except AnalysisFailedError as e:
        raise _analysis_failed(e) from e
    except Exception as e:
        raise _http_error(e) from e
