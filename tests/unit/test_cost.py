"""Testes para enzo.cost."""

from __future__ import annotations

from pathlib import Path

import pytest

from enzo.compliance.audit_log import AuditLog
from enzo.cost import CostTracker, Pricing, register_pricing
from enzo.cost.tracker import pricing_for


class TestPricing:
    def test_cost_calculation(self) -> None:
        p = Pricing(input_per_million=3.0, output_per_million=15.0)
        # 1000 input + 500 output → 3.0 * 1e3/1e6 + 15.0 * 5e2/1e6 = 0.003 + 0.0075 = 0.0105
        assert p.cost(1000, 500) == pytest.approx(0.0105)

    def test_unknown_model_zero_cost(self) -> None:
        assert pricing_for("nonexistent").cost(1000, 1000) == 0.0

    def test_register_custom_pricing(self) -> None:
        register_pricing("my-private-model", Pricing(1.0, 2.0))
        assert pricing_for("my-private-model").cost(1_000_000, 0) == pytest.approx(1.0)


class TestCostTracker:
    def test_records_event(self) -> None:
        tracker = CostTracker()
        event = tracker.record(model="claude-sonnet-4-6", tokens_in=1000, tokens_out=500)
        assert event.tokens_in == 1000
        assert event.cost_usd == pytest.approx(0.003 + 0.0075)
        assert tracker.total_cost_usd == pytest.approx(0.003 + 0.0075)

    def test_accumulates_totals(self) -> None:
        tracker = CostTracker()
        tracker.record(model="claude-sonnet-4-6", tokens_in=100, tokens_out=50)
        tracker.record(model="claude-sonnet-4-6", tokens_in=200, tokens_out=100)
        assert tracker.total_tokens_in == 300
        assert tracker.total_tokens_out == 150
        assert len(tracker.events) == 2

    def test_records_to_audit_log(self, tmp_path: Path) -> None:
        log = AuditLog(tmp_path / "audit.db")
        tracker = CostTracker()
        tracker.record(
            model="claude-haiku-4-5",
            tokens_in=1000,
            tokens_out=200,
            feature="rag",
            user_id="u-1",
            audit_log=log,
            session_id="s-1",
        )
        records = log.replay("s-1")
        assert len(records) == 1
        assert records[0].cost_usd == pytest.approx(0.0016)  # 1000*0.8/1M + 200*4/1M
        assert records[0].payload["feature"] == "rag"
        log.close()

    def test_dimensions_in_event(self) -> None:
        tracker = CostTracker()
        event = tracker.record(
            model="gpt-4o",
            tokens_in=10,
            tokens_out=5,
            feature="chat",
            user_id="user-x",
        )
        assert event.feature == "chat"
        assert event.user_id == "user-x"
        assert event.total_tokens == 15
