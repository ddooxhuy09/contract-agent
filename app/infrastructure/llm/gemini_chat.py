from langchain_google_genai import ChatGoogleGenerativeAI

from app.agents.llm_client import get_chat_model
from app.core.masking import PiiVault


def _model() -> ChatGoogleGenerativeAI:
    # Shared with the agents so key rotation on a per-day quota applies here too.
    return get_chat_model()


class GeminiChatModel:
    def complete(self, prompt: str) -> str:
        vault = PiiVault()
        return vault.unmask(_model().invoke(vault.mask(prompt)).content)

    async def acomplete(self, prompt: str) -> str:
        vault = PiiVault()
        result = await _model().ainvoke(vault.mask(prompt))
        return vault.unmask(result.content)
