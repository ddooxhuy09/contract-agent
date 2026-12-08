"""LLM helpers — Gemini via LangChain, with respectful 429 backoff."""

from __future__ import annotations

import re
import json
from collections.abc import Callable
import threading
import time
import traceback

import httpx

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, SystemMessage, convert_to_openai_messages
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from langchain_core.utils.json import parse_partial_json
from pydantic import SecretStr
from langchain_google_genai import ChatGoogleGenerativeAI

from app.core.logging import logger
from app.core.masking import PiiVault, mask_for_log
from app.core.settings import get_settings
from app.core.usage import UsageCallback

DEFAULT_PROVIDER = "gemini"

_gemini_chat: ChatGoogleGenerativeAI | None = None
_gemini_chat_json: ChatGoogleGenerativeAI | None = None
_key_index = 0
# Clause checks run on several threads at once; one key failure must move the index only once.
_rotate_lock = threading.Lock()


class RawResponseLog(BaseCallbackHandler):
    """Logs the provider's raw reply when a call fails or the model emits tool calls.

    Added to chase a failure whose text («No such file … HANDOFF.md») looked like a tool call:
    on error it logs the exception class, HTTP body and traceback; on success it logs only
    replies that carry tool_calls or a non-"stop" finish reason.
    """

    raise_error = False

    def on_llm_error(self, error: BaseException, **kwargs) -> None:
        response = getattr(error, "response", None)
        # The provider's error body can echo the prompt back.
        logger.error("LLM raw error: %s", mask_for_log(
            f"type={type(error).__name__} repr={error!r} status={getattr(error, 'status_code', None)} "
            f"body={getattr(error, 'body', None)!r} response_text={getattr(response, 'text', None)!r} cause={error.__cause__!r} | "
            + "".join(traceback.format_exception(type(error), error, error.__traceback__))[-3000:],
            limit=5000,
        ))

    def on_llm_end(self, response, **kwargs) -> None:
        try:
            message = response.generations[0][0].message
        except (AttributeError, IndexError):
            return
        meta = getattr(message, "response_metadata", None) or {}
        tool_calls = getattr(message, "tool_calls", None) or (getattr(message, "additional_kwargs", None) or {}).get("tool_calls")
        if tool_calls or meta.get("finish_reason") not in (None, "stop"):
            logger.warning("LLM raw reply: tool_calls=%r finish_reason=%r usage=%r content=%r",
                           mask_for_log(tool_calls), meta.get("finish_reason"), meta.get("token_usage") or meta.get("usage_metadata"),
                           mask_for_log(message.content, limit=500))


def active_api_key() -> str:
    """The key currently in use, from GEMINI_API_KEY / GEMINI_API_KEY_1..3."""
    keys = get_settings().gemini_api_keys
    if not keys:
        return ""
    return keys[min(_key_index, len(keys) - 1)]


def _is_daily_quota(exc: BaseException) -> bool:
    text = str(exc)
    if "429" not in text and "RESOURCE_EXHAUSTED" not in text:
        return False
    return bool(re.search(r"per\s*day|perday|daily", text, re.I))


def _is_model_unavailable(exc: BaseException) -> bool:
    """True when this key's project cannot serve the configured model at all.

    Google serves gemini-2.5-flash only to projects that already used it, so a key
    created later answers 404 "no longer available to new users" even though the
    model still shows up in that project's ListModels. Another key may work, so this
    is worth moving on for, exactly like a per-day quota.
    """
    text = str(exc)
    if "404" not in text and "NOT_FOUND" not in text:
        return False
    return "no longer available" in text.lower() or "is not found" in text.lower()


def rotate_api_key_on_key_failure(exc: BaseException, failed_key: str | None = None) -> bool:
    """Switch to the next configured key when this one cannot serve the request.

    Two failures are worth another key: the per-day quota, which lasts hours, and a
    model the key's project has no access to at all. A per-minute limit clears on its
    own and is handled by the sleep in ``chat_completion``.
    ``failed_key`` is the key the failed call used: if another thread already moved on
    from it, that switch is reused instead of skipping a further key.
    Returns True when a different key is now active.
    """
    global _key_index, _gemini_chat, _gemini_chat_json
    if _use_groq() or _use_vilao():  # a single key: nothing to rotate to
        return False
    reason = "per-day quota exhausted" if _is_daily_quota(exc) else (
        "model unavailable for this key" if _is_model_unavailable(exc) else "")
    if not reason:
        return False
    with _rotate_lock:
        if failed_key is not None and failed_key != active_api_key():
            return True
        keys = get_settings().gemini_api_keys
        if _key_index + 1 >= len(keys):
            return False
        _key_index += 1
        _gemini_chat = None
        _gemini_chat_json = None
        logger.warning("Gemini key %s: %s; switching to key %s of %s", _key_index, reason, _key_index + 1, len(keys))
        return True


