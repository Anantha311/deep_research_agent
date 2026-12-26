from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from app.core.config import settings


def get_llm() -> BaseChatModel:
    return ChatGoogleGenerativeAI(
        model=settings.gemini_model, api_key=settings.gemini_api_key, max_retries=5, timeout=120
    )


def tokens_used(message: BaseMessage | None) -> int:
    usage = getattr(message, "usage_metadata", None)
    return usage["total_tokens"] if usage else 0


def estimate_tokens(text: str) -> int:
    """Roughly four characters per token, which is close enough for a context budget."""
    return len(text) // 4 + 1
