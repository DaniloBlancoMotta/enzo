"""Testes para enzo.cli (init/explain/diagnose)."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from enzo.cli import app
from enzo.compliance.audit_log import AuditLog


@pytest.fixture()
def runner() -> CliRunner:
    return CliRunner()


# ---------- init ----------


class TestInit:
    def test_init_scaffolds_rag_observado(self, runner: CliRunner, tmp_path: Path) -> None:
        target = tmp_path / "myproj"
        result = runner.invoke(app, ["init", "rag_observado", "--target", str(target)])
        assert result.exit_code == 0, result.output
        assert (target / "main.py").exists()
        assert (target / "README.md").exists()
        assert (target / "requirements.txt").exists()

    def test_init_scaffolds_agent_tools(self, runner: CliRunner, tmp_path: Path) -> None:
        target = tmp_path / "agent"
        result = runner.invoke(app, ["init", "agent_tools", "--target", str(target)])
        assert result.exit_code == 0
        assert (target / "main.py").read_text(encoding="utf-8").startswith('"""Cenário agent_tools')

    def test_init_scaffolds_classifier(self, runner: CliRunner, tmp_path: Path) -> None:
        target = tmp_path / "clf"
        result = runner.invoke(app, ["init", "classifier_calibrado", "--target", str(target)])
        assert result.exit_code == 0
        assert (target / "golden.yaml").exists()

    def test_unknown_scenario_exits(self, runner: CliRunner, tmp_path: Path) -> None:
        result = runner.invoke(app, ["init", "bogus", "--target", str(tmp_path / "x")])
        assert result.exit_code != 0
        assert "Unknown scenario" in result.output

    def test_refuses_to_overwrite_without_force(self, runner: CliRunner, tmp_path: Path) -> None:
        target = tmp_path / "exists"
        target.mkdir()
        (target / "stale.txt").write_text("old", encoding="utf-8")
        result = runner.invoke(app, ["init", "rag_observado", "--target", str(target)])
        assert result.exit_code != 0
        assert "exists and is non-empty" in result.output

    def test_force_overwrites(self, runner: CliRunner, tmp_path: Path) -> None:
        target = tmp_path / "exists"
        target.mkdir()
        (target / "stale.txt").write_text("old", encoding="utf-8")
        result = runner.invoke(app, ["init", "rag_observado", "--target", str(target), "--force"])
        assert result.exit_code == 0
        assert not (target / "stale.txt").exists()
        assert (target / "main.py").exists()


# ---------- explain ----------


class TestExplain:
    @pytest.mark.parametrize(
        "concept",
        ["observability", "evals", "latency", "cost", "guardrails", "compliance", "routing"],
    )
    def test_known_concept_prints(self, runner: CliRunner, concept: str) -> None:
        result = runner.invoke(app, ["explain", concept])
        assert result.exit_code == 0
        assert len(result.output) > 50

    def test_list_concepts(self, runner: CliRunner) -> None:
        result = runner.invoke(app, ["explain", "list"])
        assert result.exit_code == 0
        assert "observability" in result.output
        assert "evals" in result.output

    def test_unknown_concept_errors(self, runner: CliRunner) -> None:
        result = runner.invoke(app, ["explain", "bogus"])
        assert result.exit_code != 0
        assert "Unknown concept" in result.output


# ---------- diagnose ----------


class TestDiagnose:
    def test_empty_db_message(self, runner: CliRunner, tmp_path: Path) -> None:
        db = tmp_path / "empty.db"
        # AuditLog creates the db schema lazily on first use:
        log = AuditLog(db)
        log.close()
        result = runner.invoke(app, ["diagnose", "--db", str(db)])
        assert result.exit_code == 0
        assert "no audit records" in result.output

    def test_summary_with_records(self, runner: CliRunner, tmp_path: Path) -> None:
        db = tmp_path / "audit.db"
        log = AuditLog(db)
        for i in range(3):
            log.record(
                session_id=f"s-{i}",
                result="ok",
                model="claude-sonnet-4-6",
                cost_usd=0.001 * (i + 1),
                latency_ms=100 + i * 50,
            )
        log.close()
        result = runner.invoke(app, ["diagnose", "--db", str(db)])
        assert result.exit_code == 0
        assert "records analyzed" in result.output
        assert "claude-sonnet-4-6" in result.output