def keys_remaining() -> int:
    """Configured keys not yet used in this process (0 = the last key is active)."""
    return max(0, len(get_settings().gemini_api_keys) - 1 - _key_index)


def get_providers() -> dict[str, dict[str, str]]:
    settings = get_settings()
    if _use_vilao():
        label, model = f"Vilao {settings.vilao_model}", settings.vilao_model
    elif _use_groq():
        label, model = f"Groq {settings.groq_model}", settings.groq_model
    else:
        label, model = "Gemini 2.5 Flash", settings.gemini_model
    return {
        "gemini": {
            "public_id": "standard",
            "alias": "Chuẩn",
            "label": label,
            "model": model,
        },
    }


def resolve_provider(value: str | None) -> str:
    """Map a public analysis-mode id (or legacy internal key) to the internal provider."""
    if not value:
        return DEFAULT_PROVIDER
    providers = get_providers()
    if value in providers:
        return value
    needle = value.strip().lower()
    for key, info in providers.items():
        if info.get("public_id", "").lower() == needle:
            return key
        if info.get("alias", "").lower() == needle:
            return key
    return DEFAULT_PROVIDER


_groq_chats: dict[bool, object] = {}
_vilao_chats: dict[bool, object] = {}


def _use_groq() -> bool:
    return str(getattr(get_settings(), "llm_provider", "gemini")).strip().lower() == "groq"


def _use_vilao() -> bool:
    return str(getattr(get_settings(), "llm_provider", "gemini")).strip().lower() == "vilao"


def _groq_model(json_mode: bool):
    """Groq chat model (LLM_PROVIDER=groq, key from GROG_KEY / GROQ_API_KEY)."""
    if json_mode not in _groq_chats:
        from langchain_groq import ChatGroq

        settings = get_settings()
        _groq_chats[json_mode] = ChatGroq(
            model=settings.groq_model,
            api_key=settings.groq_api_key,
            temperature=0,
            timeout=120,
            max_retries=0,
            model_kwargs={"response_format": {"type": "json_object"}} if json_mode else {},
            callbacks=[UsageCallback(settings.groq_model), RawResponseLog()],
        )
    return _groq_chats[json_mode]


class VilaoChatModel(BaseChatModel):
    model: str
    api_key: SecretStr
    json_mode: bool = False

    @property
    def _llm_type(self) -> str:
        return "vilao"

    def _payload(self, messages, stop, **kwargs) -> dict:
        payload = {
            "model": self.model,
            "messages": convert_to_openai_messages(messages),
            "temperature": 0,
            "stream": False,
        }
        if self.json_mode:
            payload["response_format"] = {"type": "json_object"}
        if stop is not None:
            payload["stop"] = stop
        return {**payload, **kwargs}

    def _result(self, response: httpx.Response) -> ChatResult:
        response.raise_for_status()
        data = response.json()
        choice = data["choices"][0]
        usage = data.get("usage") or {}
        message = AIMessage(
            content=choice["message"]["content"] or "",
            response_metadata={
                "finish_reason": choice.get("finish_reason"),
                "model_name": data.get("model", self.model),
                "token_usage": usage,
            },
            usage_metadata={
                "input_tokens": usage.get("prompt_tokens", 0),
                "output_tokens": usage.get("completion_tokens", 0),
                "total_tokens": usage.get("total_tokens", 0),
            } if usage else None,
        )
        return ChatResult(generations=[ChatGeneration(message=message)])

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        with httpx.Client(timeout=120) as client:
            response = client.post(
                "https://api.vilao.ai/v1/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key.get_secret_value()}"},
                json=self._payload(messages, stop, **kwargs),
            )
        return self._result(response)

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        async with httpx.AsyncClient(timeout=120) as client:
            response = await client.post(
                "https://api.vilao.ai/v1/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key.get_secret_value()}"},
                json=self._payload(messages, stop, **kwargs),
            )
        return self._result(response)

    async def _astream(self, messages, stop=None, run_manager=None, **kwargs):
        async with httpx.AsyncClient(timeout=120) as client:
            async with client.stream(
                "POST", "https://api.vilao.ai/v1/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key.get_secret_value()}"},
                json=self._payload(messages, stop, **{**kwargs, "stream": True,
                    "stream_options": {"include_usage": True}}),
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    event = json.loads(data)
                    if event.get("error"):
                        raise ValueError("Vilao streaming response failed")
                    choice = next(iter(event.get("choices") or []), {})
                    usage = event.get("usage") or {}
                    chunk = ChatGenerationChunk(message=AIMessageChunk(
                        content=(choice.get("delta") or {}).get("content") or "",
                        response_metadata={"model_name": event.get("model", self.model),
                            "finish_reason": choice["finish_reason"]} if choice.get("finish_reason") else {},
                        usage_metadata={"input_tokens": usage.get("prompt_tokens", 0),
                            "output_tokens": usage.get("completion_tokens", 0),
                            "total_tokens": usage.get("total_tokens", 0)} if usage else None,
                    ))
                    if run_manager:
                        await run_manager.on_llm_new_token(chunk.text, chunk=chunk)
                    yield chunk


