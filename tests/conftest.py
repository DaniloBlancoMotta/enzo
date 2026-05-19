"""Fixtures globais para a suite de testes.

Configuramos um único ``TracerProvider`` com ``InMemorySpanExporter`` para
todo o run — OTel não permite substituir o provider global após inicialização.
Tests que precisam inspecionar spans usam a fixture ``span_exporter``.
"""

from __future__ import annotations

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

_PROVIDER = TracerProvider()
_EXPORTER = InMemorySpanExporter()
_PROVIDER.add_span_processor(SimpleSpanProcessor(_EXPORTER))
trace.set_tracer_provider(_PROVIDER)


@pytest.fixture()
def span_exporter() -> InMemorySpanExporter:
    """Limpa e devolve o exporter compartilhado."""
    _EXPORTER.clear()
    return _EXPORTER
