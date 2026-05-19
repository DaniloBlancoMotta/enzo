"""Circuit breaker simples (CLOSED → OPEN → HALF_OPEN).

Estado:

- ``CLOSED``: tudo passa; falhas consecutivas incrementam contador.
- ``OPEN``: rejeita imediatamente até ``reset_after_s``; depois transita
  para ``HALF_OPEN``.
- ``HALF_OPEN``: permite **uma** tentativa; sucesso volta a ``CLOSED``,
  falha volta a ``OPEN`` resetando o relógio.

Sem heartbeat externo; estado é avaliado em :meth:`allow` / :meth:`record_*`
sob o relógio do processo. Para ambientes multi-processo, instâncias separadas
operam independentemente (aceitável no MVP single-host).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from enum import StrEnum
from threading import Lock
from typing import Any, TypeVar

from ..core.exceptions import EnzoError

_T = TypeVar("_T")


class CircuitState(StrEnum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitOpenError(EnzoError):
    """Tentativa rejeitada porque o circuit breaker está aberto."""


class CircuitBreaker:
    """Breaker simples com transições determinísticas."""

    def __init__(
        self,
        *,
        failure_threshold: int = 5,
        reset_after_s: float = 30.0,
    ) -> None:
        if failure_threshold < 1:
            raise ValueError("failure_threshold must be >= 1")
        if reset_after_s <= 0:
            raise ValueError("reset_after_s must be positive")
        self._failure_threshold = failure_threshold
        self._reset_after_s = reset_after_s
        self._lock = Lock()
        self._state = CircuitState.CLOSED
        self._consecutive_failures = 0
        self._opened_at: float | None = None
        self._half_open_in_progress = False

    @property
    def state(self) -> CircuitState:
        with self._lock:
            self._maybe_transition_locked()
            return self._state

    @property
    def consecutive_failures(self) -> int:
        with self._lock:
            return self._consecutive_failures

    def allow(self) -> bool:
        """Retorna ``True`` se a próxima chamada deve prosseguir."""
        with self._lock:
            self._maybe_transition_locked()
            if self._state == CircuitState.CLOSED:
                return True
            if self._state == CircuitState.OPEN:
                return False
            # HALF_OPEN — permite apenas uma tentativa
            if self._half_open_in_progress:
                return False
            self._half_open_in_progress = True
            return True

    def record_success(self) -> None:
        with self._lock:
            self._consecutive_failures = 0
            self._state = CircuitState.CLOSED
            self._opened_at = None
            self._half_open_in_progress = False

    def record_failure(self) -> None:
        with self._lock:
            self._consecutive_failures += 1
            if self._state == CircuitState.HALF_OPEN:
                self._state = CircuitState.OPEN
                self._opened_at = time.monotonic()
                self._half_open_in_progress = False
                return
            if self._consecutive_failures >= self._failure_threshold:
                self._state = CircuitState.OPEN
                self._opened_at = time.monotonic()

    def call(self, fn: Callable[..., _T], *args: Any, **kwargs: Any) -> _T:
        """Helper: chama ``fn`` sob proteção do breaker."""
        if not self.allow():
            raise CircuitOpenError(
                f"circuit is OPEN (failures={self._consecutive_failures}); "
                f"retry after ~{self._reset_after_s:.1f}s"
            )
        try:
            result = fn(*args, **kwargs)
        except Exception:
            self.record_failure()
            raise
        self.record_success()
        return result

    # ------- internal helpers -------

    def _maybe_transition_locked(self) -> None:
        if self._state == CircuitState.OPEN and self._opened_at is not None:
            elapsed = time.monotonic() - self._opened_at
            if elapsed >= self._reset_after_s:
                self._state = CircuitState.HALF_OPEN
                self._half_open_in_progress = False
