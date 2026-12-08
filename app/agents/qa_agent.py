import asyncio
import json
import re
from uuid import uuid4
from datetime import datetime, UTC
from typing import Annotated, TypedDict
from collections.abc import AsyncGenerator

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, trim_messages
from langchain_core.documents import Document
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages

from app.agents.checkpointer import get_checkpointer
from app.agents.json_parsing import parse_json_object
from app.agents.llm_client import (
    DEFAULT_PROVIDER, active_api_key, ainvoke_masked, chat_completion, get_chat_model, rotate_api_key_on_key_failure,
)
from app.agents.memory import load_qa_memory, save_qa_memory
from app.core.logging import logger
from app.core.masking import mask_for_log
from app.core.prompt_guard import fence
from app.core.prompts import (
    QA_HUMAN_TEMPLATE,
    QA_COLLABORATION_NOTE,
    QA_REFERENCE_DRAFT_SYSTEM_PROMPT,
    QA_QUERY_REWRITE_PROMPT,
    QA_SYSTEM_PROMPT,
    QA_WHOLE_CONTRACT_NOTE,
    QA_REVISION_SYSTEM_PROMPT,
    QA_GENERAL_QUERY_PROMPT,
    QA_GENERAL_ANSWER_NOTE,
)
from app.core.settings import get_settings
from app.domain.errors import NotFoundError
from app.agents.labor_red_flags import matching_law_blurbs
from app.agents.legal_citations import build_source_deep_link, format_path_location, scope_header
from app.document.chunker import SECTION_LABELS
from app.agents.qa_evidence import augment_legal_evidence, topic_articles
from app.agents.risk_flagger import _positive_period_commitments, _period_exclusion_feedback
from app.infrastructure.retrieval.context import get_contract_chunks
from app.infrastructure.retrieval.query_rewrite import (
    augment_qa_retrieval_query,
    contract_clause_references,
    expand_legal_topic_query,
    ground_qa_retrieval_query,
    rewrite_qa_query,
    revision_review_context,
)
from app.schemas.contract import ChatHistoryItem, ChatResponse
from app.vectorstore.retriever import retrieve_contract, retrieve_legal, retrieve_general_legal

_NO_CONTEXT_ANSWER = (
    "Không tìm thấy thông tin liên quan trong hợp đồng hoặc kho dữ liệu pháp luật để trả lời câu hỏi này. "
    "Vui lòng đặt câu hỏi cụ thể hơn hoặc liên hệ luật sư để được tư vấn thêm."
)
_GENERATION_FAILED_ANSWER = "Hệ thống gặp lỗi khi xử lý câu trả lời. Vui lòng thử lại câu hỏi."

# How many tokens of prior conversation to feed back as context — the "eviction policy"
# for this agent's memory (analogous to a TokenWindowChatMemory), via LangChain's own
# trim_messages instead of a hand-rolled SQL "last N rows" query.
_MAX_HISTORY_TOKENS = 2000

# Self-correcting retrieval bounds. Up to MAX_RETRIEVAL_ATTEMPTS query rewrites are
# tried (rule-based then, on the last chance, one LLM rewrite) before giving up, so a
# weak first-pass retrieval can recover instead of producing a grounded-sounding guess.
_MAX_RETRIEVAL_ATTEMPTS = 2
# Graph-level retry budget for parsing the LLM answer as JSON (moved out of inline code).
_MAX_GENERATE_RETRIES = 2


class QAState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    contract_id: str
    provider: str
    collaboration: dict
    source_clauses: list[str]
    needs_clarification: bool
    _has_context: bool
    _contract_context: str
    _legal_context: str
    _legal_evidence: list[dict]
    _valid_clause_numbers: list[str]
    _whole_contract: bool
    _revision_context: str
    _revision_feedback: str
    _collaboration_feedback: str
    _answer_feedback: str
    _general_query_plan: dict | None
    _general_question: bool
    # Self-correcting loop bookkeeping (reset each invocation via answer_question).
    query: str
    attempts: int
    generate_attempts: int
    _max_score: float | None
    _parse_ok: bool
    # Cross-thread long-term memory (from app.agents.memory), injected as context.
    _long_term_memory: str
    # Date whose law applies to the question; None = today.
    as_of_date: str | None


def _revision_messages(state):
    ctx = state.get("collaboration") or {}
    if not ctx.get("version_id"):
        return state["messages"]
    legacy = ctx.get("thread_id") == state["contract_id"] and ctx["version_id"] == state["contract_id"] + ":original"
    messages = [m for m in state["messages"] if m.additional_kwargs.get("version_id") == ctx["version_id"] or (legacy and not m.additional_kwargs.get("version_id"))]
    result = []
    for message in messages:
        proposals = message.additional_kwargs.get('proposals') or []
        wording = '\n\n'.join(p['revised_text'] for p in proposals if isinstance(p,dict) and isinstance(p.get('revised_text'),str)) if isinstance(proposals,list) else ''
        # Cards stay out of display answers, but their wording remains available to later debate turns.
        if isinstance(message,AIMessage) and wording:
            message = message.model_copy(update={'content':message.content+'\n\nĐề xuất trong thẻ của lượt này:\n'+fence(wording)})
        result.append(message)
    return result


def _memory_id(state):
    ctx = state.get("collaboration") or {}
    if ctx.get('thread_id') == state['contract_id'] and ctx.get('version_id') == state['contract_id'] + ':original':
        return state['contract_id']
    return f"{ctx['thread_id']}:{ctx['version_id']}" if ctx.get('thread_id') else state['contract_id']


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _format_contract_context(docs) -> str:
    if not docs:
        return "Không có dữ liệu hợp đồng liên quan."
    return "\n\n".join(f"[{_clause_label(d.metadata.get('clause_number'))}] {d.page_content}" for d in docs)


def _clause_label(number) -> str:
    """«Điều 5» for a body clause; other sections keep their name («Căn cứ», «Bên A», «Phụ lục», …)."""
    number = "?" if number is None else str(number)
    if number == "Preamble":
        return "Phần đầu HĐ"
    return number if number in SECTION_LABELS else f"Điều {number}"


def _format_legal_context(docs, *, mark_prohibitions=False) -> str:
    if not docs:
        return "Không có dữ liệu pháp luật liên quan."
    return "\n\n".join(
        f"[L{i}] [{d.metadata.get('doc_number') or d.metadata.get('title') or 'Nguồn'} | {'Điều ' + str(d.metadata['article']) + ' | ' if d.metadata.get('article') else ''}{d.metadata.get('role', 'retrieved')}] {_mark_prohibitions(d.page_content) if mark_prohibitions else d.page_content}"
        for i, d in enumerate(docs, 1)
    )


def _linked_legal_citations(answer: str, evidence: list[dict], cited_sources=None, verified=None, issues=None) -> str:
    """Resolve only source IDs from this turn, using the analysis report's deep-link builder."""
    answer = re.sub(r"【\s*(L\d+)\s*】|\((L\d+)\)", lambda match: f"[{match[1] or match[2]}]", answer)
    answer = re.sub(r"[\[【(]\s*(L\s*\d+(?:\s*[,;]\s*L\s*\d+)*)\s*[\]】)]", lambda m: "".join("[L" + n + "]" for n in re.findall(r"L\s*(\d+)", m[1])), answer)
    # Providers also emit grouped citations and bare source IDs in source lists.
    answer = re.sub(r'\((L\d+(?:\s*,\s*L\d+)+)\)', lambda m: '(' + ', '.join('[' + value.strip() + ']' for value in m[1].split(',')) + ')', answer)
    answer = re.sub(r'(?m)^(\s*[-*]\s*\*{0,2})(L\d+)(\*{0,2}\s*:)', lambda m: m[1] + '[' + m[2] + ']' + m[3], answer)
    answer = re.sub(r"(Điều\s+\d+(?:\s+khoản\s+\d+)?)\s*/\s*(L\d+)\b", r"\1 [\2]", answer, flags=re.I)
    rejected = set()
    def check_article(match):
        index = int(match[1]) - 1
        source = evidence[index] if 0 <= index < len(evidence) else {}
        start = answer.rfind("\n", 0, match.start()) + 1
        end = answer.find("\n", match.end())
        line = answer[start:end if end >= 0 else len(answer)]
        # Grouped Điều numbers and grouped source IDs describe the same citation span.
        before = answer[start:match.start()]
        before = re.sub(r"(?:\s*\[L\d+\])+$", "", before)
        boundary = before.rfind("]") + 1
        span = before[boundary:]
        if not re.search(r"Điều\s+\d", span, re.I):
            span = line[match.end()-start:]
        groups = re.findall(r"Điều\s+(\d+(?:\s*(?:,|và|hoặc|/)\s*(?:Điều\s*)?\d+)*)", span.replace("**", ""), re.I)
        articles = [number for group in groups for number in re.findall(r"\d+", group)]
        if source.get("article") and articles and str(source["article"]) not in articles:
            rejected.add(match[1])
            candidates = [i for i, item in enumerate(evidence, 1)
                          if source.get("doc_number") and item.get("doc_number") == source["doc_number"]
                          and str(item.get("article")) in articles]
            if len(candidates) == 1:
                return f"[L{candidates[0]}]"
            if issues is not None:
                issues.append("Mã nguồn không khớp Điều đang viện dẫn: " + match[0])
            return "(chưa xác minh được nguồn cho Điều luật này)"
        if not source and issues is not None:
            issues.append("Mã nguồn không có trong ngữ cảnh lượt này: " + match[0])
        return match[0]

    answer = re.sub(r"\[L(\d+)\]", check_article, answer)
    def replace(match):
        index = int(match[1]) - 1
        source = evidence[index] if 0 <= index < len(evidence) else {}
        url = source.get("deep_link")
        return f"[Đối chiếu nguồn {index + 1}]({url})" if url else "(nguồn chưa có liên kết đối chiếu)"

    ids = re.findall(r"\[L(\d+)\]", answer)
    if isinstance(cited_sources, list):
        ids.extend(value[1:] for value in cited_sources if isinstance(value, str) and re.fullmatch(r"L\d+", value) and value[1:] not in rejected)
    ids = list(dict.fromkeys(ids))
    linked = re.sub(r"\[L(\d+)\]", replace, answer)
    sources = []
    for number in ids:
        index = int(number) - 1
        if not 0 <= index < len(evidence):
            continue
        source = evidence[index]
        if not source.get("quote"):
            continue
        if verified is not None:
            verified.append(dict(source))
        label = source.get("doc_number") or "Văn bản pháp luật"
        path = source.get("path") or ""
        if len(source.get("evidence_paths") or []) > 1:
            path = re.sub(r"(\.D\d+).*$", r"\1", path)
        location = format_path_location(path)
        coordinates = [location[field] for field in ("point", "clause", "article") if location[field]]
        if coordinates:
            label = " · ".join([*coordinates, label])
        elif source.get("article"):
            label = f"Điều {source['article']} · {label}"
        link = replace(re.match(r"\[L(\d+)\]", f"[L{number}]"))
        sources.append(f"**Nguồn {number} — {label}** {link}\n\n> {source['quote']}")
    return linked + ("\n\n## Nguồn pháp luật đối chiếu\n\n" + "\n\n".join(sources) if sources else "")


