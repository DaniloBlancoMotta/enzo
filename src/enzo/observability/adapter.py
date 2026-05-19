"""Contrato abstrato para backends de observabilidade.

A maior parte dos backends fala OTLP via :mod:`opentelemetry.exporter.otlp`.
Esta interface existe para casos onde o backend exige integração custom
(ex: SDK proprietário) ou para mockar em testes sem TracerProvider real.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, runtime_checkable


@runtime_checkable
class ObservabilityBackend(Protocol):
    """Backend abstrato — pluggable via registry.

    Implementações conhecidas no MVP:

    - OTLP HTTP (``opentelemetry-exporter-otlp-proto-http``) — default
    - Console (``opentelemetry.sdk.trace.export.ConsoleSpanExporter``)
    """

    name: str

    def export(self, spans: Sequence[object]) -> None: ...
    def shutdown(self) -> None: ...
