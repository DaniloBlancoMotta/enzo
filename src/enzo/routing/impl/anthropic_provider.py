"""Anthropic Claude adapter — provider default (DESIGN D-007).

Usa o SDK oficial ``anthropic`` (versão >= 0.40). Emite spans OpenTelemetry
com atributos OpenInference para cada chamada. Timeouts são repassados ao
SDK; retries built-in do SDK lidam com rate limits transitórios.

Modelo default em 2026: ``claude-sonnet-4-6`` (Sonnet 4.6).

Importação é lazy — quem não usa routing não paga o custo de importar
``anthropic`` (dep opcional via extra ``enzo[routing]``).
"""

from __future__ import annotations

import logging
import os
import time
from collections.abc import AsyncIterator, Iterable, Mapping
from typing import Any

from opentelemetry import trace
from opentelemetry.trace import SpanKind, Status, StatusCode

from ..adapter import (
    LLMProviderError,
    LLMProviderRateLimitError,
    LLMProviderTimeoutError,
    LLMResponse,
)

_LOG = logging.getLogger("enzo.routing.anthropic")
_tracer = trace.get_tracer("enzo.routing.anthropic")

_DEFAULT_TIMEOUT_S = 20.0
_DEFAULT_MODEL = "claude-sonnet-4-6"


class AnthropicProvider:
    """Implementação de :class:`enzo.routing.LLMProvider` sobre o SDK oficial."""

    name: str = "anthropic"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        timeout: float = _DEFAULT_TIMEOUT_S,
        max_retries: int = 2,
        client: Any | None = None,
    ) -> None:
        self._default_timeout = timeout
        self._max_retries = max_retries
        if client is not None:
            # Injeção via DI — usada em testes para evitar SDK real.
            self._client = client
            return
        try:
            from anthropic import AsyncAnthropic
        except ImportError as exc:  # pragma: no cover — extra ausente
            raise RuntimeError("Install enzo-agent[routing] (anthropic SDK is required).") from exc
        self._client = AsyncAnthropic(
            api_key=api_key or os.environ.get("ANTHROPIC_API_KEY"),
            timeout=timeout,
            max_retries=max_retries,
        )

    async def call(
        self,
        prompt: str,
        *,
        model: str = _DEFAULT_MODEL,
        max_tokens: int = 512,
        temperature: float = 0.0,
        tools: Iterable[Mapping[str, Any]] | None = None,
        timeout: float | None = None,
    ) -> LLMResponse:
        """Chama o endpoint ``messages.create`` e retorna :class:`LLMResponse`."""
        with _tracer.start_as_current_span(
            "llm.call",
            kind=SpanKind.CLIENT,
            attributes={
                "openinference.span.kind": "LLM",
                "llm.provider": self.name,
                "llm.model_name": model,
                "llm.invocation_parameters": _short_json(
                    {"max_tokens": max_tokens, "temperature": temperature}
                ),
            },
        ) as span:
            start = time.perf_counter()
            try:
                kwargs: dict[str, Any] = {
                    "model": model,
                    "max_tokens": max_tokens,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": temperature,
                }
                if tools:
                    kwargs["tools"] = list(tools)
                if timeout is not None:
                    kwargs["timeout"] = timeout
                raw = await self._client.messages.create(**kwargs)
            except Exception as exc:
                self._record_error(span, exc)
                raise self._wrap_error(exc) from exc

            latency_ms = (time.perf_counter() - start) * 1000
            response = _to_llm_response(raw, model=model)
            span.set_attribute("llm.token_count.prompt", response.tokens_in)
            span.set_attribute("llm.token_count.completion", response.tokens_out)
            span.set_attribute("llm.token_count.total", response.total_tokens)
            span.set_attribute("enzo.latency_ms", round(latency_ms, 2))
            if response.finish_reason:
                span.set_attribute("llm.finish_reason", response.finish_reason)
            span.set_status(Status(StatusCode.OK))
            return response

    async def stream(
        self,
        prompt: str,
        *,
        model: str = _DEFAULT_MODEL,
        max_tokens: int = 512,
        temperature: float = 0.0,
        timeout: float | None = None,
    ) -> AsyncIterator[str]:
        """Streaming de deltas. Yields strings conforme chegam do SDK."""
        with _tracer.start_as_current_span(
            "llm.stream",
            kind=SpanKind.CLIENT,
            attributes={
                "openinference.span.kind": "LLM",
                "llm.provider": self.name,
                "llm.model_name": model,
                "llm.stream": True,
            },
        ) as span:
            try:
                kwargs: dict[str, Any] = {
                    "model": model,
                    "max_tokens": max_tokens,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": temperature,
                }
                if timeout is not None:
                    kwargs["timeout"] = timeout
                stream_ctx = self._client.messages.stream(**kwargs)
            except Exception as exc:
                self._record_error(span, exc)
                raise self._wrap_error(exc) from exc

            async with stream_ctx as stream:
                async for delta in stream.text_stream:
                    yield delta
            span.set_status(Status(StatusCode.OK))

    def _record_error(self, span: trace.Span, exc: BaseException) -> None:
        span.set_status(Status(StatusCode.ERROR, str(exc)))
        span.record_exception(exc)

    def _wrap_error(self, exc: BaseException) -> BaseException:
        # Mapeia exceções do SDK para a hierarquia Enzo sem importar o SDK
        # (defesa contra extras ausentes em testes).
        name = exc.__class__.__name__
        if "Timeout" in name:
            return LLMProviderTimeoutError(str(exc))
        if "RateLimit" in name or "429" in str(exc):
            return LLMProviderRateLimitError(str(exc))
        if isinstance(exc, LLMProviderError):
            return exc
        return LLMProviderError(str(exc))


# ---------------------------------------------------------------------------
# Conversão SDK → LLMResponse
# ---------------------------------------------------------------------------


def _to_llm_response(raw: Any, *, model: str) -> LLMResponse:
    """Normaliza ``Message`` do SDK Anthropic para :class:`LLMResponse`."""
    # O SDK retorna pydantic-like com ``content`` (lista de blocks),
    # ``usage`` (input_tokens/output_tokens), ``stop_reason``, etc.
    text_parts: list[str] = []
    tool_calls: list[Mapping[str, Any]] = []
    for block in getattr(raw, "content", ()) or ():
        block_type = getattr(block, "type", None)
        if block_type == "text":
            text_parts.append(getattr(block, "text", ""))
        elif block_type == "tool_use":
            tool_calls.append(
                {
                    "id": getattr(block, "id", ""),
                    "name": getattr(block, "name", ""),
                    "input": getattr(block, "input", {}),
                }
            )

    usage = getattr(raw, "usage", None)
    tokens_in = int(getattr(usage, "input_tokens", 0) or 0) if usage else 0
    tokens_out = int(getattr(usage, "output_tokens", 0) or 0) if usage else 0

    return LLMResponse(
        text="".join(text_parts),
        model=str(getattr(raw, "model", model)),
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        raw=None,  # não logamos raw — payload pode conter PII pré-masking
        finish_reason=str(getattr(raw, "stop_reason", "") or "") or None,
        tool_calls=tuple(tool_calls),
    )


def _short_json(d: Mapping[str, Any]) -> str:
    """Serialização compacta para span attribute (limite OTel ~32k chars)."""
    import json

    return json.dumps(d, ensure_ascii=False, separators=(",", ":"))