def _best_score(docs) -> float | None:
    """Max vector/FTS score across retrieved docs, or None if none carried a score."""
    scores = [
        d.metadata.get("score")
        for d in docs
        if d.metadata and isinstance(d.metadata.get("score"), (int, float))
    ]
    return max(scores) if scores else None


def _retrieve_contract_docs(question: str, contract_id: str) -> list[Document]:
    docs = retrieve_contract(question, contract_id)
    refs = contract_clause_references(question)
    if not refs:
        return docs
    repo = get_contract_chunks()
    if repo is None:
        return docs
    exact = []
    for number in refs:
        text = repo.get_text_by_clause(contract_id, number)
        if text:
            exact.append(Document(page_content=text, metadata={"clause_number": number}))
    if not exact:
        return docs
    numbers = {d.metadata["clause_number"] for d in exact}
    context = repo.get_text_by_clause(contract_id, "1") if "1" not in numbers else None
    if context:
        exact.append(Document(page_content=context, metadata={"clause_number": "1"}))
        numbers.add("1")
    return (exact + [d for d in docs if d.metadata.get("clause_number") not in numbers])[:max(len(docs), len(exact))]


# "Hợp đồng có điều khoản nào trái luật / rủi ro không?", "rà soát toàn bộ hợp đồng": the answer depends on
# every Điều, so top-k similarity to the question (which rarely surfaces the offending Điều) is not enough.
_WHOLE_CONTRACT = re.compile(
    r"(?:điều\s*khoản|điều|nội\s*dung|chỗ)\s*nào.{0,60}(?:trái|vi\s*phạm|rủi\s*ro|bất\s*lợi|không\s*hợp\s*pháp|sai\s*luật)"
    r"|rà\s*soát\s*(?:toàn\s*bộ\s*|cả\s*)?hợp\s*đồng"
    r"|(?:^|[.!?])\s*hợp\s*đồng\s*(?:của\s*(?:tôi|mình|em|tớ)\s*|này\s*|đó\s*)?"
    r"(?:sai|có\s*(?:lỗi|vấn\s*đề)|cần\s*(?:sửa|chỉnh)|phải\s*sửa|nên\s*sửa)"
    r"|(?:sai|lỗi|vấn\s*đề)[^?\n]{0,25}(?:ở\s*đâu|gì|nào)[^?\n]{0,40}hợp\s*đồng",
    re.I,
)
_PROHIBITION_HEADING = re.compile(r"không\s*được|nghiêm\s*cấm|bị\s*cấm", re.I)


def _mark_prohibitions(text: str) -> str:
    """Under a "không được làm / nghiêm cấm" heading every numbered khoản is a banned act; label it so a long
    multi-article context cannot flip it into a duty (dev: "Giữ bản chính giấy tờ" read as "phải giữ")."""
    lines = text.splitlines()
    if not lines or not _PROHIBITION_HEADING.search(lines[0]):
        return text
    return "\n".join([lines[0]] + [re.sub(r"^(\d+\.)", r"\1 [CẤM]", ln) for ln in lines[1:]])


def asks_whole_contract(question: str) -> bool:
    return not contract_clause_references(question) and bool(_WHOLE_CONTRACT.search(question))


def _all_contract_docs(contract_id: str) -> list[Document]:
    repo = get_contract_chunks()
    if repo is None or not contract_id or contract_id == "none":
        return []
    return [Document(page_content=text, metadata={"clause_number": number})
            for number, text in repo.list_clauses(contract_id) if text]


def _whole_contract_articles(contract_docs: list[Document]) -> tuple[int, ...]:
    """All topic articles, with each contract clause's main article first."""
    per_clause = [topic_articles(d.page_content) for d in contract_docs]
    depth = max((len(a) for a in per_clause), default=0)
    ordered = [a[i] for i in range(depth) for a in per_clause if i < len(a)]
    return tuple(dict.fromkeys(ordered))


def _general_legal_query(question: str, provider: str) -> dict:
    try:
        raw = chat_completion(QA_GENERAL_QUERY_PROMPT + '\n' + fence(question), provider, json_mode=True)
        plan = parse_json_object(raw) or {}
        names = plan.get('instrument_names')
        query = plan.get('query')
        if not isinstance(names, list) or not isinstance(query, str):
            return {}
        names = [name.strip() for name in names[:2] if isinstance(name, str)
                 and re.match(r'^(?:Bộ luật|Luật|Hiến pháp|Nghị định|Thông tư)\b', name.strip(), re.I)
                 and len(name) <= 120]
        return {'instrument_names': names, 'query': query[:800]} if names and query.strip() else {}
    except Exception:
        logger.warning('General legal query planning unavailable; retaining normal retrieval')
        return {}


async def _retrieve_node(state: QAState) -> dict:
    question = state.get("query") or state["messages"][-1].content
    history = _revision_messages(state)[:-1]
    # Follow-ups like "đúng luật không?" must carry topics (mang thai + chấm dứt),
    # not the prior AI conclusion about "nghỉ thai sản" — that poisoned BHXH retrieval.
    revision = revision_review_context(state["messages"][-1].content, history)
    whole = not revision and asks_whole_contract(state["messages"][-1].content)
    contract_docs = _all_contract_docs(state["contract_id"]) if whole else _retrieve_contract_docs(revision or question, state["contract_id"])
    if whole and not contract_docs:
        return {
            "_has_context": False, "_max_score": None, "_whole_contract": True,
            "_contract_context": "", "_legal_context": "", "_legal_evidence": [],
            "_valid_clause_numbers": [], "_long_term_memory": await load_qa_memory(_memory_id(state)),
        }
    refs = set(contract_clause_references(question))
    background_refs = set(re.findall(
        r"(?:bối\s*cảnh|điều\s*kiện\s*áp\s*dụng)\s*(?:tại\s*)?Điều\s*(\d+)", question, re.I,
    ))
    refs = refs - background_refs or refs
    legal_query = ground_qa_retrieval_query(
        state["messages"][-1].content if revision else question, history,
        [d.page_content for d in contract_docs if d.metadata.get("clause_number") in refs],
    )
    general = not contract_docs and not revision and not whole
    plan = state.get('_general_query_plan')
    if general and plan is None:
        plan = await asyncio.to_thread(_general_legal_query, question, state.get('provider', DEFAULT_PROVIDER))
    requested_articles = tuple(dict.fromkeys(int(n) for n in re.findall(
        r"\bĐiều\s+(\d+)\b", state['messages'][-1].content, re.I,
    ))) if general else ()
    scoped_docs = retrieve_general_legal(
        state['messages'][-1].content + '\n' + plan['query'], plan['instrument_names'], state.get('as_of_date'),
        **({'requested_articles': requested_articles} if requested_articles else {}),
    ) if general and plan else []
    legal_docs = scoped_docs or retrieve_legal(
        legal_query,
        k=5,
        title=legal_query,
        as_of_date=state.get("as_of_date"),
    )
    focused = [d.page_content for d in contract_docs if d.metadata.get("clause_number") in refs]
    # A referenced clause supplies facts, but must not replace the question's legal intent.
    focus = revision or "\n".join((state["messages"][-1].content, question, *focused))
    if general:
        # A rewritten search may introduce labor keywords; they are not facts from the user.
        focus = state["messages"][-1].content
    if whole:
        legal_docs = augment_legal_evidence(
            legal_docs, question, state.get("as_of_date"),
            contract_context="\n".join(d.page_content for d in contract_docs),
            articles=_whole_contract_articles(contract_docs), limit=None,
        )
    else:
        legal_docs = augment_legal_evidence(
            legal_docs, focus, state.get("as_of_date"),
            contract_context="\n".join(d.page_content for d in contract_docs),
            # The old clause needs its own legal evidence before recommending that it be retained.
            **({"articles": topic_articles(" ".join((revision + "\n" + "\n".join(focused)).splitlines())), "limit": None} if revision else {}),
        )
    memory = "" if revision else await load_qa_memory(_memory_id(state))

    has_anchors = any(d.metadata.get("role") == "topic_anchor" for d in legal_docs)
    contract_ctx = _format_contract_context(contract_docs)
    legal_ctx = _format_legal_context(legal_docs, mark_prohibitions=whole or bool(revision))
    if not whole:
        contract_ctx = contract_ctx[:8000]
    # Retrieval already bounds source count; cutting text here hides conditions and later source IDs.
    # Deterministic BLLĐ blurbs when contract/Q match known illegal labor patterns
    # (pregnancy fire, keep CCCD, …) so wrong vector seeds can't blank the answer.
    blurbs = [] if has_anchors else matching_law_blurbs(focus if general else revision or f"{question}\n{legal_query}\n{contract_ctx}")
    if blurbs:
        legal_ctx = ("\n\n".join(blurbs) + "\n\n" + legal_ctx).strip()
    # Scope information must not displace the selected provisions.
    legal_ctx = scope_header(legal_docs) + legal_ctx

    if not contract_docs and not legal_docs and not blurbs:
        # Nothing above the similarity threshold in either source: route straight to
        # the self-correct cycle (rewrite) or refusal, never let the LLM guess.
        return {"_has_context": False, "_max_score": None, "_long_term_memory": memory,
                '_general_query_plan': plan, '_general_question': general}

    return {
        "_has_context": True,
        # Whole-contract mode has every Điều by construction; a weak legal score must not trigger a rewrite.
        "_max_score": None if whole else _best_score(contract_docs + legal_docs),
        "_contract_context": contract_ctx,
        "_legal_context": legal_ctx or "Không có dữ liệu pháp luật liên quan.",
        "_legal_evidence": [{
            **{key: d.metadata.get(key) for key in ("path", "evidence_paths", "score", "role", "doc_number", "article")},
            "quote": " ".join(d.page_content.split())[:300] + ("…" if len(" ".join(d.page_content.split())) > 300 else ""),
            "deep_link": build_source_deep_link(
                d.metadata.get("source_url"), d.metadata.get("source_element_id"), d.page_content,
                evidence_path=re.sub(r"(\.D\d+).*$", r"\1", d.metadata.get("path") or "")
                if len(d.metadata.get("evidence_paths") or []) > 1 else d.metadata.get("path"),
            ),
        } for d in legal_docs],
        "_valid_clause_numbers": [d.metadata.get("clause_number") for d in contract_docs],
        "_whole_contract": whole,
        "_general_query_plan": plan,
        "_general_question": general,
        "_revision_context": revision,
        "_long_term_memory": memory,
    }


