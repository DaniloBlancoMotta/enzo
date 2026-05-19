"""Testes para enzo.observability (spans tipados + pii_filter)."""

from __future__ import annotations

from collections.abc import Sequence

import pytest
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExportResult
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from enzo.observability import (
    eval_span,
    llm_call_span,
    retrieval_span,
    tool_call_span,
)
from enzo.observability.pii_filter import (
    PIIFilteringExporter,
    PIIFilteringProcessor,
    attach_pii_filter,
)


@pytest.fixture()
def exporter(span_exporter: InMemorySpanExporter) -> InMemorySpanExporter:
    """Alias para retrocompat — usa o exporter compartilhado em conftest."""
    return span_exporter


# ---------- Typed spans ----------


class TestTypedSpans:
    def test_llm_call_span_emits_openinference_attrs(self, exporter: InMemorySpanExporter) -> None:
        with llm_call_span(
            provider="anthropic",
            model="claude-sonnet-4-6",
            invocation={"max_tokens": 64},
        ) as span:
            span.set_attribute("llm.token_count.total", 42)
        finished = exporter.get_finished_spans()
        assert finished[-1].name == "llm.call"
        attrs = dict(finished[-1].attributes or {})
        assert attrs["openinference.span.kind"] == "LLM"
        assert attrs["llm.provider"] == "anthropic"
        assert attrs["llm.model_name"] == "claude-sonnet-4-6"
        assert "max_tokens" in attrs["llm.invocation_parameters"]

    def test_llm_call_span_records_exception(self, exporter: InMemorySpanExporter) -> None:
        with (
            pytest.raises(RuntimeError, match="bad"),
            llm_call_span(provider="x", model="m"),
        ):
            raise RuntimeError("bad")
        span = exporter.get_finished_spans()[-1]
        assert span.status.status_code.value == 2

    def test_retrieval_span(self, exporter: InMemorySpanExporter) -> None:
        with retrieval_span(query="capital do Brasil", index="kb", top_k=5):
            pass
        span = exporter.get_finished_spans()[-1]
        attrs = dict(span.attributes or {})
        assert attrs["openinference.span.kind"] == "RETRIEVER"
        assert attrs["retrieval.query"] == "capital do Brasil"
        assert attrs["retrieval.top_k"] == 5

    def test_tool_call_span(self, exporter: InMemorySpanExporter) -> None:
        with tool_call_span(tool_name="search", parameters={"q": "rio"}):
            pass
        span = exporter.get_finished_spans()[-1]
        assert span.name == "tool.search"
        attrs = dict(span.attributes or {})
        assert attrs["tool.name"] == "search"
        assert '"q":"rio"' in attrs["tool.parameters"]

    def test_eval_span(self, exporter: InMemorySpanExporter) -> None:
        with eval_span(name="golden_qa", metric="pass_rate"):
            pass
        span = exporter.get_finished_spans()[-1]
        assert span.name == "eval.golden_qa"
        attrs = dict(span.attributes or {})
        assert attrs["openinference.span.kind"] == "EVAL"


# ---------- PII Filtering ----------


class _CapturingExporter:
    """Mini SpanExporter que coleta o que recebe (mock leve)."""

    def __init__(self) -> None:
        self.received: list[Sequence[ReadableSpan]] = []
        self.shutdown_called = False

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        self.received.append(spans)
        return SpanExportResult.SUCCESS

    def shutdown(self) -> None:
        self.shutdown_called = True

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True


class TestPIIFilter:
    def test_masks_query_with_email(self) -> None:
        provider = TracerProvider()
        capture = _CapturingExporter()
        processor = PIIFilteringProcessor(capture)
        provider.add_span_processor(processor)
        tracer = provider.get_tracer("test")
        with tracer.start_as_current_span(
            "retrieval",
            attributes={
                "retrieval.query": "buscar histórico de foo@bar.com",
            },
        ):
            pass
        processor.force_flush()
        assert capture.received
        attrs = dict(capture.received[-1][0].attributes or {})
        assert "<MASKED:EMAIL>" in attrs["retrieval.query"]
        assert "foo@bar" not in attrs["retrieval.query"]
        provider.shutdown()

    def test_passes_through_clean_attrs(self) -> None:
        provider = TracerProvider()
        capture = _CapturingExporter()
        processor = PIIFilteringProcessor(capture)
        provider.add_span_processor(processor)
        tracer = provider.get_tracer("test")
        with tracer.start_as_current_span(
            "retrieval",
            attributes={
                "retrieval.query": "qual a capital do Brasil",
            },
        ):
            pass
        processor.force_flush()
        attrs = dict(capture.received[-1][0].attributes or {})
        assert attrs["retrieval.query"] == "qual a capital do Brasil"
        provider.shutdown()

    def test_extra_attrs_are_masked(self) -> None:
        provider = TracerProvider()
        capture = _CapturingExporter()
        wrapped = PIIFilteringExporter(capture, extra_attrs=("custom.payload",))
        provider.add_span_processor(SimpleSpanProcessor(wrapped))
        tracer = provider.get_tracer("test")
        with tracer.start_as_current_span(
            "op",
            attributes={
                "custom.payload": "cpf 123.456.789-00",
            },
        ):
            pass
        attrs = dict(capture.received[-1][0].attributes or {})
        assert "<MASKED:CPF>" in attrs["custom.payload"]
        provider.shutdown()

    def test_attach_pii_filter_helper(self) -> None:
        provider = TracerProvider()
        capture = _CapturingExporter()
        attach_pii_filter(provider, capture)
        tracer = provider.get_tracer("test")
        with tracer.start_as_current_span(
            "llm.call",
            attributes={
                "llm.prompt": "meu email é alice@example.com, ajude",
            },
        ):
            pass
        provider.shutdown()
        attrs = dict(capture.received[-1][0].attributes or {})
        assert "<MASKED:EMAIL>" in attrs["llm.prompt"]

    def test_shutdown_propagates(self) -> None:
        capture = _CapturingExporter()
        wrapped = PIIFilteringExporter(capture)
        wrapped.shutdown()
        assert capture.shutdown_called
