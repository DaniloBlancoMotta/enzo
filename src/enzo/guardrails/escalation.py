"""Sinais de escalonamento humano (DESIGN cap.6).

Detecta padrões textuais que indicam que o agente deve transferir para
operador humano:

- Repetição da mesma pergunta
- Linguagem de frustração / agressividade
- Palavras-gatilho ("gerente", "cancelar conta", "reclamar")
- Pedido explícito de humano

Cada sinal carrega ``confidence`` e ``reason`` para o decision log.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

_FRUSTRATION_PATTERNS = [
    re.compile(r"\b(porra|merda|caralho|inferno|fdp)\b", re.IGNORECASE),
    re.compile(r"!{2,}"),  # múltiplos pontos de exclamação
    re.compile(r"\b(absurdo|inaceitável|ridículo|péssimo)\b", re.IGNORECASE),
]

_TRIGGER_WORDS = (
    "gerente",
    "supervisor",
    "atendente humano",
    "falar com humano",
    "cancelar conta",
    "reclamar",
    "reclamação",
    "procon",
)

_EXPLICIT_HUMAN_REQUEST = re.compile(
    r"\b(quero|preciso|chama|chamar|atendente|humano|pessoa)\b.*\b(humano|pessoa|atendente)\b",
    re.IGNORECASE,
)


@dataclass(slots=True, frozen=True)
class EscalationSignal:
    """Sinal individual de escalonamento detectado."""

    kind: str
    confidence: float
    reason: str

    @property
    def should_escalate(self) -> bool:
        return self.confidence >= 0.5


class EscalationDetector:
    """Configurable escalation signal detector.

    Allows custom frustration patterns, trigger words, and explicit-request
    regex per instance -- useful for locale-specific or domain-specific rules.

    >>> detector = EscalationDetector(trigger_words=("cancel", "manager"))
    >>> detector.detect("I want to talk to a manager", history=[])
    [EscalationSignal(kind='trigger_word', ...)]
    """

    def __init__(
        self,
        *,
        frustration_patterns: Sequence[re.Pattern[str]] | None = None,
        trigger_words: Sequence[str] | None = None,
        explicit_human_pattern: re.Pattern[str] | None = None,
    ) -> None:
        self._frustration = list(frustration_patterns or _FRUSTRATION_PATTERNS)
        self._triggers = tuple(trigger_words or _TRIGGER_WORDS)
        self._explicit = explicit_human_pattern or _EXPLICIT_HUMAN_REQUEST

    def detect(
        self,
        current_message: str,
        *,
        history: Sequence[str] = (),
        repeat_threshold: int = 2,
    ) -> list[EscalationSignal]:
        signals: list[EscalationSignal] = []

        for pattern in self._frustration:
            if pattern.search(current_message):
                signals.append(
                    EscalationSignal(
                        kind="frustration",
                        confidence=0.8,
                        reason=f"matched pattern {pattern.pattern!r}",
                    )
                )
                break

        low = current_message.lower()
        for word in self._triggers:
            if word in low:
                signals.append(
                    EscalationSignal(
                        kind="trigger_word",
                        confidence=0.9,
                        reason=f"detected trigger word: {word!r}",
                    )
                )
                break

        if self._explicit.search(current_message):
            signals.append(
                EscalationSignal(
                    kind="explicit_request",
                    confidence=1.0,
                    reason="user explicitly requested human contact",
                )
            )

        if history and _is_repetition(current_message, history, threshold=repeat_threshold):
            signals.append(
                EscalationSignal(
                    kind="repetition",
                    confidence=0.7,
                    reason=f"message repeats >= {repeat_threshold} time(s) in history",
                )
            )

        return signals


_default_detector = EscalationDetector()


def detect_escalation(
    *,
    current_message: str,
    history: Sequence[str] = (),
    repeat_threshold: int = 2,
) -> list[EscalationSignal]:
    """Retorna sinais detectados no ``current_message`` + ``history``."""
    return _default_detector.detect(
        current_message, history=history, repeat_threshold=repeat_threshold,
    )


def _is_repetition(current: str, history: Sequence[str], *, threshold: int) -> bool:
    """Heurística simples: normaliza + conta ocorrências em histórico."""
    target = _normalize(current)
    count = sum(1 for msg in history if _normalize(msg) == target)
    return count >= threshold


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())