def _route_after_retrieve(state: QAState) -> str:
    if state.get("_has_context"):
        max_score = state.get("_max_score")
        # If we couldn't measure a score (e.g. pure GraphRAG hydration) treat it as
        # strong enough and proceed. Otherwise loop on weak hits while attempts remain.
        weak = max_score is not None and max_score < get_settings().similarity_threshold
        if not weak or state.get("attempts", 0) >= _MAX_RETRIEVAL_ATTEMPTS:
            return "generate"
        return "rewrite"
    if state.get("attempts", 0) < _MAX_RETRIEVAL_ATTEMPTS:
        return "rewrite"
    return "refusal"


def _llm_rewrite_query(question: str, provider: str) -> str | None:
    """Bounded LLM query rewrite (plain text, no JSON). None on failure.
    Runs only on the last retrieval attempt, so cost stays capped."""
    prompt = QA_QUERY_REWRITE_PROMPT.format(question=question[:2000])
    try:
        raw = chat_completion(prompt, provider=provider)
        out = (raw or "").strip().strip("`")
        if out and len(out) <= 400:
            return out
    except Exception as e:
        logger.warning("LLM query rewrite failed: %s", e)
    return None


async def _rewrite_query_node(state: QAState) -> dict:
    question = state["messages"][-1].content
    history = _revision_messages(state)[:-1]
    attempts = state.get("attempts", 0) + 1

    rewritten = augment_qa_retrieval_query(question, history)
    rewritten = expand_legal_topic_query(rewrite_qa_query(rewritten) or rewritten)
    if attempts >= _MAX_RETRIEVAL_ATTEMPTS:
        llm_q = await asyncio.to_thread(
            _llm_rewrite_query,
            rewritten or question,
            state.get("provider", DEFAULT_PROVIDER),
        )
        if llm_q:
            rewritten = expand_legal_topic_query(llm_q)

    logger.info(
        "QA self-correct rewrite: contract_id=%s attempt=%s query=%r",
        state["contract_id"], attempts, mask_for_log(rewritten, 80),
    )
    # Drop any stale context so the next retrieve pass fully recomputes it.
    return {
        "query": rewritten,
        "attempts": attempts,
        "_has_context": False,
        "_contract_context": None,
        "_legal_context": None,
        "_valid_clause_numbers": [],
        "_max_score": None,
    }


def _route_after_generate(state: QAState) -> str:
    if state.get("_parse_ok"):
        return "remember"
    if state.get("generate_attempts", 0) < _MAX_GENERATE_RETRIES:
        return "generate"
    return "finalize"


def _verified_contract_citations(cited, valid: set[str]) -> list[str]:
    if not isinstance(cited, list):
        return []
    return list(dict.fromkeys(str(c).strip() for c in cited if isinstance(c, (str, int)) and str(c).strip() in valid))


def _unsupported_revision_quantities(answer: str, context: str) -> list[str]:
    """Do not invent thresholds in suggested wording that the sources/user never supplied."""
    suggestion = re.search(r"(?ims)^#{1,4}\s*Gợi ý câu chữ\s*\n(.*?)(?=^#{1,4}\s|\Z)", answer)
    if not suggestion:
        return []
    quantities = re.compile(r"(?<!\w)\d+(?:[.,]\d+)*\s*(?:lần|ngày|giờ|tháng|năm|%|đồng|VNĐ)(?!\w)", re.I)
    def normalize(value):
        compact = re.sub(r"\s+", "", value.replace("**", "")).casefold()
        return re.sub(r"^0+(?=\d)", "", compact)
    supplied = {normalize(match[0]) for match in quantities.finditer(context)}
    return list(dict.fromkeys(match[0] for match in quantities.finditer(suggestion[1].replace("**", "")) if normalize(match[0]) not in supplied))




def _asks_contract_writing_only(question: str) -> bool:
    return bool(re.search(r"(?:bắt\s*buộc|phải)[^.\n]{0,40}(?:ghi|chép|nêu)|không\s*(?:ghi|chép)|nghĩa\s*vụ\s*ghi", question, re.I) and not re.search(r"bao\s*(?:lâu|nhiêu)|mấy\s*(?:ngày|tháng)|mốc\s*cụ\s*thể", question, re.I))


def _unresolved_notice_case(question: str) -> bool:
    return bool(re.search(r"chưa\s*xác\s*định|chưa\s*biết", question, re.I) and re.search(r"chấm\s*dứt|báo\s*trước", question, re.I))


def _requests_references_only(question: str) -> bool:
    return bool(re.search(r"chỉ\s*dẫn\s*chiếu", question, re.I) and not re.search(r"không\s*(?:(?:muốn|yêu\s*cầu)\s*)?chỉ\s*dẫn\s*chiếu", question, re.I))


def _focused_answer_note(question: str) -> str:
    if re.search(r"soạn|viết\s*lại|sửa\s*(?:Điều|điều\s*khoản)|bổ\s*sung\s*(?:Điều|điều\s*khoản)|đề\s*xuất\s*(?:câu\s*chữ|thay)", question, re.I):
        return ""
    notes = []
    if re.search(r"giả\s*định", question, re.I):
        notes.append("Trả lời đúng tình huống giả định trong câu hỏi. Không thay loại hợp đồng/bên hành động bằng hợp đồng đang mở; không hỏi lại dữ kiện đã nêu. Không viện dẫn Điều 1/5 hợp đồng hiện tại như căn cứ của giả định; cited_clauses=[] nếu không thực sự phân tích hợp đồng hiện tại.")
    if _asks_contract_writing_only(question):
        notes.append("Câu này chỉ hỏi có cần ghi chi tiết vào hợp đồng hay không. answer chỉ gồm ba gạch đầu dòng ngắn: (1) kết luận về nghĩa vụ ghi, dẫn Điều 21 [Lx] nếu có; (2) nghĩa vụ thực hiện chỉ phát sinh đúng trường hợp luật áp dụng, dẫn nguồn thủ tục [Lx]; (3) có thể giữ câu chữ hiện tại trong phạm vi vấn đề đang hỏi. Với hòa giải: nói rõ điều kiện hòa giải bắt buộc và ngoại lệ phải xét theo loại tranh chấp, không mặc định luôn bắt buộc hay luôn tự chọn. Không đề nghị thêm câu chữ mẫu hoặc số ngày/tháng. Không lập danh sách bắt buộc ghi. proposals=[].")
    if _unresolved_notice_case(question):
        notes.append("Câu hỏi chưa xác định chủ thể/loại hợp đồng. answer chỉ hai đoạn: 'Không có một mốc báo trước chung. Để xác định mốc đơn phương chấm dứt, cần biết bên chấm dứt, loại/thời hạn hợp đồng, căn cứ và ngoại lệ theo Điều 35 hoặc 36 [Lx].' rồi phân biệt 'Hai bên thỏa thuận chấm dứt là trường hợp riêng theo Điều 34 [Lx], không phải quy tắc tùy ý thay mốc đơn phương.' Chỉ dùng các Điều có trong nguồn. Không lập bảng số ngày, không thêm khuyến nghị sửa hợp đồng hay ví dụ ngoại lệ. Không bù dữ kiện từ hợp đồng đang mở. proposals=[].")
    if re.search(r"tôi\s*là\s*(?:người\s*lao\s*động|NLĐ)", question, re.I) and re.search(r"báo\s*trước|bao\s*nhiêu\s*ngày", question, re.I):
        notes.append("Lượt này hỏi mốc báo trước của NLĐ: chỉ kết luận mốc theo Điều 35 kèm loại/thời hạn hợp đồng và ngoại lệ. Không thêm nghĩa vụ bàn giao/tài chính không được hỏi. Đây là giải thích pháp luật, proposals=[]. Không thêm mục điều kiện 'phải thông báo bằng văn bản/ký nhận'. Nếu khuyến nghị văn bản, chỉ ghi có thể cân nhắc để lưu chứng cứ; không gọi đó là điều kiện luật định.")
    if re.search(r"tôi\s*là\s*(?:người\s*sử\s*dụng\s*lao\s*động|NSDLĐ)", question, re.I) and re.search(r"chỉ\s*(?:vì\s*)?không\s*muốn", question, re.I) and re.search(r"chấm\s*dứt", question, re.I):
        notes.append("Lượt này chỉ hỏi báo trước có tự động đủ cho NSDLĐ không. answer đúng hai câu: 'Báo trước không tự tạo quyền chấm dứt.' và 'Chỉ không muốn thuê tiếp chưa đủ; cần căn cứ và đáp ứng điều kiện tại Điều 36 trong nguồn [Lx].' Không thêm danh sách căn cứ, ví dụ, mốc số ngày, điều kiện hình thức hay khuyến nghị thủ tục cho tình huống chưa có căn cứ. proposals=[].")
    return "\n".join(notes)

