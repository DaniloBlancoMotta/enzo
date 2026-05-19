"""Router básico — chamada a um provider primário com fallback chain opcional.

No MVP suportamos uma chain ordenada: o primeiro provider que não falhar
ganha. Cada erro classificado como retentável (rate-limit, timeout) é
contado; outras exceções (programação, schema) abortam a chain. Estado
mínimo de circuit breaker fica em ``enzo.latency`` (futuro round).
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from opentelemetry import trace

from .adapter import (
    LLMProvider,
    LLMProviderError,
    LLMProviderRateLimitError,
    LLMProviderTimeoutError,
    LLMResponse,
)

_LOG = logging.getLogger("enzo.routing.router")
_tracer = trace.get_tracer("enzo.routing.router")

_RETRYABLE: tuple[type[BaseException], ...] = (
    LLMProviderTimeoutError,
    LLMProviderRateLimitError,
)


@dataclass(slots=True)
class Router:
    """Encadeia providers em ordem de prioridade.

    >>> router = Router(providers=[anthropic_provider, openai_provider])
    >>> resp = await router.call("Olá", model="claude-sonnet-4-6")

    O segundo provider só é tentado se o primeiro lançar uma exceção
    retentável. Erros não retentáveis (auth, payload inválido) propagam.
    """

    providers: list[LLMProvider] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.providers:
            raise ValueError("Router requires at least one provider")

    @property
    def primary(self) -> LLMProvider:
        return self.providers[0]

    async def call(
        self,
        prompt: str,
        *,
        model: str,
        max_tokens: int = 512,
        temperature: float = 0.0,
        tools: Iterable[Mapping[str, Any]] | None = None,
        timeout: float | None = None,
    ) -> LLMResponse:
        """Tenta cada provider em ordem; retorna o primeiro sucesso."""
        with _tracer.start_as_current_span(
            "llm.route",
            attributes={"enzo.router.providers": ",".join(p.name for p in self.providers)},
        ) as span:
            last_error: BaseException | None = None
            for idx, provider in enumerate(self.providers):
                try:
                    response = await provider.call(
                        prompt,
                        model=model,
                        max_tokens=max_tokens,
                        temperature=temperature,
                        tools=tools,
                        timeout=timeout,
                    )
                except _RETRYABLE as exc:
                    _LOG.warning(
                        "provider %s failed (retryable): %s; trying next",
                        provider.name,
                        exc,
                    )
                    span.add_event(
                        "provider.fallback",
                        attributes={
                            "from": provider.name,
                            "reason": exc.__class__.__name__,
                        },
                    )
                    last_error = exc
                    continue
                except LLMProviderError as exc:
                    span.add_event(
                        "provider.error",
                        attributes={"provider": provider.name, "error": str(exc)},
                    )
                    raise
                span.set_attribute("enzo.router.chosen", provider.name)
                span.set_attribute("enzo.router.fallbacks", idx)
                return response

            if last_error is None:
                raise LLMProviderError("All providers exhausted with no recorded error")
            raise last_error

    async def stream(
        self,
        prompt: str,
        *,
        model: str,
        max_tokens: int = 512,
        temperature: float = 0.0,
        timeout: float | None = None,
    ) -> AsyncIterator[str]:
        """Streaming do provider primário; fallback aplica-se apenas a chamadas não-stream.

        Cancelar streaming no meio para tentar outro provider quebra a UX (tokens
        já entregues ao usuário); por isso só o primário stream-eia.
        """
        async for delta in self.primary.stream(
            prompt,
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            timeout=timeout,
        ):
            yield delta
