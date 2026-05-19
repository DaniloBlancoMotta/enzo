"""Enzo CLI — `enzo init`, `enzo explain`, `enzo diagnose`, `enzo validate`, `enzo serve`."""

from __future__ import annotations

import typer

from .diagnose_cmd import diagnose
from .explain_cmd import explain
from .init_cmd import init
from .serve_cmd import serve
from .validate_cmd import validate

app = typer.Typer(
    name="enzo",
    help="Enzo — AI Engineering platform CLI.",
    no_args_is_help=True,
    add_completion=False,
    rich_markup_mode="rich",
)

app.command()(init)
app.command()(explain)
app.command()(diagnose)
app.command()(validate)
app.command()(serve)


def main() -> None:  # pragma: no cover — wrapper para console_scripts
    app()


__all__ = ["app", "main"]