def _period_answer_feedback(answer: str, contract_context: str) -> str:
    plain = answer.replace('**', '').replace('`', '')
    if not re.match(r"^\s*(?:(?:\#+\s*)?Kết\s*luận\s*:?\s*)?Sai\b", plain, re.I):
        return ''
    return _period_exclusion_feedback({'severity': 'warning', 'issue': answer}, contract_context)


def _calendar_answer_feedback(answer: str, question: str, legal_context: str = "") -> str:
    """Check calendar arithmetic and silence-based deadline claims without choosing a label."""
    facts = _calendar_facts(question)
    first_day = re.search(r"ngày\s*(?:nhận|nộp)[^.\n]{0,80}(?:được\s*tính|là|tính)\s*(?:là\s*)?ngày\s*thứ\s*(?:1|nhất)", answer, re.I)
    if facts and first_day and not re.search(
        r"ngày\s*(?:nhận|nộp)[^.\n]{0,80}(?:được\s*tính|là|tính)\s*(?:là\s*)?ngày\s*thứ\s*(?:1|nhất)", legal_context, re.I,
    ):
        return ("Chưa có nguồn xác nhận ngày nhận/nộp là ngày thứ nhất của thời hạn trong quan hệ đang xét. "
                "Không tự giả định quy tắc ngày bắt đầu để chọn Đúng/Sai. Nêu độ dài có nguồn và dữ kiện lịch; "
                "chưa chốt hạn chót khi thiếu căn cứ ngày bắt đầu/ngày cuối. Không hỏi người dùng giải thích luật.")
    distance = re.search(r"Khoảng cách lịch[^;]+: (-?\d+) ngày", facts)
    inclusive = re.search(r"(?:cộng|thời\s*hạn)\s+(\d+)\s+ngày[^.\n]{0,60}(?:kể|tính)\s*cả\s+ngày\s*(?:nhận|đầu)", answer, re.I)
    if distance and inclusive and int(distance[1]) >= 0 and int(inclusive[1]) != int(distance[1]) + 1:
        return ("Phép đếm ngày trong answer mâu thuẫn. " + facts +
                ". Nếu đếm gồm cả hai ngày thì cộng thêm một vào khoảng cách lịch; không nói kể cả ngày nhận "
                "rồi dùng kết quả của phép cộng khoảng cách. Quy tắc pháp lý cần nguồn đúng phạm vi, không tự chọn nhãn.")
    for sentence in re.split(r"[.\n]", answer):
        silence = re.search(r"không\s*(?:có\s*)?(?:quy\s*định|nêu|đề\s*cập)[^.;]{0,85}(?:ngày\s*nghỉ|cuối\s*tuần)", sentence, re.I)
        certainty = re.search(r"bất\s*kể|vẫn\s*là|hạn\s*chót|(?:thời\s*hạn[^.;]{0,50})?kết\s*thúc\s*vào", sentence, re.I)
        uncertain = re.search(r"(?:chưa|không)\s*(?:thể\s*)?(?:khẳng\s*định|xác\s*định|chốt)|chưa\s*xác\s*minh", sentence, re.I)
        if silence and certainty and not uncertain:
            return ("Không dùng việc nguồn không nêu ngày nghỉ để chứng minh hạn chót, kể cả khi kết luận "
                    "đứng trước lý do. Nêu thời lượng có nguồn và mốc lịch riêng; nếu chưa có nguồn đúng phạm vi "
                    "cho cách tính ngày đầu/ngày cuối và điều chỉnh ngày nghỉ thì chưa chốt Đúng/Sai về hạn chót. "
                    "Không hỏi người dùng giải thích quy tắc pháp luật.")
    if re.search(r"không\s*(?:có\s*)?(?:quy\s*định|nêu|đề\s*cập)[^.\n]{0,65}ngày\s*nghỉ[^.\n]{0,160}(?:(?:do\s*đó|vì\s*vậy|vẫn)[^.\n]{0,70}(?:ngày\s*cuối|hạn\s*chót)|(?:hạn\s*chót|ngày\s*cuối(?:\s*hạn)?)\s*(?:vẫn\s*)?(?:là|vào))", answer, re.I) and not re.search(r"(?:chưa|không)\s*(?:thể\s*)?(?:khẳng\s*định|xác\s*định|chốt)[^.\n]{0,40}(?:ngày\s*cuối|hạn\s*chót)", answer, re.I):
        return ("Không suy từ một điều luật không nhắc ngày nghỉ thành kết luận chắc chắn về hạn chót. "
                "Tách mốc cộng lịch khỏi hạn sau điều chỉnh; chỉ áp dụng quy tắc ngày nghỉ khi có nguồn đúng quan hệ. "
                "Thiếu nguồn đó thì nêu rõ giới hạn, không khẳng định ngày Chủ nhật chắc chắn vẫn là hạn cuối.")
    return ""


