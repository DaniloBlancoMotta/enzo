"""Testes para enzo.latency (timeouts + circuit breaker)."""

from __future__ import annotations

import time

import pytest

from enzo.latency import CircuitBreaker, CircuitState, TimeoutCategory, TimeoutPolicy
from enzo.latency.circuit_breaker import CircuitOpenError


class TestTimeoutPolicy:
    def test_default_values(self) -> None:
        p = TimeoutPolicy()
        assert p.get(TimeoutCategory.TEXT) == 15.0
        assert p.get(TimeoutCategory.REASONING) == 40.0
        assert p.get(TimeoutCategory.RETRIEVAL) == 2.0

    def test_override(self) -> None:
        p = TimeoutPolicy()
        p.override(TimeoutCategory.TEXT, 30.0)
        assert p.get(TimeoutCategory.TEXT) == 30.0

    def test_override_rejects_non_positive(self) -> None:
        p = TimeoutPolicy()
        with pytest.raises(ValueError, match="positive"):
            p.override(TimeoutCategory.TEXT, 0.0)
        with pytest.raises(ValueError, match="positive"):
            p.override(TimeoutCategory.TEXT, -1.0)

    def test_lenient_doubles_defaults(self) -> None:
        p = TimeoutPolicy.lenient()
        assert p.get(TimeoutCategory.TEXT) == 30.0
        assert p.get(TimeoutCategory.RETRIEVAL) == 4.0


class TestCircuitBreaker:
    def test_initial_state_is_closed(self) -> None:
        cb = CircuitBreaker()
        assert cb.state is CircuitState.CLOSED
        assert cb.allow()

    def test_opens_after_threshold(self) -> None:
        cb = CircuitBreaker(failure_threshold=3)
        for _ in range(3):
            cb.record_failure()
        assert cb.state is CircuitState.OPEN
        assert not cb.allow()

    def test_record_success_resets(self) -> None:
        cb = CircuitBreaker(failure_threshold=3)
        cb.record_failure()
        cb.record_failure()
        cb.record_success()
        assert cb.consecutive_failures == 0
        assert cb.state is CircuitState.CLOSED

    def test_transitions_to_half_open_after_reset(self) -> None:
        cb = CircuitBreaker(failure_threshold=2, reset_after_s=0.05)
        cb.record_failure()
        cb.record_failure()
        assert cb.state is CircuitState.OPEN
        time.sleep(0.06)
        assert cb.state is CircuitState.HALF_OPEN

    def test_half_open_allows_single_probe(self) -> None:
        cb = CircuitBreaker(failure_threshold=1, reset_after_s=0.05)
        cb.record_failure()
        time.sleep(0.06)
        # First call allowed (probe), second not
        assert cb.allow()
        assert not cb.allow()

    def test_half_open_success_closes(self) -> None:
        cb = CircuitBreaker(failure_threshold=1, reset_after_s=0.05)
        cb.record_failure()
        time.sleep(0.06)
        assert cb.allow()
        cb.record_success()
        assert cb.state is CircuitState.CLOSED
        assert cb.allow()

    def test_half_open_failure_reopens(self) -> None:
        cb = CircuitBreaker(failure_threshold=1, reset_after_s=0.05)
        cb.record_failure()
        time.sleep(0.06)
        cb.allow()  # probe
        cb.record_failure()
        assert cb.state is CircuitState.OPEN

    def test_call_helper_success(self) -> None:
        cb = CircuitBreaker()
        result = cb.call(lambda: 42)
        assert result == 42
        assert cb.state is CircuitState.CLOSED

    def test_call_helper_failure_counts(self) -> None:
        cb = CircuitBreaker(failure_threshold=2)

        def boom() -> None:
            raise RuntimeError("nope")

        with pytest.raises(RuntimeError):
            cb.call(boom)
        with pytest.raises(RuntimeError):
            cb.call(boom)
        assert cb.state is CircuitState.OPEN

    def test_call_helper_rejects_when_open(self) -> None:
        cb = CircuitBreaker(failure_threshold=1, reset_after_s=10)
        cb.record_failure()
        with pytest.raises(CircuitOpenError, match="OPEN"):
            cb.call(lambda: 1)

    def test_rejects_invalid_config(self) -> None:
        with pytest.raises(ValueError, match=">= 1"):
            CircuitBreaker(failure_threshold=0)
        with pytest.raises(ValueError, match="positive"):
            CircuitBreaker(reset_after_s=0)
