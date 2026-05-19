"""Testes para enzo.evals (schemas, asserts, golden runner, harness)."""

from __future__ import annotations

from pathlib import Path

import pytest

from enzo.evals import (
    AssertSpec,
    GoldenDataset,
    SLOSpec,
    run_assert,
    run_dataset,
    run_harness,
)
from enzo.evals.schemas import CaseSpec, GoldenSpec

GOLDEN_YAML = Path(__file__).parent.parent / "eval" / "golden" / "rag_observado.yaml"


# -------------------- Schemas --------------------


class TestSchemas:
    def test_slo_defaults_empty_dict(self) -> None:
        s = SLOSpec.from_mapping({})
        assert s.pass_rate_min == 0.0
        assert s.latency_p95_ms_max is None

    def test_golden_requires_cases(self) -> None:
        with pytest.raises(ValueError, match="no cases"):
            GoldenSpec.from_mapping({"name": "x", "cases": []})

    def test_golden_rejects_invalid_runs(self) -> None:
        with pytest.raises(ValueError, match="invalid runs_per_case"):
            GoldenSpec.from_mapping(
                {"name": "x", "runs_per_case": 0, "cases": [{"id": "c", "input": "i"}]}
            )

    def test_case_requires_id_and_input(self) -> None:
        with pytest.raises(ValueError, match="missing required field 'id'"):
            CaseSpec.from_mapping({"input": "foo"})

    def test_assert_requires_kind(self) -> None:
        with pytest.raises(ValueError, match="missing required field 'kind'"):
            AssertSpec.from_mapping({}, "ctx")


class TestLoadGolden:
    def test_load_real_yaml(self) -> None:
        ds = GoldenDataset.load(GOLDEN_YAML)
        assert ds.spec.name == "rag_observado_qa"
        assert ds.spec.runs_per_case == 3
        assert len(ds.spec.cases) == 4
        assert ds.source == GOLDEN_YAML

    def test_load_yaml_must_be_mapping(self, tmp_path: Path) -> None:
        bad = tmp_path / "bad.yaml"
        bad.write_text("- not a mapping\n", encoding="utf-8")
        with pytest.raises(ValueError, match="must be a mapping"):
            GoldenDataset.load(bad)


# -------------------- Asserts --------------------


class TestAssertContains:
    def test_contains_passes(self) -> None:
        spec = AssertSpec(kind="contains", value="Brasília", case_sensitive=False)
        result = run_assert(spec, "A capital é Brasília.")
        assert result.passed

    def test_contains_case_insensitive(self) -> None:
        spec = AssertSpec(kind="contains", value="BRASILIA", case_sensitive=False)
        result = run_assert(spec, "brasilia")
        assert result.passed

    def test_contains_fails(self) -> None:
        spec = AssertSpec(kind="contains", value="Paris")
        result = run_assert(spec, "Brasília")
        assert not result.passed
        assert "expected to contain 'Paris'" in result.detail

    def test_contains_skipped_without_value(self) -> None:
        spec = AssertSpec(kind="contains")
        result = run_assert(spec, "output")
        assert result.skipped


class TestAssertNotContains:
    def test_not_contains_passes(self) -> None:
        spec = AssertSpec(kind="not_contains", value="Paris")
        result = run_assert(spec, "A capital é Brasília.")
        assert result.passed

    def test_not_contains_fails(self) -> None:
        spec = AssertSpec(kind="not_contains", value="Brasília")
        result = run_assert(spec, "Brasília")
        assert not result.passed


class TestAssertRegex:
    def test_regex_passes(self) -> None:
        spec = AssertSpec(kind="regex", pattern=r"^\w+\.?$")
        result = run_assert(spec, "Brasília.")
        assert result.passed

    def test_regex_fails(self) -> None:
        spec = AssertSpec(kind="regex", pattern=r"^\d+$")
        result = run_assert(spec, "Brasília")
        assert not result.passed

    def test_regex_invalid_pattern_skipped(self) -> None:
        spec = AssertSpec(kind="regex", pattern="[bad")
        result = run_assert(spec, "x")
        assert result.skipped


class TestAssertEquals:
    def test_equals_passes(self) -> None:
        spec = AssertSpec(kind="equals", value="  Brasília  ")
        assert run_assert(spec, "Brasília").passed

    def test_equals_case_insensitive(self) -> None:
        spec = AssertSpec(kind="equals", value="brasilia", case_sensitive=False)
        assert run_assert(spec, "BRASILIA").passed

    def test_equals_fails(self) -> None:
        spec = AssertSpec(kind="equals", value="x")
        assert not run_assert(spec, "y").passed


class TestAssertLLMJudge:
    def test_skipped_when_no_judge_fn(self) -> None:
        spec = AssertSpec(kind="llm_judge", prompt="judge this")
        result = run_assert(spec, "out")
        assert result.skipped

    def test_judge_returns_true(self) -> None:
        spec = AssertSpec(kind="llm_judge", prompt="judge", expected="SIM")
        result = run_assert(spec, "out", judge_fn=lambda p, e: True)
        assert result.passed

    def test_judge_returns_false(self) -> None:
        spec = AssertSpec(kind="llm_judge", prompt="judge")
        result = run_assert(spec, "out", judge_fn=lambda p, e: False)
        assert not result.passed
        assert "judge returned False" in result.detail

    def test_judge_raises_is_skipped(self) -> None:
        def bad_judge(p, e):
            raise RuntimeError("offline")

        spec = AssertSpec(kind="llm_judge", prompt="x")
        result = run_assert(spec, "out", judge_fn=bad_judge)
        assert result.skipped

    def test_unknown_kind_skipped(self) -> None:
        spec = AssertSpec(kind="bogus")
        assert run_assert(spec, "out").skipped


