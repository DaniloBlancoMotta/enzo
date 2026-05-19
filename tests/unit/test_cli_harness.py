"""Tests for CLI harness features: --json, --list, validate."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from enzo.cli import app

runner = CliRunner()


class TestExplainJson:
    def test_explain_list_json(self) -> None:
        result = runner.invoke(app, ["explain", "list", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.output)
        assert "concepts" in data
        assert "observability" in data["concepts"]

    def test_explain_concept_json(self) -> None:
        result = runner.invoke(app, ["explain", "evals", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.output)
        assert data["concept"] == "evals"
        assert "body" in data

    def test_explain_unknown_json(self) -> None:
        result = runner.invoke(app, ["explain", "nonexistent", "--json"])
        assert result.exit_code != 0
        data = json.loads(result.output)
        assert "error" in data


class TestInitList:
    def test_init_list(self) -> None:
        result = runner.invoke(app, ["init", "--list"])
        assert result.exit_code == 0
        assert "rag_observado" in result.output

    def test_init_list_json(self) -> None:
        result = runner.invoke(app, ["init", "--list", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.output)
        assert "scenarios" in data
        names = [s["name"] for s in data["scenarios"]]
        assert "rag_observado" in names
        assert "agent_tools" in names
        assert all("description" in s for s in data["scenarios"])

    def test_init_no_scenario_shows_error(self) -> None:
        result = runner.invoke(app, ["init"])
        assert result.exit_code != 0


class TestValidate:
    def test_validate_clean_file(self, tmp_path: Path) -> None:
        f = tmp_path / "clean.py"
        f.write_text("x = 1\n")
        result = runner.invoke(app, ["validate", str(f)])
        assert result.exit_code == 0
        assert "OK" in result.output

    def test_validate_json_output(self, tmp_path: Path) -> None:
        f = tmp_path / "clean.py"
        f.write_text("x = 1\n")
        result = runner.invoke(app, ["validate", str(f), "--json"])
        assert result.exit_code == 0
        data = json.loads(result.output)
        assert data["valid"] is True
        assert data["errors"] == []

    def test_validate_missing_file(self) -> None:
        result = runner.invoke(app, ["validate", "nonexistent.py"])
        assert result.exit_code != 0

    def test_validate_syntax_error(self, tmp_path: Path) -> None:
        f = tmp_path / "bad.py"
        f.write_text("def foo(\n")
        result = runner.invoke(app, ["validate", str(f)])
        assert result.exit_code != 0

    def test_validate_warns_observable_without_mask(self, tmp_path: Path) -> None:
        f = tmp_path / "skill.py"
        f.write_text(
            "from enzo.core.observable_skill import ObservableSkill\n"
            "class MySkill(ObservableSkill):\n"
            "    async def run(self, prompt): return prompt\n"
        )
        result = runner.invoke(app, ["validate", str(f), "--json"])
        data = json.loads(result.output)
        assert data["valid"] is True
        assert any("PII" in w for w in data["warnings"])
