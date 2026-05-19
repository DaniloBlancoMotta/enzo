"""Propagação de contexto entre camadas (session / intent / decision).

Usa :mod:`contextvars` para que cada request mantenha sua sessão sem precisar
passar argumentos manualmente. Toda chamada de skill instrumentada
(``ObservableSkill.run``) lê ``current_session()`` para anexar atributos ao
span e ao audit log.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field


@dataclass(slots=True)
class EnzoSession:
    """Contexto leve carregado por toda a chain de uma request."""

    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str | None = None
    intent: str | None = None
    decision: str | None = None
    safety_trigger: str | None = None

    def with_intent(self, intent: str) -> EnzoSession:
        self.intent = intent
        return self

    def with_decision(self, decision: str) -> EnzoSession:
        self.decision = decision
        return self


_current: ContextVar[EnzoSession | None] = ContextVar("enzo_session", default=None)


def current_session() -> EnzoSession | None:
    """Retorna a sessão ativa ou ``None`` se nenhum contexto foi aberto."""
    return _current.get()


def set_session(session: EnzoSession) -> None:
    """Substitui a sessão ativa (use ``session_scope`` quando possível)."""
    _current.set(session)


@contextmanager
def session_scope(session: EnzoSession | None = None) -> Iterator[EnzoSession]:
    """Context manager que abre uma sessão e a fecha ao sair.

    >>> with session_scope() as sess:
    ...     sess.intent = "answer_question"
    ...     ...
    """
    sess = session or EnzoSession()
    token = _current.set(sess)
    try:
        yield sess
    finally:
        _current.reset(token)
