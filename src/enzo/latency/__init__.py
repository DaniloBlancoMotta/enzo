"""Latency — timeouts por categoria + circuit breaker.

Tabela de timeouts indicativa (do guia AI Engineering, cap.4):

==========================  ==========
Categoria                    Timeout
==========================  ==========
text (chat)                  15-20s
reasoning (planning)         40-60s
image                        60-90s
retrieval / vector search    2-5s
tool call externo            5-10s
==========================  ==========

Defaults aplicados aqui são os limites *inferiores* das faixas. Aplicação
pode customizar via :meth:`TimeoutPolicy.override`.
"""

from __future__ import annotations

from .circuit_breaker import CircuitBreaker, CircuitState
from .timeouts import TimeoutCategory, TimeoutPolicy, default_policy

__all__ = [
    "CircuitBreaker",
    "CircuitState",
    "TimeoutCategory",
    "TimeoutPolicy",
    "default_policy",
]
