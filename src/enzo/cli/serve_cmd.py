"""`enzo serve` — starts the enzo MCP server."""

from __future__ import annotations

from typing import Annotated

import typer
from rich.console import Console


def serve(
    mcp: Annotated[
        bool,
        typer.Option("--mcp", help="Start MCP server over stdio (for Claude Code / Codex CLI)."),
    ] = True,
) -> None:
    """Starts the Enzo server (MCP over stdio by default)."""
    if mcp:
        from ..mcp.server import serve as mcp_serve

        mcp_serve()
    else:
        Console().print("[yellow]Only --mcp mode is supported in v0.1[/yellow]")
        raise typer.Exit(code=1)
