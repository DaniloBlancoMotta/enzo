"""Observability — spans tipados (OpenInference), exporters, PII filter pré-export.

Camada 0 do Enzo. Toda chamada (skill, llm, retrieval, tool) deve passar por
um dos spans tipados aqui — manualmente em código custom, ou automaticamente
via ``ObservableSkill``/``AnthropicProvider``.
"""

from __future__ import annotations

from .adapter import ObservabilityBackend
from .pii_filter import PIIFilteringProcessor, attach_pii_filter
from .spans import (
    eval_span,
    llm_call_span,
    retrieval_span,
    tool_call_span,
)

__all__ = [
    "ObservabilityBackend",
    "PIIFilteringProcessor",
    "attach_pii_filter",
    "eval_span",
    "llm_call_span",
    "retrieval_span",
    "tool_call_span",
]
