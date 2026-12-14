"""Provider-agnostic client for OpenAI-compatible Chat Completions endpoints.

Only the shared subset of the protocol is used (``messages``, ``tools`` and
``tool_choice``), so the same client works with any provider that exposes that
contract. Requests go out over the standard library only: the backend keeps no
extra HTTP dependency, and the API key never leaves this module.

The caller never learns which provider answered: ``LLMReply.tier`` is an internal
hint used for local diagnostics and is never serialised into an API response.
"""

from __future__ import annotations

import json
import logging
import socket
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Sequence

from app.core.config import Settings
from app.core.config import settings as default_settings

logger = logging.getLogger(__name__)

#: One short pause before the single retry of a failed provider call.
RETRY_BACKOFF_SECONDS = 2.0

#: Status codes worth one retry: rate limits, timeouts and server-side failures.
RETRYABLE_STATUSES = frozenset({408, 409, 425, 429, 500, 502, 503, 504})

#: Some providers sit behind a CDN that rejects the default Python user agent.
USER_AGENT = "15-minute-city-assistant/1.0"


class LLMUnavailableError(RuntimeError):
    """No configured provider produced an answer; the caller shows a friendly message."""


@dataclass(frozen=True)
class ProviderConfig:
    """One configured Chat Completions endpoint."""

    tier: str
    base_url: str
    model: str
    api_key: str


@dataclass
class LLMReply:
    """One model answer plus the internal tier that produced it."""

    content: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    tier: str = "primary"
    latency_ms: int = 0


class _ProviderError(RuntimeError):
    """An internal provider failure. Never surfaces to an API response."""

    def __init__(self, status: int | None, retryable: bool) -> None:
        super().__init__(f"provider call failed (status={status})")
        self.status = status
        self.retryable = retryable


def resolve_providers(settings_obj: Settings) -> list[ProviderConfig]:
    """Return the providers to try, in order, honouring the diagnostic mode."""
    primary = ProviderConfig(
        tier="primary",
        base_url=settings_obj.LLM_BASE_URL.strip(),
        model=settings_obj.LLM_MODEL.strip(),
        api_key=settings_obj.LLM_API_KEY.strip(),
    )
    fallback = ProviderConfig(
        tier="fallback",
        base_url=settings_obj.LLM_FALLBACK_BASE_URL.strip(),
        model=settings_obj.LLM_FALLBACK_MODEL.strip(),
        api_key=settings_obj.LLM_FALLBACK_API_KEY.strip(),
    )
    configured = [
        provider
        for provider in (primary, fallback)
        if provider.base_url and provider.model and provider.api_key
    ]
    mode = (settings_obj.ASSISTANT_PROVIDER_MODE or "auto").strip().lower()
    if mode == "primary_only":
        return [provider for provider in configured if provider.tier == "primary"]
    if mode == "fallback_only":
        return [provider for provider in configured if provider.tier == "fallback"]
    return configured


def chat_completions_url(base_url: str) -> str:
    """Join a base URL with the shared chat path, tolerating a trailing slash."""
    return f"{base_url.strip().rstrip('/')}/chat/completions"


def for_provider(
    messages: Sequence[dict[str, Any]], tier: str
) -> list[dict[str, Any]]:
    """Give a provider only the tool turns it produced itself.

    A provider may refuse to replay another provider's function call: Google's
    endpoint requires a ``thought_signature`` on every replayed ``functionCall``
    and only it can mint one. Each tool turn therefore travels with the tier
    that made it (``_provider``, an internal key), and a provider that takes
    over simply does not receive the other provider's turn; its own turns stay,
    so it keeps the results it asked for. The key itself is never sent.
    """
    kept: list[dict[str, Any]] = []
    drop_this_turn = False
    for message in messages:
        role = message.get("role")
        if role == "assistant":
            owner = message.get("_provider")
            drop_this_turn = (
                bool(message.get("tool_calls")) and owner is not None and owner != tier
            )
            if drop_this_turn:
                continue
        elif role == "tool" and drop_this_turn:
            continue
        else:
            drop_this_turn = False
        kept.append({key: value for key, value in message.items() if key != "_provider"})
    return kept


class ChatClient:
    """Call the configured providers with one retry, then fall back once."""

    def __init__(self, settings_obj: Settings | None = None) -> None:
        self._settings = settings_obj or default_settings

    def chat(
        self,
        messages: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]] | None = None,
    ) -> LLMReply:
        providers = resolve_providers(self._settings)
        if not providers:
            raise LLMUnavailableError("No assistant provider is configured.")

        for provider in providers:
            # Each provider sees its own tool turns only; another provider's
            # calls cannot be replayed (see ``for_provider``).
            carried = for_provider(messages, provider.tier)
            for attempt in range(2):
                try:
                    return self._call(provider, carried, tools)
                except _ProviderError as exc:
                    # Only the tier, status and retry flag are logged: never the
                    # key, the prompt or the provider's response body.
                    logger.info(
                        "assistant provider call failed (tier=%s status=%s retryable=%s)",
                        provider.tier,
                        exc.status,
                        exc.retryable,
                    )
                    if not exc.retryable or attempt == 1:
                        break
                    time.sleep(RETRY_BACKOFF_SECONDS)
        raise LLMUnavailableError("No assistant provider could answer the request.")

    # ------------------------------------------------------------------ #
    # Internals                                                          #
    # ------------------------------------------------------------------ #

    def _call(
        self,
        provider: ProviderConfig,
        messages: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]] | None,
    ) -> LLMReply:
        payload: dict[str, Any] = {
            "model": provider.model,
            "messages": list(messages),
            "max_tokens": max(64, int(self._settings.LLM_MAX_TOKENS)),
            "temperature": 0.2,
        }
        if tools:
            payload["tools"] = list(tools)
            payload["tool_choice"] = "auto"

        request = urllib.request.Request(
            chat_completions_url(provider.base_url),
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": USER_AGENT,
                "Authorization": f"Bearer {provider.api_key}",
            },
            method="POST",
        )

        started = time.perf_counter()
        try:
            with urllib.request.urlopen(
                request, timeout=float(self._settings.LLM_TIMEOUT_SECONDS)
            ) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            raise _ProviderError(exc.code, exc.code in RETRYABLE_STATUSES) from None
        except (urllib.error.URLError, socket.timeout, TimeoutError, OSError):
            # Network failure, DNS failure or timeout: worth one retry.
            raise _ProviderError(None, True) from None

        latency_ms = int((time.perf_counter() - started) * 1000)
        try:
            body = json.loads(raw.decode("utf-8"))
            choice = (body.get("choices") or [])[0]
            message = choice.get("message") or {}
        except (ValueError, IndexError, AttributeError, TypeError):
            raise _ProviderError(None, True) from None

        content = message.get("content") or ""
        tool_calls = message.get("tool_calls") or []
        if not isinstance(content, str):
            content = str(content)
        if not isinstance(tool_calls, list):
            tool_calls = []
        return LLMReply(
            content=content,
            tool_calls=tool_calls,
            tier=provider.tier,
            latency_ms=latency_ms,
        )