def _answer_calibration_feedback(answer: str, contract_context: str, question: str = "") -> str:
    """Reject observed labor-answer overclaims; never silently weaken or rewrite the answer."""
    calendar_feedback = _calendar_answer_feedback(answer, question, contract_context)
    if calendar_feedback:
        return calendar_feedback
    if not re.search(r"lao\s*động|\bHĐLĐ\b|\bNLĐ\b|\bNSDLĐ\b", contract_context, re.I):
        return ""
    text = re.sub(r"\[([^]]+)\]\([^)]*\)", r"\1", answer).replace("**", "").replace("`", "")
    problems = []
    asks_writing_only = _asks_contract_writing_only(question)
    required_section = False
    for raw, line in zip(answer.splitlines(), text.splitlines()):
        if raw.lstrip().startswith(">"):
            continue
        if re.match(r"^\s*#{1,6}\s", raw) or (raw.strip().startswith("**") and raw.strip().endswith("**")):
            required_section = False
        negated = re.search(r"không\s*(?:bắt\s*buộc|(?:nhất\s*thiết\s*)?phải|cần)\s*(?:phải\s*)?(?:ghi|chép|nêu|tham\s*chiếu)?", line, re.I)
        optional = re.search(r"có\s*thể\s*(?:cân\s*nhắc|bổ\s*sung)|khuyến\s*nghị\s*tùy\s*chọn", line, re.I)
        required_label = re.search(r"(?:bắt\s*buộc\s*(?:ghi|chép|nêu|thể\s*hiện)[^\n]{0,50}hợp\s*đồng|nội\s*dung\s*bắt\s*buộc\s*trong\s*hợp\s*đồng)", line, re.I)
        if required_label:
            required_section = not bool(negated)
        if re.match(r"^\s*[-*]?\s*(?:lưu\s*ý|gợi\s*ý|khuyến\s*nghị|nghĩa\s*vụ\s*khi\s*thực\s*hiện)", line, re.I):
            required_section = False
        procedure = re.search(r"kỷ\s*luật|hòa\s*giải|khiếu\s*nại|quy\s*trình|thủ\s*tục|thời\s*hạn\s*(?:thông\s*báo|báo\s*trước)", line, re.I)
        explicit_requirement = re.search(r"(?:hợp\s*đồng|điều\s*khoản)[^.\n]{0,45}(?:phải|cần|bắt\s*buộc)\s*(?:ghi|chép|nêu|quy\s*định|tham\s*chiếu)", line, re.I)
        if procedure and (required_section or explicit_requirement) and not negated and not optional:
            problems.append("Không xếp thủ tục kỷ luật/hòa giải, quyền khiếu nại hoặc thời hạn thông báo vào mục bắt buộc ghi trong hợp đồng. Phân biệt nội dung chủ yếu theo Điều 21 với nghĩa vụ thực hiện và gợi ý tùy chọn; không biến lưu ý thành yêu cầu bổ sung câu chữ.")
        if asks_writing_only and not negated and re.search(r"(?:bổ\s*sung|ghi|chép)[^.\n]{0,90}\d|\d[^.\n]{0,90}(?:vào|trong)\s*hợp\s*đồng", line, re.I) and _unsupported_revision_quantities("## Gợi ý câu chữ\n" + line, question):
            problems.append("Câu hỏi chỉ hỏi có cần ghi thủ tục/thời hạn trong hợp đồng hay không. Bỏ các ví dụ số ngày, tháng, thời hiệu tự thêm (kể cả lấy từ nguồn); trả lời sự phân biệt nghĩa vụ ghi, nghĩa vụ thực hiện và gợi ý tùy chọn, không tư vấn mốc không được hỏi.")
        notice = re.search(r"báo\s*trước|thông\s*báo\s*chấm\s*dứt", line, re.I)
        quantity = re.search(r"\d+\s*(?:ngày|tháng)", line, re.I)
        generic = re.search(r"(?:thông\s*)?thường(?:\s+là)?|mặc\s*định|hoặc\s*theo\s*thỏa\s*thuận", line, re.I)
        rejected_generalization = re.search(r"không\s*(?:có|thể|nên|được|phải)|chưa\s*(?:đủ|thể)", line, re.I)
        qualified = re.search(r"người\s*lao\s*động|người\s*sử\s*dụng\s*lao\s*động|\bNLĐ\b|\bNSDLĐ\b", line, re.I) and re.search(r"(?:không\s*)?xác\s*định\s*thời\s*hạn", line, re.I)
        mutual = re.search(r"(?:hai\s*bên|thỏa\s*thuận)[^.\n]{0,30}thỏa\s*thuận\s*chấm\s*dứt|hai\s*bên\s*thỏa\s*thuận", line, re.I)
        if notice and quantity and generic and not rejected_generalization and not mutual:
            if not qualified or re.search(r"hoặc\s*theo\s*thỏa\s*thuận", line, re.I):
                problems.append("Không dùng một mốc báo trước thông thường hoặc 'hoặc theo thỏa thuận' làm quy tắc chung. Nếu câu hỏi chỉ hỏi có cần chép thủ tục thì bỏ ví dụ số ngày. Nếu hỏi mốc cụ thể, nêu bên chấm dứt, loại hợp đồng, căn cứ và ngoại lệ theo nguồn; thiếu dữ kiện thì chưa chọn mốc.")
        common_deadline = re.search(r"(?:mốc|thời\s*hạn)\s*chung|cho\s*(?:mọi|tất\s*cả|cả\s*hai)", line, re.I)
        recommends_deadline = re.search(r"chọn|đặt|ghi|dùng|áp\s*dụng|ít\s*nhất|không\s*thấp\s*hơn", line, re.I)
        # A correct conditional table is allowed; a universal recommendation is not.
        if _unresolved_notice_case(question) and common_deadline and recommends_deadline and quantity and not rejected_generalization:
            problems.append("Giả định chưa xác định chủ thể/loại hợp đồng: không chọn/khuyên ghi một mốc ngày chung cho mọi bên. Trả lời không có mốc chung và nêu dữ kiện cần xác định; nếu giải thích mốc thì phải gắn đầy đủ điều kiện.")
        if _unresolved_notice_case(question) and re.search(r"như\s*hợp\s*đồng\s*hiện\s*tại|theo\s*hợp\s*đồng\s*(?:hiện\s*tại|đang\s*mở)", line, re.I):
            problems.append("Không bù chủ thể hoặc loại hợp đồng chưa biết trong giả định bằng dữ kiện của hợp đồng đang mở.")
        agreement = re.search(r"(?:các|hai)\s*bên|mọi\s*thỏa\s*thuận|bất\s*kỳ\s*thỏa\s*thuận", line, re.I)
        agreement_floor = re.search(r"thỏa\s*thuận[^.\n]{0,70}(?:chỉ[^.\n]{0,20}dài\s*hơn|không[^.\n]{0,20}(?:giảm|rút\s*ngắn|ngắn\s*hơn))|chỉ[^.\n]{0,20}thỏa\s*thuận[^.\n]{0,30}dài\s*hơn|không\s*(?:được\s*)?(?:quy\s*định|thỏa\s*thuận)[^.\n]{0,35}ngắn\s*hơn", line, re.I)
        if (agreement or _unresolved_notice_case(question)) and agreement_floor and not re.search(r"không\s*(?:thể\s*)?(?:kết\s*luận|suy\s*ra)|không\s*nên\s*khẳng\s*định|không\s*có[^.\n]{0,25}quy\s*tắc", line, re.I):
            problems.append("Không suy ra một quy tắc chung rằng các bên chỉ được thỏa thuận thời hạn dài hơn hoặc mọi thỏa thuận rút ngắn đều bị cấm. Tách nghĩa vụ báo trước khi đơn phương khỏi thỏa thuận chấm dứt và quyền miễn nghĩa vụ trong trường hợp áp dụng; không khẳng định ngoài nguồn/dữ kiện.")
        employee_question = re.search(r"tôi\s*là\s*(?:người\s*lao\s*động|NLĐ)", question, re.I)
        employer_question = re.search(r"tôi\s*là\s*(?:người\s*sử\s*dụng\s*lao\s*động|NSDLĐ)", question, re.I)
        notice_sufficiency = employer_question and re.search(r"chỉ\s*(?:vì\s*)?không\s*muốn", question, re.I)
        overbroad_employer_duty = re.search(r"(?:phải|cần)[^.\n]{0,100}(?:báo|thông)[^.\n]{0,25}45\s*ngày|thỏa\s*thuận[^.\n]{0,80}(?:phải|cần)[^.\n]{0,40}văn\s*bản", line, re.I)
        if notice_sufficiency and overbroad_employer_duty and not re.search(r"ngoại\s*lệ|trừ|không\s*(?:phải|cần)|điểm\s*[abcđg]", line, re.I):
            problems.append("Chưa xác định căn cứ chấm dứt nên chưa kết luận thêm nghĩa vụ về mốc ngày hoặc hình thức. Chỉ trả lời báo trước không tự tạo quyền chấm dứt; lý do không muốn thuê tiếp chưa đủ, cần căn cứ và đáp ứng điều kiện tại Điều 36 [Lx]. Bỏ phần hướng dẫn thủ tục và thỏa thuận bằng văn bản.")
        if employer_question and re.search(r"Điều\s*36", answer, re.I) and re.search(r"vi\s*phạm\s*nghiêm\s*trọng", line, re.I) and not re.search(r"không\s*(?:phải|thể|được)|chưa\s*đủ", line, re.I):
            problems.append("Viết lại answer chỉ hai câu: Báo trước không tự tạo quyền chấm dứt. Lý do chỉ không muốn thuê tiếp chưa đủ; phải có căn cứ và đáp ứng điều kiện tại Điều 36 trong nguồn [Lx]. proposals=[]. Chỉ dẫn nguồn và kết luận này, bỏ toàn bộ danh sách/ví dụ căn cứ, thời hạn và khuyến nghị.")
        written_requirement = re.search(r"(?:(?:thông\s*báo|báo\s*trước)[^.\n]{0,35}(?:phải|bắt\s*buộc)|(?:phải|bắt\s*buộc)[^.\n]{0,35}(?:thông\s*báo|báo\s*trước))[^.\n]{0,25}(?:văn\s*bản|ký\s*nhận)", line, re.I)
        if employee_question and written_requirement and not negated and not optional:
            problems.append("Với NLĐ đơn phương chấm dứt theo Điều 35, không tự thêm điều kiện bắt buộc thông báo bằng văn bản/ký nhận khi nguồn chỉ quy định báo trước. Phân biệt điều kiện luật định với khuyến nghị lưu chứng cứ.")
        refers_to_law = re.search(r"theo[^.\n]{0,50}(?:pháp\s*luật|Bộ\s*luật)", question, re.I)
        if refers_to_law and re.search(r"mất\s*tính\s*ràng\s*buộc", line, re.I) and not re.search(r"không[^.\n]{0,30}mất|không\s*(?:thể|nên)\s*(?:suy|kết)", line, re.I):
            problems.append("Không coi dẫn chiếu pháp luật hoặc không chép toàn bộ thủ tục là mất tính ràng buộc. Chỉ nêu lỗi câu chữ thực sự mâu thuẫn/thiếu điều kiện theo nguồn; tách nghĩa vụ thực hiện khỏi nội dung bắt buộc ghi. Nếu chưa thấy lỗi thì nêu giới hạn, không ép bổ sung câu chữ.")
        if re.search(r"hoàn\s*toàn\s*hợp\s*pháp|không\s*còn\s*vi\s*phạm\s*pháp\s*luật\s*hiện\s*hành", line, re.I) and not re.search(r"không\s*thể|chưa\s*thể|không\s*khẳng\s*định", line, re.I):
            problems.append("Chỉ nêu kết quả trong phạm vi câu chữ, nguồn và dữ kiện đã đối chiếu; không bảo đảm toàn bộ hợp đồng hoàn toàn hợp pháp.")
    return "\n".join(dict.fromkeys(problems))

def _calendar_facts(question: str) -> str:
    """Supply calendar facts, never a legal deadline or a benchmark conclusion."""
    days = ("Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ nhật")
    facts, dates = [], []
    for value in dict.fromkeys(re.findall(r"(?<!\d)\d{1,2}/\d{1,2}/\d{4}(?!\d)", question)):
        try:
            day = datetime.strptime(value, "%d/%m/%Y").date()
        except ValueError:
            continue
        facts.append(f"{value}: {days[day.weekday()]}")
        dates.append((value, day))
        if len(facts) == 8:
            break
    if len(dates) == 2:
        facts.append(f"Khoảng cách lịch {dates[0][0]} → {dates[1][0]}: {(dates[1][1] - dates[0][1]).days} ngày; chưa xác định quy tắc pháp lý tính hạn")
    return "; ".join(facts)


def _asks_user_for_legal_rule(text: str) -> bool:
    """Law lookup/interpretation is the assistant's job, distinct from missing case facts."""
    if re.search(r"(?:bản|nội\s*dung)\s+(?:quyết\s*định|giấy\s*hẹn|hợp\s*đồng|thông\s*báo)", text, re.I):
        return False
    return bool(re.search(
        r"(?:cung\s*cấp|gửi|nêu|cho\s*biết)[^?\n]{0,80}(?:điều\s*luật|quy\s*định\s*pháp\s*luật|căn\s*cứ\s*pháp\s*lý)|"
        r"có\s*áp\s*dụng[^?\n]{0,50}quy\s*tắc[^?\n]{0,50}(?:ngày\s*nghỉ|thời\s*hạn)|"
        r"ngày\s*(?:nhận|nộp)[^?\n]{0,60}(?:có\s*được\s*)?tính\s*vào\s*(?:thời\s*hạn|hạn)|"
        r"(?:thời\s*hạn|tính)[^?\n]{0,90}(?:bao\s*gồm|kể\s*cả|tính\s*cả)[^?\n]{0,35}ngày\s*(?:nhận|nộp)|"
        r"ngày\s*đầu\s*tiên\s*tính[^?\n]{0,70}ngày\s*nhận[^?\n]{0,60}hay\s*ngày\s*kế\s*tiếp",
        text, re.I,
    ))


