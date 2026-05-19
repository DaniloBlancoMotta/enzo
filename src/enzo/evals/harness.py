"""Harness para integração em CI — compara resultado contra SLO + baseline.

Pode ser usado por pytest (ver ``tests/eval/test_harness.py``) ou por
:command:`enzo` CLI no futuro. Falha quando SLO é violado ou regressão > delta.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .golden import GoldenRunResult
from .schemas import SLOSpec


@dataclass(slots=True, frozen=True)
class SLODiff:
    """Comparação de uma métrica contra SLO + baseline opcional."""

    name: str
    actual: float
    threshold: float | None
    baseline: float | None
    delta_abs: float | None
    passed: bool
    reason: str = ""


@dataclass(slots=True)
class HarnessReport:
    """Resumo do que aconteceu em uma execução de harness."""

    dataset_name: str
    pass_rate: float
    latency_p95_ms: float
    cost_avg_usd: float
    diffs: list[SLODiff] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(d.passed for d in self.diffs)

    def as_dict(self) -> dict[str, Any]:
        return {
            "dataset": self.dataset_name,
            "pass_rate": self.pass_rate,
            "latency_p95_ms": self.latency_p95_ms,
            "cost_avg_usd": self.cost_avg_usd,
            "diffs": [asdict(d) for d in self.diffs],
            "ok": self.ok,
        }

    def to_json(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.as_dict(), indent=2), encoding="utf-8")


def run_harness(
    result: GoldenRunResult,
    slo: SLOSpec,
    *,
    baseline: dict[str, float] | None = None,
    pass_rate_regression_max: float = 0.05,
    latency_regression_pct: float = 0.15,
    cost_regression_pct: float = 0.20,
) -> HarnessReport:
    """Constrói o relatório comparando ``result`` contra ``slo`` e ``baseline``.

    :param baseline: opcional, dict com ``pass_rate``, ``latency_p95_ms``,
        ``cost_avg_usd`` da execução anterior. Se presente, regressões
        relativas são computadas com os thresholds dados.
    """
    diffs: list[SLODiff] = []

    # SLO: pass_rate mínimo
    diffs.append(
        _check_min(
            "pass_rate",
            actual=result.pass_rate,
            threshold=slo.pass_rate_min,
        )
    )

    # SLO: latency_p95 máximo (se definido)
    if slo.latency_p95_ms_max is not None:
        diffs.append(
            _check_max(
                "latency_p95_ms",
                actual=result.latency_p95_ms,
                threshold=slo.latency_p95_ms_max,
            )
        )

    # SLO: cost máximo
    if slo.cost_per_request_usd_max is not None:
        diffs.append(
            _check_max(
                "cost_avg_usd",
                actual=result.avg_cost_usd,
                threshold=slo.cost_per_request_usd_max,
            )
        )

    if baseline:
        diffs.append(
            _check_regression_drop(
                "pass_rate",
                actual=result.pass_rate,
                baseline=baseline.get("pass_rate"),
                max_drop=pass_rate_regression_max,
            )
        )
        diffs.append(
            _check_regression_growth(
                "latency_p95_ms",
                actual=result.latency_p95_ms,
                baseline=baseline.get("latency_p95_ms"),
                max_growth_pct=latency_regression_pct,
            )
        )
        diffs.append(
            _check_regression_growth(
                "cost_avg_usd",
                actual=result.avg_cost_usd,
                baseline=baseline.get("cost_avg_usd"),
                max_growth_pct=cost_regression_pct,
            )
        )

    return HarnessReport(
        dataset_name=result.name,
        pass_rate=result.pass_rate,
        latency_p95_ms=result.latency_p95_ms,
        cost_avg_usd=result.avg_cost_usd,
        diffs=diffs,
    )


def _check_min(name: str, *, actual: float, threshold: float) -> SLODiff:
    passed = actual >= threshold
    return SLODiff(
        name=f"slo.{name}.min",
        actual=actual,
        threshold=threshold,
        baseline=None,
        delta_abs=actual - threshold,
        passed=passed,
        reason="" if passed else f"{actual:.4f} < min {threshold:.4f}",
    )


def _check_max(name: str, *, actual: float, threshold: float) -> SLODiff:
    passed = actual <= threshold
    return SLODiff(
        name=f"slo.{name}.max",
        actual=actual,
        threshold=threshold,
        baseline=None,
        delta_abs=actual - threshold,
        passed=passed,
        reason="" if passed else f"{actual:.4f} > max {threshold:.4f}",
    )


def _check_regression_drop(
    name: str, *, actual: float, baseline: float | None, max_drop: float
) -> SLODiff:
    if baseline is None:
        return SLODiff(
            name=f"regression.{name}.drop",
            actual=actual,
            threshold=None,
            baseline=None,
            delta_abs=None,
            passed=True,
            reason="no baseline; skipped",
        )
    drop = baseline - actual
    passed = drop <= max_drop
    return SLODiff(
        name=f"regression.{name}.drop",
        actual=actual,
        threshold=max_drop,
        baseline=baseline,
        delta_abs=drop,
        passed=passed,
        reason="" if passed else f"{name} dropped {drop:.4f} > max {max_drop:.4f}",
    )


def _check_regression_growth(
    name: str, *, actual: float, baseline: float | None, max_growth_pct: float
) -> SLODiff:
    if baseline is None or baseline == 0:
        return SLODiff(
            name=f"regression.{name}.growth",
            actual=actual,
            threshold=None,
            baseline=baseline,
            delta_abs=None,
            passed=True,
            reason="no baseline; skipped",
        )
    growth = (actual - baseline) / baseline
    passed = growth <= max_growth_pct
    return SLODiff(
        name=f"regression.{name}.growth",
        actual=actual,
        threshold=max_growth_pct,
        baseline=baseline,
        delta_abs=growth,
        passed=passed,
        reason=("" if passed else f"{name} grew {growth * 100:.1f}% > {max_growth_pct * 100:.1f}%"),
    )