# -------------------- Golden runner --------------------


def _stub_skill_pt_br(question: str) -> str:
    # Stub determinístico que responde tudo com "Brasília."
    return "Brasília."


def _stub_skill_wrong(question: str) -> str:
    return "Paris."


class TestRunDataset:
    def test_runs_all_cases_n_times(self) -> None:
        ds = GoldenDataset.load(GOLDEN_YAML)
        result = run_dataset(ds, _stub_skill_pt_br)
        # 4 casos por 3 runs cada
        assert result.total_runs == 12
        # 3 dos 4 casos passam com "Brasília." (capital-br, not-paris, format-check
        # via regex \w+\. matching). Quarto caso (llm_judge sem judge_fn) é skipped.
        assert result.total_passed >= 9

    def test_pass_rate_zero_when_skill_wrong(self) -> None:
        ds = GoldenDataset.load(GOLDEN_YAML)
        result = run_dataset(ds, _stub_skill_wrong)
        assert result.pass_rate < 0.5

    def test_handles_async_skill(self) -> None:
        async def aio_skill(q: str) -> str:
            return "Brasília."

        ds = GoldenDataset.load(GOLDEN_YAML)
        result = run_dataset(ds, aio_skill)
        assert result.total_runs > 0

    def test_skill_exception_counts_as_fail(self) -> None:
        def boom(q: str) -> str:
            raise RuntimeError("kaboom")

        ds = GoldenDataset.from_mapping(
            {
                "name": "t",
                "runs_per_case": 2,
                "cases": [
                    {
                        "id": "c1",
                        "input": "i",
                        "asserts": [{"kind": "contains", "value": "x"}],
                    }
                ],
            }
        )
        result = run_dataset(ds, boom)
        assert result.total_passed == 0

    def test_cost_fn_accumulates(self) -> None:
        ds = GoldenDataset.from_mapping(
            {
                "name": "t",
                "runs_per_case": 2,
                "cases": [{"id": "c1", "input": "i"}],
            }
        )
        result = run_dataset(ds, _stub_skill_pt_br, cost_fn=lambda i, o: 0.001)
        assert result.cases[0].cost_usd == pytest.approx(0.002)

    def test_p95_with_single_sample(self) -> None:
        ds = GoldenDataset.from_mapping(
            {"name": "t", "runs_per_case": 1, "cases": [{"id": "c1", "input": "i"}]}
        )
        result = run_dataset(ds, _stub_skill_pt_br)
        assert result.latency_p95_ms >= 0


# -------------------- Harness --------------------


class TestRunHarness:
    def _good_result(self):
        ds = GoldenDataset.from_mapping(
            {
                "name": "t",
                "runs_per_case": 2,
                "slo": {"pass_rate_min": 0.5, "latency_p95_ms_max": 999999},
                "cases": [
                    {
                        "id": "c1",
                        "input": "x",
                        "asserts": [{"kind": "contains", "value": "x"}],
                    }
                ],
            }
        )
        return ds, run_dataset(ds, lambda i: "x")

    def test_passes_when_slo_met(self) -> None:
        ds, result = self._good_result()
        report = run_harness(result, ds.spec.slo)
        assert report.ok
        assert report.pass_rate == 1.0

    def test_fails_when_pass_rate_below_slo(self) -> None:
        ds = GoldenDataset.from_mapping(
            {
                "name": "t",
                "runs_per_case": 2,
                "slo": {"pass_rate_min": 0.99},
                "cases": [
                    {"id": "c1", "input": "x", "asserts": [{"kind": "contains", "value": "y"}]}
                ],
            }
        )
        result = run_dataset(ds, lambda i: "x")
        report = run_harness(result, ds.spec.slo)
        assert not report.ok
        assert any("pass_rate" in d.name for d in report.diffs if not d.passed)

    def test_regression_baseline_growth(self) -> None:
        ds, result = self._good_result()
        # baseline com latência baixa, atual com a mesma — deve passar.
        baseline = {
            "pass_rate": result.pass_rate,
            "latency_p95_ms": result.latency_p95_ms,
            "cost_avg_usd": result.avg_cost_usd,
        }
        report = run_harness(result, ds.spec.slo, baseline=baseline)
        assert report.ok

    def test_regression_drop_blocks(self) -> None:
        baseline = {"pass_rate": 1.0, "latency_p95_ms": 1.0, "cost_avg_usd": 0.001}
        # Simulamos pass_rate caindo bruscamente alterando baseline para 100%
        # quando o atual é 1.0 — então no caso "wrong" abaixo terá drop.
        result_wrong = run_dataset(
            GoldenDataset.from_mapping(
                {
                    "name": "w",
                    "runs_per_case": 2,
                    "slo": {"pass_rate_min": 0.0},
                    "cases": [
                        {
                            "id": "c1",
                            "input": "x",
                            "asserts": [{"kind": "contains", "value": "y"}],
                        }
                    ],
                }
            ),
            lambda i: "x",
        )
        report = run_harness(
            result_wrong,
            SLOSpec(pass_rate_min=0.0),
            baseline=baseline,
            pass_rate_regression_max=0.05,
        )
        assert not report.ok

    def test_report_json_export(self, tmp_path: Path) -> None:
        ds, result = self._good_result()
        report = run_harness(result, ds.spec.slo)
        out = tmp_path / "report.json"
        report.to_json(out)
        assert out.exists()
        assert "dataset" in out.read_text(encoding="utf-8")
