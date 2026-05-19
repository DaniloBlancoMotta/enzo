"""Guardrails — regra de decisão fora do prompt + decision log + escalation.

DESIGN cap.6: prompt define tom + conhecimento; o que o agente *faz* em
situações sensíveis fica em código rastreável.
"""

from __future__ import annotations

from .escalation import EscalationDetector, EscalationSignal, detect_escalation
from .rules import (
    Action,
    Decision,
    Rule,
    RuleEngine,
    Trigger,
)

__all__ = [
    "Action",
    "Decision",
    "EscalationDetector",
    "EscalationSignal",
    "Rule",
    "RuleEngine",
    "Trigger",
    "detect_escalation",
]
