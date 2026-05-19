"""Contrato base de toda skill em Enzo.

Decisão arquitetural D-002 (DESIGN_ENZO_AGENT.md): observabilidade não é
addon, é contrato. Toda skill **deve** herdar de :class:`ObservableSkill`.
A metaclass envolve ``run`` (sync ou async) em um span OpenTelemetry
automático, tornando impossível esquecer instrumentação. Quem tentar herdar
sem implementar ``run`` recebe :class:`ObservableSkillContractError` no
momento da definição da classe — não em runtime.
"""

from __future__ import annotations

import inspect
from abc import ABC, ABCMeta, abstractmethod
from collections.abc import Awaitable, Callable
from functools import wraps
from typing import Any

from opentelemetry import trace
from opentelemetry.trace import SpanKind, Status, StatusCode, Tracer

from .context import current_session
from .exceptions import ObservableSkillContractError

_tracer = trace.get_tracer("enzo.skill")


def set_skill_tracer(tracer: Tracer) -> None:
    """Replace the module-level tracer used by ObservableSkill wrappers.

    Useful in tests to inject a no-op or custom tracer without requiring
    OTel global configuration before import.
    """
    global _tracer
    _tracer = tracer


def _build_span_attributes(cls_name: str) -> dict[str, str]:
    session = current_session()
    attrs: dict[str, str] = {"enzo.skill": cls_name}
    if session is not None:
        attrs["enzo.session_id"] = session.id
        if session.user_id:
            attrs["enzo.user_id"] = session.user_id
        if session.intent:
            attrs["enzo.intent"] = session.intent
    return attrs


def _wrap_sync(cls_name: str, fn: Callable[..., Any]) -> Callable[..., Any]:
    @wraps(fn)
    def wrapper(self: Any, *args: Any, **kwargs: Any) -> Any:
        with _tracer.start_as_current_span(
            f"skill.{cls_name}.run",
            kind=SpanKind.INTERNAL,
            attributes=_build_span_attributes(cls_name),
        ) as span:
            try:
                result = fn(self, *args, **kwargs)
                span.set_status(Status(StatusCode.OK))
                return result
            except Exception as exc:
                span.set_status(Status(StatusCode.ERROR, str(exc)))
                span.record_exception(exc)
                raise

    return wrapper


def _wrap_async(cls_name: str, fn: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
    @wraps(fn)
    async def wrapper(self: Any, *args: Any, **kwargs: Any) -> Any:
        with _tracer.start_as_current_span(
            f"skill.{cls_name}.run",
            kind=SpanKind.INTERNAL,
            attributes=_build_span_attributes(cls_name),
        ) as span:
            try:
                result = await fn(self, *args, **kwargs)
                span.set_status(Status(StatusCode.OK))
                return result
            except Exception as exc:
                span.set_status(Status(StatusCode.ERROR, str(exc)))
                span.record_exception(exc)
                raise

    return wrapper


class _ObservableSkillMeta(ABCMeta):
    """Metaclass que aplica span automaticamente ao ``run`` de cada subclasse."""

    def __new__(
        mcs,
        name: str,
        bases: tuple[type, ...],
        namespace: dict[str, Any],
        **kwargs: Any,
    ) -> _ObservableSkillMeta:
        cls = super().__new__(mcs, name, bases, namespace, **kwargs)

        # A própria base não é envolvida.
        if name == "ObservableSkill":
            return cls

        run = namespace.get("run")
        if run is None:
            # ``__init_subclass__`` em ``ObservableSkill`` cuida da mensagem de erro.
            return cls

        if inspect.iscoroutinefunction(run):
            cls.run = _wrap_async(name, run)  # type: ignore[attr-defined]
        else:
            cls.run = _wrap_sync(name, run)  # type: ignore[attr-defined]

        # Marca a classe como instrumentada — usado pelo pre-commit hook.
        cls.__enzo_observable__ = True  # type: ignore[attr-defined]
        return cls


class ObservableSkill(ABC, metaclass=_ObservableSkillMeta):
    """Base abstrata de toda skill.

    Subclasses **devem** implementar :meth:`run`. A metaclass envolve esse
    método em um span ``skill.<ClassName>.run`` (kind ``INTERNAL``) com os
    atributos da sessão corrente.

    Funciona com ``run`` síncrono ou assíncrono — a metaclass detecta e
    instrumenta apropriadamente.

    >>> class HelloSkill(ObservableSkill):
    ...     def run(self, name: str) -> str:
    ...         return f"Hello, {name}!"
    """

    __enzo_observable__: bool = True

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        # Subclasses devem definir ``run`` concretamente (a menos que sejam abstratas).
        is_abstract = bool(getattr(cls, "__abstractmethods__", set()))
        if "run" not in cls.__dict__ and not is_abstract:
            raise ObservableSkillContractError(
                f"{cls.__name__} must implement run() (ObservableSkill contract).",
            )

    @abstractmethod
    def run(self, *args: Any, **kwargs: Any) -> Any:
        """Implementado por cada skill. Pode ser sync ou async.

        Não decorate com ``@trace`` — a metaclass cuida disso.
        """
