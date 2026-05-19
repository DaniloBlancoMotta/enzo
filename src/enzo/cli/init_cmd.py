"""`enzo init <scenario>` — scaffolda um projeto mínimo rodável."""

from __future__ import annotations

import json as _json
import shutil
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

_TEMPLATES_DIR = Path(__file__).parent / "templates"

_KNOWN_SCENARIOS = ("rag_observado", "agent_tools", "classifier_calibrado")

_SCENARIO_DESCRIPTIONS: dict[str, str] = {
    "rag_observado": "RAG pipeline with full observability (OTel spans, cost tracking, PII masking)",
    "agent_tools": "Tool-calling agent with guardrails, escalation detection, and audit logging",
    "classifier_calibrado": "Classifier with golden dataset evaluation and drift monitoring",
}


def init(
    scenario: Annotated[
        str,
        typer.Argument(
            help="Cenário a scaffoldar (use '--list' para ver todos)."
        ),
    ] = "",
    target: Annotated[
        Path | None,
        typer.Option(
            "--target",
            "-t",
            help="Diretório destino (default = ./<scenario>).",
            file_okay=False,
            dir_okay=True,
        ),
    ] = None,
    force: Annotated[
        bool,
        typer.Option("--force", help="Sobrescreve diretório existente."),
    ] = False,
    list_scenarios: Annotated[
        bool,
        typer.Option("--list", help="Lista cenários disponíveis (JSON quando combinado com --json)."),
    ] = False,
    json: Annotated[
        bool,
        typer.Option("--json", help="Output JSON (machine-readable for agents/harnesses)."),
    ] = False,
) -> None:
    """Cria um projeto mínimo a partir de um template de cenário."""
    console = Console()

    if list_scenarios:
        scenarios = [
            {"name": s, "description": _SCENARIO_DESCRIPTIONS.get(s, "")}
            for s in _KNOWN_SCENARIOS
        ]
        if json:
            print(_json.dumps({"scenarios": scenarios}, indent=2))
        else:
            for s in scenarios:
                console.print(f"  [bold]{s['name']}[/bold] — {s['description']}")
        return

    if not scenario:
        console.print("[red]Missing scenario.[/red] Use [bold]enzo init --list[/bold] to see options.")
        raise typer.Exit(code=2)

    if scenario not in _KNOWN_SCENARIOS:
        console.print(
            f"[red]Unknown scenario:[/red] {scenario!r}. Available: {', '.join(_KNOWN_SCENARIOS)}"
        )
        raise typer.Exit(code=2)

    target = target or Path.cwd() / scenario
    src = _TEMPLATES_DIR / scenario

    if not src.exists():
        console.print(f"[red]Template missing:[/red] {src}")
        raise typer.Exit(code=1)

    if target.exists() and any(target.iterdir()):
        if not force:
            console.print(f"[red]{target} exists and is non-empty.[/red] Use --force to overwrite.")
            raise typer.Exit(code=1)
        shutil.rmtree(target)

    shutil.copytree(src, target)
    if json:
        print(_json.dumps({"scaffolded": scenario, "path": str(target)}))
    else:
        console.print(f"[green]✓[/green] scaffolded [bold]{scenario}[/bold] at [cyan]{target}[/cyan]")
        console.print(
            f"\nNext steps:\n"
            f"  cd {target}\n"
            f"  export ANTHROPIC_API_KEY=...\n"
            f"  python main.py 'Qual é a capital do Brasil?'\n"
        )
