"""Enzo — AI Engineering platform.

Public surface:

>>> from enzo import ObservableSkill, Platform
>>> from enzo import __version__

Capabilities (importáveis sob demanda):

- ``enzo.observability``  — OpenTelemetry + OpenInference, PII filter
- ``enzo.evals``          — golden datasets, harness
- ``enzo.routing``        — LLMProvider adapter, Anthropic default
- ``enzo.guardrails``     — regra de decisão fora do prompt
- ``enzo.latency``        — timeouts, circuit breaker
- ``enzo.cost``           — token + dollar tracking
- ``enzo.compliance``     — PII masking, audit log, retention
"""

from __future__ import annotations

from .core.exceptions import (
    EnzoError,
    ObservableSkillContractError,
    OverheadBudgetExceededError,
)
from .core.observable_skill import ObservableSkill
from .core.platform import Platform

__version__ = "0.1.0"

__all__ = [
    "EnzoError",
    "ObservableSkill",
    "ObservableSkillContractError",
    "OverheadBudgetExceededError",
    "Platform",
    "__version__",
]
