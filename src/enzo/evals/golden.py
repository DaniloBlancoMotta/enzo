"""GoldenDataset loader + runner para N execuções por caso."""

from __future__ import annotations

import asyncio
import inspect
import logging
import statistics
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .asserts import AssertionResult, run_assert
from .schemas import CaseSpec, GoldenSpec

_LOG = logging.getLogger("enzo.evals.golden")

SkillFn = Callable[[str], str | Awaitable[str]]
JudgeFn = Callable[[str, str | None], bool]


def _load_yaml(path: Path) -> dict[str, Any]:
    try:
        import yaml  # type: ignore[import-untyped]
    except ImportError as exc:
        raise RuntimeError("Install enzo-agent[evals] for YAML support (pyyaml).") from exc
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: golden YAML must be a mapping at root")
    return data


@dataclass(slots=True, frozen=True)
class RunCase:
    """Resultado consolidado de N execuções de um caso."""

    case_id: str
    runs_attempted: int
    runs_completed: int
    passed: int
    pass_rate: float
    latencies_ms: tuple[float, ...]
    asserts: tuple[AssertionResult, ...]
    cost_usd: float = 0.0

    @property
    def runs(self) -> int:
        """Backward-compatible alias for runs_attempted."""
        return self.runs_attempted

    @property
    def latency_p95_ms(self) -> float:
        if not self.latencies_ms:
            return 0.0
        if len(self.latencies_ms) == 1:
            return self.latencies_ms[0]
        # P95 conservador para amostras pequenas: pega o maior dos 95%.
        return float(statistics.quantiles(self.latencies_ms, n=20)[-1])


@dataclass(slots=True, frozen=True)
class GoldenRunResult:
    """Resultado agregado de rodar um dataset completo."""

    name: str
    cases: tuple[RunCase, ...]
    total_runs: int
    total_passed: int

    @property
    def pass_rate(self) -> float:
        return self.total_passed / self.total_runs if self.total_runs else 0.0

    @property
    def avg_cost_usd(self) -> float:
        if not self.cases:
            return 0.0
        return sum(c.cost_usd for c in self.cases) / len(self.cases)

    @property
    def latency_p95_ms(self) -> float:
        flat: list[float] = []
        for c in self.cases:
            flat.extend(c.latencies_ms)
        if not flat:
            return 0.0
        if len(flat) == 1:
            return flat[0]
        return float(statistics.quantiles(flat, n=20)[-1])


@dataclass(slots=True)
class GoldenDataset:
    """Wrapper sobre :class:`GoldenSpec` + path original."""

    spec: GoldenSpec
    source: Path | None = field(default=None)

    @classmethod
    def load(cls, path: str | Path) -> GoldenDataset:
        p = Path(path)
        raw = _load_yaml(p)
        return cls(spec=GoldenSpec.from_mapping(raw), source=p)

    @classmethod
    def from_mapping(cls, raw: dict[str, Any]) -> GoldenDataset:
        return cls(spec=GoldenSpec.from_mapping(raw))


async def _maybe_await(value: str | Awaitable[str]) -> str:
    if inspect.isawaitable(value):
        return await value
    return value


def run_dataset(
    dataset: GoldenDataset,
    skill_fn: SkillFn,
    *,
    judge_fn: JudgeFn | None = None,
    cost_fn: Callable[[str, str], float] | None = None,
) -> GoldenRunResult:
    """Roda o dataset chamando ``skill_fn`` (sync ou async) por caso N vezes.

    :param skill_fn: ``(input) -> output`` ou ``async (input) -> output``.
    :param judge_fn: opcional, usado por asserts ``llm_judge``.
    :param cost_fn: opcional, ``(input, output) -> cost_usd``.
    """
    spec = dataset.spec
    cases_results: list[RunCase] = []
    total_runs = 0
    total_passed = 0

    for case in spec.cases:
        case_result = _run_case(case, skill_fn, spec.runs_per_case, judge_fn, cost_fn)
        cases_results.append(case_result)
        total_runs += case_result.runs_attempted
        total_passed += case_result.passed

    return GoldenRunResult(
        name=spec.name,
        cases=tuple(cases_results),
        total_runs=total_runs,
        total_passed=total_passed,
    )


def _run_case(
    case: CaseSpec,
    skill_fn: SkillFn,
    runs: int,
    judge_fn: JudgeFn | None,
    cost_fn: Callable[[str, str], float] | None,
) -> RunCase:
    is_async = inspect.iscoroutinefunction(skill_fn)
    latencies: list[float] = []
    asserts: list[AssertionResult] = []
    passed = 0
    cost_total = 0.0

    for _i in range(runs):
        t0 = time.perf_counter()
        try:
            if is_async:
                output = asyncio.run(_maybe_await(skill_fn(case.input)))
            else:
                raw_output = skill_fn(case.input)
                output = asyncio.run(_maybe_await(raw_output))  # captura async leaks
        except Exception as exc:
            _LOG.warning("case %s run failed: %s", case.id, exc)
            for spec in case.asserts:
                asserts.append(AssertionResult.failing(spec.kind, f"skill raised: {exc}"))
            continue

        latency_ms = (time.perf_counter() - t0) * 1000
        latencies.append(latency_ms)
        if cost_fn is not None:
            try:
                cost_total += float(cost_fn(case.input, output))
            except Exception as exc:
                _LOG.warning("cost_fn raised on case %s: %s", case.id, exc)

        case_assert_results = [run_assert(a, output, judge_fn=judge_fn) for a in case.asserts]
        asserts.extend(case_assert_results)
        # uma execução "passa" quando todos os asserts não-skip passaram.
        if all(r.passed or r.skipped for r in case_assert_results) and any(
            r.passed for r in case_assert_results
        ):
            passed += 1
        elif not case.asserts:
            # nenhum assertivo = run conta como passada se não houve erro
            passed += 1

    completed = len(latencies)
    denominator = completed or runs
    return RunCase(
        case_id=case.id,
        runs_attempted=runs,
        runs_completed=completed,
        passed=passed,
        pass_rate=passed / denominator if denominator else 0.0,
        latencies_ms=tuple(latencies),
        asserts=tuple(asserts),
        cost_usd=cost_total,
    )