async def _generate_node(state: QAState) -> dict:
    question = state["messages"][-1].content
    attempts = state.get("generate_attempts", 0) + 1
    revision = state.get("_revision_context", "")
    if revision.startswith("Bản sửa đã gợi ý"):
        # Keep the deictic question separate so the proposal ends with its actual wording.
        revision = revision.split("\n\nYêu cầu tiếp theo của người dùng:", 1)[0]

    # "Memory" fed to the LLM: prior turns trimmed to a token budget, keeping the most
    # recent ones — the current question (last message) is excluded here since it's
    # injected separately below, augmented with this turn's retrieved RAG context.
    history = trim_messages(
        _revision_messages(state)[:-1],
        max_tokens=_MAX_HISTORY_TOKENS,
        token_counter="approximate",
        strategy="last",
    )
    if state.get("_revision_context"):
        # The proposal/follow-up is already supplied explicitly; old AI verdicts must not bias a fresh review.
        history = []

    human_content = QA_HUMAN_TEMPLATE.format(
        contract_context=fence(state.get("_contract_context", "Không có dữ liệu hợp đồng liên quan.")),
        legal_context=state.get("_legal_context", "Không có dữ liệu pháp luật liên quan."),
        # Memory holds earlier answers built from the contract: an injection could persist through it.
        long_term_memory=fence(state.get("_long_term_memory") or "Không có ký ức nào từ các phiên trước."),
        question=question + "\n\n" + fence(revision) if revision else question,
    )
    period_commitments = _positive_period_commitments(state.get('_contract_context') or '')
    if period_commitments:
        human_content += ("\n## Đọc phạm vi cam kết trước khi kết luận\n" + fence("\n".join(period_commitments)) +
                          "\nTách việc cam kết thực hiện trong giai đoạn được nêu khỏi việc miễn/ngừng nghĩa vụ "
                          "sau giai đoạn đó. Muốn kết luận giới hạn trái luật, phải có câu loại trừ thực sự trong "
                          "hợp đồng; không thêm từ chỉ, sau đó ngừng hoặc thời gian chờ vào nguyên văn. "
                          "Vẫn kiểm tra riêng mức đóng, đối tượng, thời điểm bắt đầu và mọi điều kiện thực sự có. "
                          "Nếu còn mơ hồ thì nêu đúng giới hạn, không tự đổi thành phù hợp.")
    if state.get("_whole_contract"):
        human_content += "\n" + QA_WHOLE_CONTRACT_NOTE
    collaboration = state.get("collaboration") or {}
    reference_draft = bool(collaboration and not collaboration.get('review_only') and not revision and _requests_references_only(question) and re.search(r"soạn|viết|đề\s*xuất|sửa|bổ\s*sung", question, re.I))
    if collaboration:
        human_content += "\n## Ngữ cảnh báo cáo và phiên bản hiện tại\n" + fence(json.dumps(collaboration.get("report_context") or {}, ensure_ascii=False))
    system_content = QA_SYSTEM_PROMPT
    if state.get('_general_question'):
        system_content += '\n' + QA_GENERAL_ANSWER_NOTE
        calendar = _calendar_facts(question)
        if calendar:
            human_content += ("\n## Dữ kiện lịch tính bằng thư viện chuẩn\n" + calendar +
                              "\nĐây chỉ là dữ kiện lịch, không phải kết luận pháp luật. Việc có tính ngày nhận "
                              "vào thời hạn hay không cũng cần nguồn đúng quan hệ, không tự mặc định ngày nhận là ngày thứ nhất. "
                              "Nếu tính hạn chót, "
                              "kiểm điều chỉnh ngày nghỉ theo nguồn và phạm vi áp dụng; "
                              "không bỏ quy tắc ngày cuối kỳ hoặc đồng nhất mốc cộng lịch với hạn chót. "
                              "Nếu nguồn chỉ xác định độ dài mà chưa xác minh quy tắc xử lý ngày nghỉ, "
                              "nêu rõ mốc cộng lịch và giới hạn về hạn sau điều chỉnh; "
                              "không suy từ một Điều không nhắc ngày nghỉ thành chắc chắn Chủ nhật vẫn là hạn cuối.")
    if state.get('as_of_date'):
        system_content += '\nMốc pháp luật cần đối chiếu: ' + state['as_of_date'] + '. Không áp dụng sớm văn bản chưa có hiệu lực tại mốc này.'
    if state.get("_revision_context"):
        system_content = QA_REVISION_SYSTEM_PROMPT
        if state["_revision_context"].startswith("Bản sửa đã gợi ý"):
            system_content += "\nLượt này hệ thống đã xác định được nguyên văn bản sửa được người dùng nhắc tới. " \
                "Trả needs_clarification=false, clarification_question=null và đánh giá câu chữ đó trong answer. " \
                "Nếu thiếu dữ kiện áp dụng, nêu giới hạn trong đánh giá; không hỏi gửi lại bản sửa."
        human_content += "\n## Nội dung đề xuất cần kiểm tra\n" + fence(revision)
        if state.get("_revision_feedback"):
            if state["_revision_feedback"].startswith("Câu chữ bản sửa đã có"):
                system_content += "\n" + state["_revision_feedback"]
            else:
                system_content += "\nBản nháp trước đã thêm ngưỡng không có trong nguồn/dữ kiện. Viết lại toàn bộ câu trả lời; " \
                "mục Gợi ý câu chữ chỉ viết một câu thay thế tối thiểu, không đưa ví dụ số lần vi phạm. " \
                "Bỏ các ngưỡng sau, không thay bằng ngưỡng tự đặt khác:\n" + fence(state["_revision_feedback"])
    if collaboration:
        side = {"party_a": "bên A", "party_b": "bên B", "neutral": "trung lập"}.get(collaboration.get("perspective"), "trung lập")
        if reference_draft:
            system_content = QA_REFERENCE_DRAFT_SYSTEM_PROMPT.format(side=side)
        else:
            system_content += QA_COLLABORATION_NOTE.format(side=side)
        if collaboration.get('review_only'):
            system_content += "\nLượt này chỉ đánh giá chính câu chữ người dùng đã biên tập. Trả proposals=[]; không viết lại hoặc tự chọn một bản thay thế."
    if collaboration and state.get("_collaboration_feedback"):
        system_content += "\nSửa lỗi đầu ra bản nháp trước: " + fence(state["_collaboration_feedback"])
    if collaboration and state.get("_revision_feedback"):
        system_content += "\nBản nháp trước bị từ chối vì tự đặt mức tiền/thời hạn. Không thêm ngưỡng chưa có dữ kiện: " + fence(state['_revision_feedback'])
    if state.get("_answer_feedback"):
        system_content += "\nBản nháp trước diễn đạt quá mức; viết lại toàn bộ câu trả lời:\n" + fence(state["_answer_feedback"])
    focused_note = "" if state.get("_revision_context") or collaboration.get("review_only") else _focused_answer_note(question)
    if focused_note:
        system_content += "\n## Yêu cầu riêng của lượt này (ưu tiên về phạm vi và bố cục)\n" + focused_note
        # Keep the turn's scope next to the question after the potentially long retrieved texts.
        human_content += "\n## Phạm vi trả lời của lượt này\n" + focused_note + "\nGiữ schema JSON, proposals=[] khi chỉ giải thích; gắn [Lx] đúng nguồn cho mỗi căn cứ thực sự dùng."
    if state.get("_answer_feedback"):
        human_content += "\n## Lỗi bản nháp cần sửa\n" + fence(state["_answer_feedback"])
    if collaboration and state.get('_collaboration_feedback'):
        human_content += "\n## Yêu cầu sửa bản soạn\n" + fence(state['_collaboration_feedback'])
    if collaboration.get('review_only'):
        review_note = "Đây là kiểm tra chính câu chữ đã chọn, không soạn phương án khác. answer chỉ ba gạch đầu dòng: (1) điểm thực sự mâu thuẫn hoặc thiếu điều kiện luật định, trích đúng câu và nguồn; nếu chưa thấy thì nói chưa thấy trong phạm vi đã đối chiếu; (2) nghĩa vụ khi thực hiện, giữ đủ điều kiện/ngoại lệ và nêu rõ không bắt buộc chép lại; (3) giới hạn dữ kiện hoặc mâu thuẫn liên quan có căn cứ. Không xem việc chỉ dẫn chiếu pháp luật hoặc không liệt kê hình thức/thủ tục là mất tính ràng buộc hoặc tự nó tạo rủi ro vi phạm. Không tạo danh sách thiếu sót do chưa chép luật. Không mở mục Gợi ý câu chữ; proposals=[]. Nguồn [Lx] đặt ngay sau nhận định tương ứng."
        system_content += "\n## Phạm vi kiểm tra được ưu tiên\n" + review_note
        human_content += "\n## Phạm vi kiểm tra chính câu chữ đã chọn\n" + review_note
    if reference_draft:
        human_content += "\n## Độ chi tiết bản soạn\nrevised_text chỉ gồm tiêu đề Điều, câu giữ điều cấm/quyền mà câu hỏi yêu cầu, và câu dẫn chiếu CHUNG, ví dụ: Các nội dung còn lại thực hiện theo quy định pháp luật áp dụng. Không liệt kê số Điều cho câu dẫn chiếu chung; từng Điều trong nguồn chỉ được dùng đúng nội dung trong answer. Không liệt kê các hình thức, ví dụ hoặc mô tả từng bước, kể cả trong ngoặc. answer giải thích ngắn vì sao rút gọn và dẫn nguồn [Lx]; toàn văn chỉ đặt trong proposals."
    prompt_messages = [SystemMessage(content=system_content), *history, HumanMessage(content=human_content)]

    key_used = active_api_key()
    chat_model = get_chat_model(state.get("provider", DEFAULT_PROVIDER), json_mode=True)
    try:
        raw = await ainvoke_masked(chat_model, prompt_messages)
    except Exception as exc:
        logger.error("LLM invoke failed for contract %s, attempt %s: %s", state["contract_id"], attempts, exc)
        # When the key itself is the problem (per-day quota, no access to the model) the
        # graph retry is pointless on it; move to the next key before retrying.
        rotate_api_key_on_key_failure(exc, key_used)
        return {"generate_attempts": attempts, "_parse_ok": False}
    result = parse_json_object(raw)
    if result is None:
        # Graph-level retry loop handles the retry; do NOT append a message yet so the
        # failed attempt stays out of the persistent history.
        logger.error("QA parse failed for contract %s, attempt %s (graph will retry)", state["contract_id"], attempts)
        return {"generate_attempts": attempts, "_parse_ok": False}

    if result.get("needs_clarification"):
        clarification = (result.get("clarification_question") or "").strip() or _GENERATION_FAILED_ANSWER
        if state.get("_general_question") and _asks_user_for_legal_rule(clarification):
            return {
                "generate_attempts": attempts, "_parse_ok": False,
                "_answer_feedback": "Không hỏi người dùng cung cấp hoặc giải thích quy tắc pháp luật. "
                "Dữ kiện sự việc đã có phải được giữ nguyên. Trả needs_clarification=false, answer nêu phần "
                "đã đối chiếu được từ nguồn và giới hạn pháp lý còn thiếu. Không tự chốt một quy tắc ngoài nguồn "
                "và không chọn Đúng/Sai chỉ để hoàn tất câu trả lời. Phân biệt mốc cộng lịch với hạn sau điều chỉnh.",
            }
        if state.get("_revision_context", "").startswith("Bản sửa đã gợi ý") and re.search(
            r"(?:cung\s*cấp|gửi).{0,80}(?:nội\s*dung|câu\s*chữ|bản\s*sửa)", clarification, re.I | re.S,
        ):
            return {
                "generate_attempts": attempts, "_parse_ok": False,
                "_revision_feedback": "Câu chữ bản sửa đã có trong Nội dung đề xuất cần kiểm tra. "
                "Bản nháp vừa hỏi gửi lại nội dung là sai. Hãy trích đúng bản đó và đánh giá theo nguồn đã truy hồi; "
                "không hỏi gửi lại câu chữ. Nếu còn thiếu dữ kiện khác, nêu rõ giới hạn khi đánh giá.",
            }
        ai_message = AIMessage(
            content=clarification,
            additional_kwargs={"source_clauses": [], "needs_clarification": True, "created_at": _now_iso(), "version_id": (state.get("collaboration") or {}).get("version_id")},
        )
        return {
            "messages": [ai_message],
            "source_clauses": [],
            "needs_clarification": True,
            "generate_attempts": attempts,
            "_parse_ok": True,
        }

    answer = (result.get("answer") or "").strip() or _GENERATION_FAILED_ANSWER
    verified, citation_issues = [], []
    linked_answer = _linked_legal_citations(answer, state.get("_legal_evidence") or [], result.get("cited_legal_sources"), verified, citation_issues)
    citation_feedback = ''
    if citation_issues:
        available = '; '.join(f"L{i}: Điều {source.get('article')} ({source.get('doc_number')})" for i, source in enumerate(state.get('_legal_evidence') or [],1))
        citation_feedback = 'Sửa trích dẫn trước khi trả lời. Mỗi Điều luật đặt mã nguồn tương ứng ngay sau, ví dụ Điều N [Lx]. Không viện dẫn Điều ngoài ngữ cảnh; thiếu nguồn thì nêu giới hạn, không giả lập nguồn. ' + '; '.join(citation_issues) + '\nNguồn có trong lượt này: ' + available

    # Don't trust the model's self-reported citations blindly: only keep clause numbers
    # that actually came back from retrieval, so a hallucinated "Điều 99" can't slip through.
    if collaboration:
        proposals = result.get('proposals')
        answer_text = str(result.get('answer') or '')
        leaked = re.search(r'(?i)\b(?:kind|clause_number|revised_text|after_clause|rationale)\s*[":]', answer_text)
        drafting = re.search(r'(?i)(?:đề\s*xuất|soạn|viết).{0,50}(?:toàn\s*văn|câu\s*chữ|điều\s*khoản)', question)
        if leaked or not isinstance(proposals,list) or (drafting and not proposals and not collaboration.get('review_only')):
            return {'generate_attempts':attempts, '_parse_ok':False, '_collaboration_feedback':'Trả proposals ở cấp cao nhất của JSON, không viết các trường kỹ thuật trong answer. Khi được yêu cầu soạn toàn văn Điều, đặt câu chữ vào revised_text trong proposals; answer chỉ giải thích ngắn gọn. Nếu không đủ dữ kiện thì hỏi làm rõ.'}
        draft_issues = [citation_feedback] if citation_feedback else []
        for proposal in proposals:
            if not isinstance(proposal, dict):
                continue
            wording = str(proposal.get('revised_text') or '')
            if re.search(r"[\[【(]\s*L\s*\d+|(?:tham\s*chiếu|nguồn)\s*:\s*L\s*\d+", wording, re.I):
                draft_issues.append('revised_text là văn bản hợp đồng có thể áp dụng: bỏ mã nguồn Lx và chú thích tham chiếu. Dẫn Điều luật bình thường trong câu chữ; mã nguồn [Lx] chỉ đặt trong answer để giải thích.')
            if wording.strip() and re.sub(r"\s+", " ", wording.replace('**','')).strip() in re.sub(r"\s+", " ", answer_text.replace('**','')).strip():
                draft_issues.append('answer đang lặp toàn văn revised_text. Giữ toàn văn chỉ trong proposals; answer giải thích ngắn lý do và căn cứ [Lx], không bắt đầu bằng tiêu đề Điều hợp đồng hoặc chép các khoản của bản soạn.')
            references_only = _requests_references_only(question)
            # shortcut: observed enumeration cues; extend only with reviewed failures.
            details = re.findall(r"bao\s*gồm|trong\s*đó|cụ\s*thể\s*:|ví\s*dụ\s*:|khiển\s*trách|cách\s*chức|chứng\s*minh\s*lỗi|ghi\s*(?:thành\s*)?biên\s*bản", wording, re.I)
            if references_only and any(detail.casefold() not in question.casefold() for detail in details):
                draft_issues.append('Người dùng chỉ yêu cầu dẫn chiếu luật cho các hình thức/căn cứ/thủ tục. Viết revised_text tối thiểu: giữ điều cấm/quyền đã yêu cầu, các phần còn lại chỉ dẫn chiếu Điều luật. Bỏ liệt kê hình thức và mô tả từng bước; không chép nghĩa vụ trong nguồn sang hợp đồng.')
        if draft_issues:
            return {'generate_attempts':attempts, '_parse_ok':False, '_collaboration_feedback':'\n'.join(dict.fromkeys(draft_issues))}
    if citation_feedback:
        return {'generate_attempts':attempts, '_parse_ok':False, '_answer_feedback':citation_feedback}
    valid_clause_numbers = set(state.get("_valid_clause_numbers") or [])
    cited_clauses = result.get("cited_clauses") or []
    verified_clauses = _verified_contract_citations(cited_clauses, valid_clause_numbers)
    dropped = [str(c) for c in cited_clauses if str(c).strip() not in verified_clauses] if isinstance(cited_clauses, list) else []
    if dropped:
        logger.error(
            "Contract %s: dropped unverifiable cited clause(s) %s; retrieved clauses=%s; whole_contract=%s",
            state['contract_id'], dropped, sorted(valid_clause_numbers, key=str), bool(state.get('_whole_contract')),
        )

    period_feedback = _period_answer_feedback(answer, state.get('_contract_context') or '')
    answer_feedback = period_feedback or _answer_calibration_feedback(answer, (state.get('_contract_context') or '') + '\n' + (state.get('_legal_context') or ''), question)
    if answer_feedback:
        return {'generate_attempts':attempts, '_parse_ok':False, '_answer_feedback':answer_feedback}
    if state.get("_revision_context"):
        unsupported = _unsupported_revision_quantities(
            answer, state["_revision_context"] + "\n" + (state.get("_legal_context") or ""),
        )
        if unsupported:
            logger.warning("QA revision suggestion rejected: unsupported quantities, attempt %s", attempts)
            return {"generate_attempts": attempts, "_parse_ok": False, "_revision_feedback": "; ".join(unsupported)}
    if collaboration:
        proposal_text = "\n".join(str(p.get('revised_text') or '') for p in (result.get('proposals') or [])[:8] if isinstance(p,dict)) if isinstance(result.get('proposals'),list) else ''
        unsupported = _unsupported_revision_quantities("## Gợi ý câu chữ\n" + proposal_text, question + '\n' + state.get('_contract_context','') + '\n' + state.get('_legal_context',''))
        if unsupported:
            return {'generate_attempts':attempts, '_parse_ok':False, '_revision_feedback':'; '.join(unsupported)}
        explicit_no_numbers = re.search(r'(?i)không.{0,60}(?:chép|ngưỡng\s*số)', question) and (_requests_references_only(question) or re.search(r'(?i)kể\s*cả\s*từ\s*luật', question))
        if explicit_no_numbers:
            unwanted = _unsupported_revision_quantities("## Gợi ý câu chữ\n" + proposal_text, question)
            if unwanted:
                return {'generate_attempts':attempts, '_parse_ok':False, '_collaboration_feedback':'Người dùng yêu cầu chỉ dẫn chiếu luật, không chép ngưỡng số kể cả từ luật. Trong revised_text, bỏ các mức sau và dùng dẫn chiếu pháp luật thay thế: ' + '; '.join(unwanted)}
    answer = linked_answer
    ai_message = AIMessage(
        content=answer,
        additional_kwargs={"source_clauses": verified_clauses, "needs_clarification": False, "created_at": _now_iso(),
            "legal_sources": verified, "proposals": result.get("proposals") if isinstance(result.get("proposals"), list) else [],
            "version_id": collaboration.get("version_id"), "report_context": collaboration.get("report_context"),
            "message_id": str(uuid4())},
    )
    return {
        "messages": [ai_message],
        "source_clauses": verified_clauses,
        "needs_clarification": False,
        "generate_attempts": attempts,
        "_parse_ok": True,
    }