def _vilao_model(json_mode: bool):
    if json_mode not in _vilao_chats:
        settings = get_settings()
        if not settings.vilao_api_key.strip():
            raise ValueError("VILAO_API_KEY is required when LLM_PROVIDER=vilao")
        _vilao_chats[json_mode] = VilaoChatModel(
            model=settings.vilao_model,
            api_key=settings.vilao_api_key,
            json_mode=json_mode,
            callbacks=[UsageCallback(settings.vilao_model), RawResponseLog()],
        )
    return _vilao_chats[json_mode]


def get_chat_model(provider: str = DEFAULT_PROVIDER, *, json_mode: bool = False, max_completion_tokens: int | None = None, response_schema: dict | None = None) -> ChatGoogleGenerativeAI:
    """Return the underlying LangChain chat model, for callers that need message-list
    invocation (e.g. a LangGraph node building its own SystemMessage/HumanMessage prompt)
    rather than the flattened single-string helper below.

    json_mode=True pins ``response_mime_type=="application/json"`` so the model emits a
    strict JSON envelope (no fences, no prose) for the structured-answer nodes; the
    plain-text instance is kept apart because other callers (query rewrite) need prose.
    max_completion_tokens binds a per-call limit (max_tokens on Vilao) without changing cached defaults.
    """
    global _gemini_chat, _gemini_chat_json
    if _use_groq() or _use_vilao():
        model = _vilao_model(json_mode) if _use_vilao() else _groq_model(json_mode)
        options = {}
        if max_completion_tokens is not None:
            options['max_tokens' if _use_vilao() else 'max_completion_tokens'] = max_completion_tokens
        # DeepSeek uses JSON object mode; the QA checker still validates every field.
        if response_schema is not None and _use_groq():
            options['response_format'] = {'type': 'json_schema', 'json_schema': {'name': 'qa_grounding', 'strict': True, 'schema': response_schema}}
        return model.bind(**options) if options else model
    if json_mode:
        if _gemini_chat_json is None:
            settings = get_settings()
            _gemini_chat_json = ChatGoogleGenerativeAI(
                model=settings.gemini_model,
                google_api_key=active_api_key(),
                temperature=0,
                timeout=120,
                max_retries=0,  # we handle 429 sleep ourselves
                response_mime_type="application/json",
                callbacks=[UsageCallback(settings.gemini_model)],
            )
        return _gemini_chat_json
    if _gemini_chat is None:
        settings = get_settings()
        _gemini_chat = ChatGoogleGenerativeAI(
            model=settings.gemini_model,
            google_api_key=active_api_key(),
            temperature=0,
            timeout=120,
            max_retries=0,
            callbacks=[UsageCallback(settings.gemini_model)],
        )
    return _gemini_chat


