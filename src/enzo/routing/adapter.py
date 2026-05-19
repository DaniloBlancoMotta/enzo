"""Contrato abstrato de provider LLM.

A interface :class:`LLMProvider` é um :class:`typing.Protocol` — qualquer
classe que respeite a forma é aceita. Isso permite mocks triviais em testes
sem herança, e mantém a integração com SDKs externos (Anthropic, OpenAI,
Google) desacoplada.

Toda implementação concreta deve:

1. Emitir um span ``llm.call`` por chamada (atributos OpenInference: provider,
   model, tokens_in, tokens_out, latency_ms).
2. Aplicar timeout via configuração interna (default 20s para texto).
3. Lançar :class:`LLMProviderTimeoutError` em estouro, não exception genérica.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from ..core.exceptions import EnzoError


class LLMProviderError(EnzoError):
    """Erro genérico de provider LLM."""


class LLMProviderTimeoutError(LLMProviderError, TimeoutError):
    """Provider não respondeu dentro do timeout configurado."""


class LLMProviderRateLimitError(LLMProviderError):
    """Provider retornou rate-limit (status 429 ou equivalente)."""


@dataclass(slots=True, frozen=True)
class LLMResponse:
    """Resposta padronizada de qualquer provider.

    :param text: corpo textual concatenado dos content blocks.
    :param model: identificador exato do modelo usado.
    :param tokens_in: tokens de entrada contabilizados pelo provider.
    :param tokens_out: tokens de saída contabilizados pelo provider.
    :param raw: payload bruto do provider (opcional, útil para debug).
    :param finish_reason: razão de parada (``end_turn``, ``max_tokens``, etc).
    :param tool_calls: lista de tool calls quando aplicável.
    """

    text: str
    model: str
    tokens_in: int = 0
    tokens_out: int = 0
    raw: Mapping[str, Any] | None = None
    finish_reason: str | None = None
    tool_calls: tuple[Mapping[str, Any], ...] = field(default_factory=tuple)

    @property
    def total_tokens(self) -> int:
        return self.tokens_in + self.tokens_out


@runtime_checkable
class LLMProvider(Protocol):
    """Contrato mínimo que toda implementação de provider deve seguir."""

    name: str
    """Identificador estável usado no Registry e em spans."""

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
        """Chamada síncrona-do-ponto-de-vista-do-caller (mas async internamente)."""
        ...

    def stream(
        self,
        prompt: str,
        *,
        model: str,
        max_tokens: int = 512,
        temperature: float = 0.0,
        timeout: float | None = None,
    ) -> AsyncIterator[str]:
        """Streaming de tokens. Yields deltas de texto."""
        ...
