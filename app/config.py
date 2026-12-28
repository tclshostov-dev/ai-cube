"""Environment-backed configuration for the KHETRA API.

Secrets are read at request time and must never be committed to the repository.
"""
from dataclasses import dataclass
import os


@dataclass(frozen=True)
class Settings:
    proxyapi_key: str | None
    proxyapi_model: str
    internal_api_token: str | None
    max_message_chars: int
    proxyapi_timeout_seconds: float

    @classmethod
    def from_env(cls) -> "Settings":
        raw_max_chars = os.getenv("KHETRA_MAX_MESSAGE_CHARS", "12000")
        raw_timeout = os.getenv("PROXYAPI_TIMEOUT_SECONDS", "60")

        try:
            max_message_chars = int(raw_max_chars)
            timeout = float(raw_timeout)
        except ValueError as exc:
            raise RuntimeError("Invalid numeric KHETRA environment setting") from exc

        if max_message_chars < 1 or timeout <= 0:
            raise RuntimeError("KHETRA message limit and API timeout must be positive")

        return cls(
            proxyapi_key=os.getenv("PROXYAPI_KEY"),
            proxyapi_model=os.getenv("PROXYAPI_MODEL", "openai/gpt-5.4-mini"),
            internal_api_token=os.getenv("KHETRA_API_TOKEN"),
            max_message_chars=max_message_chars,
            proxyapi_timeout_seconds=timeout,
        )
