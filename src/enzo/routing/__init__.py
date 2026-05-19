"""Routing — LLMProvider adapter, fallback chain, model selector.

Por DESIGN D-003 / D-007, esta é uma das três capabilities com adapter
obrigatório desde o dia 1. Anthropic é o provider default; OpenAI e Google
ficam em P1 via mesma interface.
"""

from __future__ import annotations

from .adapter import (
    LLMProvider,
    LLMProviderError,
    LLMProviderRateLimitError,
    LLMProviderTimeoutError,
    LLMResponse,
)
from .router import Router

__all__ = [
    "LLMProvider",
    "LLMProviderError",
    "LLMProviderRateLimitError",
    "LLMProviderTimeoutError",
    "LLMResponse",
    "Router",
]
