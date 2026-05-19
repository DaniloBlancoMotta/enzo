"""Testes para enzo.core.observable_skill — contrato ObservableSkill."""

from __future__ import annotations

import asyncio

import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)

from enzo import ObservableSkill, ObservableSkillContractError
from enzo.core.context import EnzoSession, session_scope


@pytest.fixture()
def spans(span_exporter: InMemorySpanExporter) -> InMemorySpanExporter:
    """Alias do span_exporter compartilhado em conftest."""
    return span_exporter


class TestContract:
    def test_skill_without_run_is_rejected(self) -> None:
        with pytest.raises(ObservableSkillContractError, match="must implement run"):

            class BadSkill(ObservableSkill):
                pass

    def test_skill_with_run_is_accepted(self) -> None:
        class GoodSkill(ObservableSkill):
            def run(self, x: int) -> int:
                return x * 2

        assert GoodSkill().run(21) == 42

    def test_subclass_marked_observable(self) -> None:
        class MarkedSkill(ObservableSkill):
            def run(self) -> None:
                return None

        assert MarkedSkill.__enzo_observable__ is True


class TestSyncInstrumentation:
    def test_span_created_for_sync_run(self, spans: InMemorySpanExporter) -> None:
        class SyncSkill(ObservableSkill):
            def run(self, name: str) -> str:
                return f"hi {name}"

        SyncSkill().run("anna")
        finished = spans.get_finished_spans()
        names = [s.name for s in finished]
        assert "skill.SyncSkill.run" in names

    def test_span_has_skill_attribute(self, spans: InMemorySpanExporter) -> None:
        class AttrSkill(ObservableSkill):
            def run(self) -> None:
                return None

        AttrSkill().run()
        span = spans.get_finished_spans()[-1]
        assert span.attributes.get("enzo.skill") == "AttrSkill"

    def test_span_carries_session_id(self, spans: InMemorySpanExporter) -> None:
        class SessSkill(ObservableSkill):
            def run(self) -> None:
                return None

        with session_scope(EnzoSession(id="sess-xyz", user_id="u-1", intent="ask")):
            SessSkill().run()
        span = spans.get_finished_spans()[-1]
        assert span.attributes.get("enzo.session_id") == "sess-xyz"
        assert span.attributes.get("enzo.user_id") == "u-1"
        assert span.attributes.get("enzo.intent") == "ask"

    def test_span_records_exception(self, spans: InMemorySpanExporter) -> None:
        class FailSkill(ObservableSkill):
            def run(self) -> None:
                raise ValueError("nope")

        with pytest.raises(ValueError, match="nope"):
            FailSkill().run()
        span = spans.get_finished_spans()[-1]
        # Status code 2 = ERROR em OTel
        assert span.status.status_code.value == 2
        assert any(ev.name == "exception" for ev in span.events)


class TestAsyncInstrumentation:
    def test_async_run_is_wrapped(self, spans: InMemorySpanExporter) -> None:
        class AsyncSkill(ObservableSkill):
            async def run(self, x: int) -> int:
                await asyncio.sleep(0)
                return x + 1

        result = asyncio.run(AsyncSkill().run(41))
        assert result == 42
        span = spans.get_finished_spans()[-1]
        assert span.name == "skill.AsyncSkill.run"

    def test_async_exception_recorded(self, spans: InMemorySpanExporter) -> None:
        class AFailSkill(ObservableSkill):
            async def run(self) -> None:
                raise RuntimeError("oops")

        with pytest.raises(RuntimeError, match="oops"):
            asyncio.run(AFailSkill().run())
        span = spans.get_finished_spans()[-1]
        assert span.status.status_code.value == 2
