"""Timeout policy por categoria de operação."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class TimeoutCategory(StrEnum):
    """Categorias canônicas de operação que carregam timeout próprio."""

    TEXT = "text"
    REASONING = "reasoning"
    IMAGE = "image"
    RETRIEVAL = "retrieval"
    TOOL_CALL = "tool_call"


_DEFAULTS: dict[TimeoutCategory, float] = {
    TimeoutCategory.TEXT: 15.0,
    TimeoutCategory.REASONING: 40.0,
    TimeoutCategory.IMAGE: 60.0,
    TimeoutCategory.RETRIEVAL: 2.0,
    TimeoutCategory.TOOL_CALL: 5.0,
}


@dataclass(slots=True)
class TimeoutPolicy:
    """Policy mutável de timeouts. Threadsafe-leve (atribuições atômicas)."""

    timeouts: dict[TimeoutCategory, float] = field(default_factory=lambda: dict(_DEFAULTS))

    def get(self, category: TimeoutCategory) -> float:
        return self.timeouts.get(category, _DEFAULTS[category])

    def override(self, category: TimeoutCategory, seconds: float) -> None:
        if seconds <= 0:
            raise ValueError(f"timeout must be positive, got {seconds}")
        self.timeouts[category] = float(seconds)

    @classmethod
    def lenient(cls) -> TimeoutPolicy:
        """Multiplica defaults por 2x — usado em testes de carga."""
        return cls(timeouts={c: v * 2 for c, v in _DEFAULTS.items()})


def default_policy() -> TimeoutPolicy:
    """Singleton-like ponto de acesso. Cada chamada retorna uma instância nova
    para evitar mutação compartilhada acidental — política é por aplicação."""
    return TimeoutPolicy()
