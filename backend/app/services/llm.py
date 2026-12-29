"""The LLM client. Tests replace it with a fake that has the same `complete` method.

Gemini and Mistral accept the same request format, so one client serves both.
"""

import threading
import time
from functools import lru_cache
from typing import Protocol

import httpx

from app.config import settings

URLS = {
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
    "mistral": "https://api.mistral.ai/v1/chat/completions",
}
TIMEOUT_SECONDS = 60
RATE_LIMIT_WAIT_SECONDS = 30
OVERLOADED_WAIT_SECONDS = 10


class LLMError(Exception):
    """The call failed.

    `retryable` says whether trying again could help. `reason` is the code the reviewer sees.
    `wait` is how many seconds to wait first, when the service needs a longer pause than usual.
    """

    def __init__(
        self, message: str, retryable: bool, reason: str = "llm_error", wait: int | None = None
    ):
        super().__init__(message)
        self.retryable = retryable
        self.reason = reason
        self.wait = wait


class LLM(Protocol):
    model: str

    def complete(self, system: str, user: str) -> str:
        """Return the raw text of the answer, or raise LLMError."""
        ...


class ChatLLM:
    def __init__(
        self,
        url: str,
        api_key: str,
        model: str,
        requests_per_minute: int,
        transport: httpx.BaseTransport | None = None,  # only set in tests
    ):
        self.model = model
        self._url = url
        self._seconds_between = 60 / requests_per_minute
        self._next_start = 0.0
        self._lock = threading.Lock()
        self._client = httpx.Client(
            timeout=TIMEOUT_SECONDS,
            headers={"Authorization": f"Bearer {api_key}"},
            transport=transport,
        )

    def complete(self, system: str, user: str) -> str:
        body = {
            "model": self.model,
            "temperature": 0,
            "max_tokens": 8000,  # some models also count their hidden reasoning here
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        self._wait_for_turn()
        try:
            response = self._client.post(self._url, json=body)
        except httpx.TransportError as error:  # includes timeouts
            raise LLMError(type(error).__name__, retryable=True) from error
        if response.status_code != 200:
            raise _http_error(response)
        try:
            content = response.json()["choices"][0]["message"].get("content")
            if isinstance(content, list):  # Mistral may split the text into parts
                content = "".join(part.get("text", "") for part in content)
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
            raise LLMError("unexpected response shape", retryable=True) from error
        return content or ""

    def _wait_for_turn(self) -> None:
        """Space the requests out evenly, also when several threads share this client."""
        with self._lock:
            now = time.monotonic()
            start = max(now, self._next_start)
            self._next_start = start + self._seconds_between
        time.sleep(start - now)


def _http_error(response: httpx.Response) -> LLMError:
    status = response.status_code
    message = f"HTTP {status}"
    if status == 429:
        if "PerDay" in response.text:  # Gemini names the limit that was reached
            return LLMError(f"{message} daily limit", retryable=False, reason="llm_daily_limit")
        return LLMError(message, retryable=True, wait=RATE_LIMIT_WAIT_SECONDS)
    if status in (401, 402, 403):  # wrong key, no credit or no access: only the owner can fix it
        return LLMError(message, retryable=False, reason="llm_account_error")
    if status == 503:  # overloaded, which is common on the free tier
        return LLMError(message, retryable=True, wait=OVERLOADED_WAIT_SECONDS)
    return LLMError(message, retryable=status >= 500)


@lru_cache  # one shared client, so that all requests are paced together
def get_llm() -> LLM | None:
    """Return the client for the chosen provider, or None when its API key is not set."""
    if settings.llm_provider == "gemini":
        key, model = settings.gemini_api_key, settings.gemini_model
    else:
        key, model = settings.mistral_api_key, settings.mistral_model
    if not key.get_secret_value():
        return None
    return ChatLLM(
        URLS[settings.llm_provider],
        key.get_secret_value(),
        model,
        settings.llm_requests_per_minute,
    )