async def _refusal_node(state: QAState) -> dict:
    ai_message = AIMessage(
        content=_NO_CONTEXT_ANSWER,
        additional_kwargs={"source_clauses": [], "needs_clarification": False, "created_at": _now_iso()},
    )
    return {"messages": [ai_message], "source_clauses": [], "needs_clarification": False}


async def _remember_node(state: QAState) -> dict:
    """Persist the successful Q&A pair into the cross-thread long-term memory store.

    Only runs after a successfully parsed answer (never after a clarification or a
    failed retry). save_qa_memory is resilient, so a store hiccup cannot break QA.
    """
    if not state.get("_parse_ok"):
        return {}
    messages = state["messages"]
    question = next(
        (m.content for m in reversed(messages) if isinstance(m, HumanMessage)),
        "",
    )
    last = messages[-1]
    if isinstance(last, AIMessage) and not last.additional_kwargs.get("needs_clarification"):
        await save_qa_memory(
            _memory_id(state),
            question,
            last.content,
            last.additional_kwargs.get("source_clauses", []),
        )
    return {}


async def _finalize_node(state: QAState) -> dict:
    """Terminal for the generate branch: no-op on success, else emit the
    generation-failed answer once the graph-level retry budget is exhausted."""
    if state.get("_parse_ok"):
        return {}
    ai_message = AIMessage(
        content=_GENERATION_FAILED_ANSWER,
        additional_kwargs={"source_clauses": [], "needs_clarification": False, "created_at": _now_iso()},
    )
    return {"messages": [ai_message], "source_clauses": [], "needs_clarification": False}


