"""Filtro de PII pré-export.

Wraps qualquer ``SpanExporter`` aplicando :func:`enzo.compliance.pii_masking.mask`
em atributos string sensíveis antes de exportar. Garantia (DESIGN D-002 / R2):
PII não chega a sink algum sem passar por masking.

Atributos cobertos por padrão:

- ``llm.invocation_parameters``
- ``llm.prompt``
- ``tool.parameters``
- ``retrieval.query``
- ``enzo.user_id`` (mascarado se contém formato PII)

Atributos adicionais podem ser incluídos via ``extra_attrs=``.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    SpanExporter,
    SpanExportResult,
)

from ..compliance.pii_masking import mask

_DEFAULT_SENSITIVE_KEYS = (
    "llm.invocation_parameters",
    "llm.prompt",
    "tool.parameters",
    "retrieval.query",
    "enzo.user_id",
)


class _MaskedSpan:
    """Proxy read-only de ``ReadableSpan`` com atributos mascarados.

    Implementa a superfície que exporters OTLP / Console acessam — não tenta
    ser ``ReadableSpan`` completo (Pydantic-style), apenas suficiente para
    serialização.
    """

    __slots__ = ("_masked_attrs", "_orig")

    def __init__(self, orig: ReadableSpan, masked_attrs: dict[str, Any]) -> None:
        self._orig = orig
        self._masked_attrs = masked_attrs

    @property
    def attributes(self) -> dict[str, Any]:
        return self._masked_attrs

    def __getattr__(self, item: str) -> Any:
        return getattr(self._orig, item)


class PIIFilteringExporter(SpanExporter):
    """SpanExporter wrapper que aplica PII masking antes de delegar."""

    def __init__(
        self,
        inner: SpanExporter,
        *,
        extra_attrs: Sequence[str] = (),
    ) -> None:
        self._inner = inner
        self._keys = tuple({*_DEFAULT_SENSITIVE_KEYS, *extra_attrs})

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        masked = [self._mask_span(s) for s in spans]
        return self._inner.export(masked)

    def shutdown(self) -> None:
        self._inner.shutdown()

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        flush = getattr(self._inner, "force_flush", None)
        if flush is None:
            return True
        return bool(flush(timeout_millis))

    def _mask_span(self, span: ReadableSpan) -> Any:
        attrs = dict(span.attributes or {})
        changed = False
        for key in self._keys:
            value = attrs.get(key)
            if isinstance(value, str):
                result = mask(value)
                if result.changed:
                    attrs[key] = result.text
                    changed = True
        if not changed:
            return span
        return _MaskedSpan(span, attrs)


class PIIFilteringProcessor(BatchSpanProcessor):
    """Conveniência: BatchSpanProcessor já wrappeado com PII filter."""

    def __init__(
        self,
        exporter: SpanExporter,
        *,
        extra_attrs: Sequence[str] = (),
        **kwargs: Any,
    ) -> None:
        wrapped = PIIFilteringExporter(exporter, extra_attrs=extra_attrs)
        super().__init__(wrapped, **kwargs)


def attach_pii_filter(provider: Any, exporter: SpanExporter) -> None:
    """Atalho: registra um BatchSpanProcessor com PII filter no ``provider``."""
    provider.add_span_processor(PIIFilteringProcessor(exporter))
