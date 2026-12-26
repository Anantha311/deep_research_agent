"""Application settings, read from environment variables and the project's .env file."""
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent

load_dotenv(PROJECT_ROOT / ".env")


def normalize_database_url(url: str) -> str:
    """Accept the URL formats hosting providers give out, and select the psycopg 3 driver."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url.removeprefix(prefix)
    return url


def _env(name: str, default: str = ""):
    return field(default_factory=lambda: os.getenv(name) or default)


def _secret(name: str):
    return field(default_factory=lambda: os.getenv(name, "").strip(), repr=False)


def _int_env(name: str, default: int):
    return field(default_factory=lambda: int(os.getenv(name) or default))


@dataclass
class Settings:
    gemini_api_key: str = _secret("GEMINI_API_KEY")
    tavily_api_key: str = _secret("TAVILY_API_KEY")
    database_url: str = field(
        default_factory=lambda: normalize_database_url(os.getenv("DATABASE_URL", "").strip()), repr=False
    )
    gemini_model: str = _env("GEMINI_MODEL", "gemini-2.5-flash")
    max_search_results: int = _int_env("MAX_SEARCH_RESULTS", 4)
    max_context_tokens: int = _int_env("MAX_CONTEXT_TOKENS", 8000)
    snippet_chars: int = _int_env("SNIPPET_CHARS", 1200)
    cors_origins: list[str] = field(
        default_factory=lambda: [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
    )
    frontend_dist: Path = PROJECT_ROOT / "frontend" / "dist"

    def missing(self) -> list[str]:
        required = {
            "GEMINI_API_KEY": self.gemini_api_key,
            "TAVILY_API_KEY": self.tavily_api_key,
            "DATABASE_URL": self.database_url,
        }
        return [name for name, value in required.items() if not value]


settings = Settings()