_graph_builder = StateGraph(QAState)
_graph_builder.add_node("retrieve", _retrieve_node)
_graph_builder.add_node("rewrite", _rewrite_query_node)
_graph_builder.add_node("generate", _generate_node)
_graph_builder.add_node("refusal", _refusal_node)
_graph_builder.add_node("remember", _remember_node)
_graph_builder.add_node("finalize", _finalize_node)
_graph_builder.add_edge(START, "retrieve")
_graph_builder.add_conditional_edges(
    "retrieve", _route_after_retrieve, {"generate": "generate", "rewrite": "rewrite", "refusal": "refusal"}
)
_graph_builder.add_edge("rewrite", "retrieve")
_graph_builder.add_conditional_edges(
    "generate", _route_after_generate, {"generate": "generate", "remember": "remember", "finalize": "finalize"}
)
_graph_builder.add_edge("refusal", END)
_graph_builder.add_edge("remember", END)
_graph_builder.add_edge("finalize", END)

_compiled_graph = None


def _get_graph():
    global _compiled_graph
    if _compiled_graph is None:
        # Deferred: the checkpointer's connection pool is only opened during app startup
        # (needs a running event loop), so the graph can't be compiled at import time.
        _compiled_graph = _graph_builder.compile(checkpointer=get_checkpointer())
    return _compiled_graph


def _qa_input(
    question: str, contract_id: str, provider: str, as_of_date: str | None = None, context: dict | None = None
) -> dict:
    """Fresh per-turn input. Resets transient bookkeeping so a prior turn's attempt
    counters/scores can't leak into this invocation (the thread checkpointer persists
    them between turns)."""
    return {
        "messages": [HumanMessage(content=question, additional_kwargs={"version_id": (context or {}).get("version_id"), "report_context": (context or {}).get("report_context")})],
        "collaboration": context or {},
        "contract_id": contract_id,
        "provider": provider,
        "query": question,
        "attempts": 0,
        "generate_attempts": 0,
        "source_clauses": [],
        "needs_clarification": False,
        "_has_context": False,
        "_max_score": None,
        "_parse_ok": False,
        "_long_term_memory": "",
        "_legal_evidence": [],
        "_contract_context": "",
        "_legal_context": "",
        "_whole_contract": False,
        "_revision_context": "",
        "_revision_feedback": "",
        "_collaboration_feedback": "",
        "_answer_feedback": "",
        "_general_query_plan": None,
        "_general_question": False,
        "as_of_date": as_of_date,
    }


def _qa_config(contract_id: str, checkpoint_id: str | None = None) -> dict:
    configurable: dict = {"thread_id": contract_id}
    if checkpoint_id:
        # Time travel: fork the conversation from a past checkpoint so the next
        # question resumes from that exact state instead of the current head.
        configurable["checkpoint_id"] = checkpoint_id
    return {"recursion_limit": 40, "configurable": configurable}


async def answer_question(
    question: str,
    contract_id: str,
    provider: str = DEFAULT_PROVIDER,
    checkpoint_id: str | None = None,
    as_of_date: str | None = None,
    context: dict | None = None,
) -> ChatResponse:
    graph = _get_graph()
    result = await graph.ainvoke(
        _qa_input(question, contract_id, provider, as_of_date, context),
        config=_qa_config((context or {}).get("thread_id") or contract_id, checkpoint_id),
    )
    meta = result["messages"][-1].additional_kwargs
    return ChatResponse(
        **{k: meta.get(k) for k in ("legal_sources", "proposals", "version_id", "report_context", "message_id") if meta.get(k) is not None},
        answer=result["messages"][-1].content,
        source_clauses=result.get("source_clauses", []),
        contract_id=contract_id,
        needs_clarification=result.get("needs_clarification", False),
    )


_STEP_LABELS = {
    "retrieve": "Đang truy hồi dữ liệu hợp đồng & pháp luật",
    "rewrite": "Viết lại truy vấn để tìm chính xác hơn",
    "generate": "Đang tạo câu trả lời",
    "refusal": "Không đủ căn cứ — chuẩn bị câu trả lời",
    "remember": "Ghi nhớ câu hỏi & câu trả lời",
    "finalize": "Hoàn tất",
}


async def stream_answer_events(
    question: str,
    contract_id: str,
    provider: str = DEFAULT_PROVIDER,
    checkpoint_id: str | None = None,
    context: dict | None = None,
) -> AsyncGenerator[str, None]:
    """SSE frames for the QA graph run.

    Emits a `step` event as each node completes (progressive feedback without a
    second LLM call) and a final `done` event carrying the parsed answer plus
    verified citations. Token-level streaming is intentionally avoided because the
    model's output is a JSON envelope — streaming raw tokens would show the JSON
    structure instead of the prose answer.
    """
    graph = _get_graph()
    async for update in graph.astream(
        _qa_input(question, contract_id, provider, context=context),
        config=_qa_config((context or {}).get("thread_id") or contract_id, checkpoint_id),
        stream_mode="updates",
    ):
        for node in update:
            label = _STEP_LABELS.get(node, f"Đang xử lý ({node})")
            yield f"event: step\ndata: {json.dumps({'node': node, 'label': label}, ensure_ascii=False)}\n\n"

    snapshot = await graph.aget_state({"configurable": {"thread_id": (context or {}).get("thread_id") or contract_id}})
    messages = snapshot.values.get("messages", []) if snapshot and snapshot.values else []
    final = {"answer": "", "source_clauses": [], "needs_clarification": False}
    for msg in reversed(messages):
        if isinstance(msg, AIMessage):
            meta = msg.additional_kwargs or {}
            final = {
                **{k: meta[k] for k in ("legal_sources", "proposals", "version_id", "report_context", "message_id") if k in meta},
                "answer": msg.content,
                "source_clauses": meta.get("source_clauses", []),
                "needs_clarification": meta.get("needs_clarification", False),
            }
            break
    yield f"event: done\ndata: {json.dumps(final, ensure_ascii=False)}\n\n"

    if final["answer"] == _GENERATION_FAILED_ANSWER:
        yield f"event: error\ndata: {json.dumps({'message': _GENERATION_FAILED_ANSWER, 'recoverable': True}, ensure_ascii=False)}\n\n"


async def get_state_history(contract_id: str, thread_id: str | None = None) -> list[dict]:
    """Time-travel debug view: every persisted checkpoint of the chat thread,
    newest-first, with the final message/answer produced at that point."""
    graph = _get_graph()
    config = {"configurable": {"thread_id": thread_id or contract_id}}
    out: list[dict] = []
    async for state in graph.aget_state_history(config):
        messages = state.values.get("messages", [])
        last = messages[-1] if messages else None
        is_ai = isinstance(last, AIMessage)
        out.append(
            {
                "checkpoint_id": state.config.get("configurable", {}).get("checkpoint_id"),
                "next": list(state.next) if state.next else [],
                "message_count": len(messages),
                "answer": last.content if is_ai else "",
                "source_clauses": last.additional_kwargs.get("source_clauses", []) if is_ai else [],
                "needs_clarification": last.additional_kwargs.get("needs_clarification", False) if is_ai else False,
            }
        )
    return out


async def rewind_state(contract_id: str, checkpoint_id: str, thread_id: str | None = None) -> dict:
    """Validate a checkpoint belongs to this thread and return its snapshot.

    Callers pass the returned checkpoint_id into a subsequent answer_question to
    actually resume from it (LangGraph forks a new branch at that snapshot).
    """
    states = await get_state_history(contract_id, thread_id)
    for state in states:
        if state["checkpoint_id"] == checkpoint_id:
            return {**state, "contract_id": contract_id}
    raise NotFoundError(f"checkpoint {checkpoint_id} not found for contract {contract_id}")


async def get_conversation_history(contract_id: str, thread_id: str | None = None) -> list[ChatHistoryItem]:
    """Reconstruct the UI-facing history (question/answer pairs) from the checkpointer's
    persisted message list — the "History" side of the memory-vs-history distinction,
    as opposed to the trimmed "Memory" that _generate_node feeds back to the LLM.
    """
    graph = _get_graph()
    snapshot = await graph.aget_state({"configurable": {"thread_id": thread_id or contract_id}})
    messages = snapshot.values.get("messages", []) if snapshot and snapshot.values else []

    items: list[ChatHistoryItem] = []
    pending_meta = {}
    pending_question: str | None = None
    for msg in messages:
        if isinstance(msg, HumanMessage):
            pending_question = msg.content
            pending_meta = msg.additional_kwargs or {}
        elif isinstance(msg, AIMessage) and pending_question is not None:
            meta = msg.additional_kwargs
            items.append(ChatHistoryItem(
                **{k: meta[k] for k in ("legal_sources", "proposals", "message_id") if k in meta},
                version_id=meta.get("version_id") or pending_meta.get("version_id"),
                report_context=meta.get("report_context") or pending_meta.get("report_context"),
                question=pending_question,
                answer=msg.content,
                source_clauses=meta.get("source_clauses", []),
                needs_clarification=meta.get("needs_clarification", False),
                created_at=meta.get("created_at", ""),
            ))
            pending_question = None
    return items