# Not a bare "rate": it would match "generateContent" in any Gemini error.
_RATE_LIMIT_RE = re.compile(r"\b429\b|RESOURCE_EXHAUSTED|rate[\s_-]?limit", re.I)


def _retry_delay_seconds(exc: BaseException, default: float = 30.0) -> float | None:
    """Parse Gemini RESOURCE_EXHAUSTED retryDelay; None if not a rate-limit error."""
    text = str(exc)
    if not _RATE_LIMIT_RE.search(text):
        return None
    m = re.search(r"retry(?:Delay| in)\D+(\d+(?:\.\d+)?)\s*s", text, re.I)
    if m:
        return min(90.0, max(1.0, float(m.group(1))))
    return default


def _log_outgoing(text: str) -> None:
    """Log exactly what leaves for the LLM (already masked)."""
    logger.info("LLM request:\n%s", text)


async def ainvoke_masked(model, messages: list, *, on_partial_json: Callable[[dict], None] | None = None) -> str:
    """``model.ainvoke(messages).content`` with personal data masked going out and restored coming back."""
    vault = PiiVault()
    for message in messages:
        if isinstance(message.content, str):
            vault.reserve_tokens(message.content)
    masked = [
        m.model_copy(update={"content": vault.mask(m.content)}) if isinstance(m.content, str) else m
        for m in messages
    ]
    if vault.masking_notice():
        masked.insert(0, SystemMessage(content=vault.masking_notice()))
    _log_outgoing("\n---\n".join(f"[{m.type}] {m.content}" for m in masked))
    if on_partial_json is None:
        response = await model.ainvoke(masked)
    else:
        response = None
        async for chunk in model.astream(masked):
            response = chunk if response is None else response + chunk
            try:
                partial = parse_partial_json(response.content)
            except json.JSONDecodeError:
                continue
            if isinstance(partial, dict):
                # Restore PII only after closing the partial envelope so quotes stay escaped.
                restored = vault.unmask(json.dumps(partial, ensure_ascii=False))
                try:
                    restored.encode("utf-8")
                except UnicodeEncodeError:
                    # Wait for the second half of an escaped UTF-16 surrogate pair.
                    continue
                on_partial_json(json.loads(restored))
        if response is None:
            raise ValueError("Empty LLM stream")
    metadata = getattr(response, 'response_metadata', None) or {}
    usage = getattr(response, 'usage_metadata', None) or {}
    logger.info(
        'LLM response model=%s finish_reason=%s content_chars=%s input_tokens=%s output_tokens=%s',
        metadata.get('model_name', 'unknown'), metadata.get('finish_reason', 'unknown'),
        len(response.content), usage.get('input_tokens'), usage.get('output_tokens'),
    )
    return vault.unmask(response.content)


def chat_completion(prompt: str, provider: str = DEFAULT_PROVIDER, *, json_mode: bool = False) -> str:
    """Invoke chat model; on 429 sleep for server-suggested delay then retry (max 2 waits).

    Personal data is masked before the call and restored in the reply (``app.core.masking``).
    """
    model = get_chat_model(provider, json_mode=json_mode)
    vault = PiiVault()
    masked_prompt = vault.mask(prompt)
    if vault.masking_notice():
        masked_prompt = vault.masking_notice() + "\n\n" + masked_prompt
    _log_outgoing(masked_prompt)
    last_err: BaseException | None = None
    for attempt in range(3):
        key_used = active_api_key()
        try:
            response = model.invoke(masked_prompt)
            return vault.unmask(response.content)
        except Exception as e:
            last_err = e
            logger.error("chat_completion failure (attempt %s/3): %s", attempt + 1,
                         mask_for_log(f"{e!r} | {traceback.format_exc()[-2000:]}", limit=3000))
            if attempt < 2 and rotate_api_key_on_key_failure(e, key_used):
                model = get_chat_model(provider, json_mode=json_mode)
                continue
            delay = _retry_delay_seconds(e)
            # A per-day quota will not clear within a sleep: with no other key to move to, fail now.
            if delay is None or attempt >= 2 or _is_daily_quota(e):
                raise
            logger.warning(
                "LLM rate-limited (attempt %s/3); sleeping %.1fs before retry",
                attempt + 1,
                delay,
            )
            time.sleep(delay)
    assert last_err is not None
    raise last_err
