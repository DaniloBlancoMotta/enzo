"""Context managers que produzem spans tipados com atributos OpenInference.

Convenções (alinhadas com OpenInference semantic conventions 0.1.x):

- ``openinference.span.kind`` ∈ {``LLM``, ``RETRIEVER``, ``TOOL``, ``EVAL``}
- ``llm.provider`` / ``llm.model_name`` / ``llm.token_count.*``
- ``retrieval.documents.count`` / ``retrieval.query``
- ``tool.name`` / ``tool.parameters``
- ``enzo.skill`` / ``enzo.session_id`` (injetados automaticamente por
  ``ObservableSkill``)

Cada helper retorna o span ativo para que o caller possa adicionar
atributos próprios.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from opentelemetry import trace
from opentelemetry.trace import Span, SpanKind, Status, StatusCode

_tracer = trace.get_tracer("enzo.observability")


@contextmanager
def llm_call_span(
    *,
    provider: str,
    model: str,
    invocation: dict[str, Any] | None = None,
) -> Iterator[Span]:
    """Span ``llm.call`` para qualquer chamada a um modelo de linguagem."""
    attrs = {
        "openinference.span.kind": "LLM",
        "llm.provider": provider,
        "llm.model_name": model,
    }
    if invocation:
        attrs["llm.invocation_parameters"] = json.dumps(
            invocation, ensure_ascii=False, separators=(",", ":")
        )
    with _tracer.start_as_current_span("llm.call", kind=SpanKind.CLIENT, attributes=attrs) as span:
        try:
            yield span
            span.set_status(Status(StatusCode.OK))
        except Exception as exc:
            span.set_status(Status(StatusCode.ERROR, str(exc)))
            span.record_exception(exc)
            raise


@contextmanager
def retrieval_span(
    *,
    query: str,
    index: str | None = None,
    top_k: int | None = None,
) -> Iterator[Span]:
    """Span ``retrieval`` para chamadas a vector store / search."""
    attrs: dict[str, Any] = {
        "openinference.span.kind": "RETRIEVER",
        "retrieval.query": query,
    }
    if index:
        attrs["retrieval.index"] = index
    if top_k is not None:
        attrs["retrieval.top_k"] = top_k
    with _tracer.start_as_current_span("retrieval", kind=SpanKind.CLIENT, attributes=attrs) as span:
        try:
            yield span
            span.set_status(Status(StatusCode.OK))
        except Exception as exc:
            span.set_status(Status(StatusCode.ERROR, str(exc)))
            span.record_exception(exc)
            raise


@contextmanager
def tool_call_span(
    *,
    tool_name: str,
    parameters: dict[str, Any] | None = None,
) -> Iterator[Span]:
    """Span ``tool.call`` para invocação de ferramenta (Python ou externa)."""
    attrs: dict[str, Any] = {
        "openinference.span.kind": "TOOL",
        "tool.name": tool_name,
    }
    if parameters:
        attrs["tool.parameters"] = json.dumps(parameters, ensure_ascii=False, separators=(",", ":"))
    with _tracer.start_as_current_span(
        f"tool.{tool_name}", kind=SpanKind.INTERNAL, attributes=attrs
    ) as span:
        try:
            yield span
            span.set_status(Status(StatusCode.OK))
        except Exception as exc:
            span.set_status(Status(StatusCode.ERROR, str(exc)))
            span.record_exception(exc)
            raise


@contextmanager
def eval_span(
    *,
    name: str,
    metric: str | None = None,
) -> Iterator[Span]:
    """Span ``eval`` para execução de eval em produção ou CI."""
    attrs: dict[str, Any] = {
        "openinference.span.kind": "EVAL",
        "eval.name": name,
    }
    if metric:
        attrs["eval.metric"] = metric
    with _tracer.start_as_current_span(
        f"eval.{name}", kind=SpanKind.INTERNAL, attributes=attrs
    ) as span:
        try:
            yield span
            span.set_status(Status(StatusCode.OK))
        except Exception as exc:
            span.set_status(Status(StatusCode.ERROR, str(exc)))
            span.record_exception(exc)
            raise
