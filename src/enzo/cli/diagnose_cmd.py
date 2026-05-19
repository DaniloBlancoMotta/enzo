"""`enzo diagnose` — lê audit log + revela anomalias simples."""

from __future__ import annotations

import statistics
from collections import Counter
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from ..compliance.audit_log import AuditLog, AuditRecord


def diagnose(
    db: Annotated[
        str | None,
        typer.Option("--db", help="Path do audit DB (default = ENZO_AUDIT_DB_PATH)."),
    ] = None,
    session: Annotated[
        str | None,
        typer.Option("--session", "-s", help="Limita ao session_id informado."),
    ] = None,
    limit: Annotated[
        int,
        typer.Option("--limit", "-n", help="Quantos registros considerar."),
    ] = 200,
) -> None:
    """Resumo do audit log: custo total, distribuição de modelos, latência P95."""
    console = Console()
    log = AuditLog(path=db) if db else AuditLog()

    records = log.replay(session) if session else _fetch_recent(log, limit)
    if not records:
        console.print("[yellow]no audit records found[/yellow]")
        return

    total_cost = sum(r.cost_usd or 0 for r in records)
    latencies = [r.latency_ms for r in records if r.latency_ms]
    p95 = (
        float(statistics.quantiles(latencies, n=20)[-1])
        if len(latencies) > 1
        else (latencies[0] if latencies else 0)
    )
    by_model = Counter(r.model or "<unknown>" for r in records)
    by_result = Counter(r.result for r in records)
    safety_triggers = Counter(r.safety_trigger for r in records if r.safety_trigger)

    summary = Table(title="enzo diagnose")
    summary.add_column("metric")
    summary.add_column("value")
    summary.add_row("records analyzed", str(len(records)))
    summary.add_row("total cost (USD)", f"${total_cost:.4f}")
    summary.add_row("latency P95 (ms)", f"{p95:.1f}")
    summary.add_row("results", ", ".join(f"{k}={v}" for k, v in by_result.items()))
    summary.add_row(
        "models",
        ", ".join(f"{m}={n}" for m, n in by_model.most_common(5)),
    )
    if safety_triggers:
        summary.add_row(
            "safety triggers",
            ", ".join(f"{k}={v}" for k, v in safety_triggers.most_common()),
        )
    console.print(summary)
    log.close()


def _fetch_recent(log: AuditLog, limit: int) -> list[AuditRecord]:
    """Helper que evita expor SQL no CLI."""
    with log._cursor() as cur:
        rows = cur.execute("SELECT * FROM audit ORDER BY ts DESC LIMIT ?", (limit,)).fetchall()
    # _row_to_record é privado; criamos AuditRecord básico via campos esperados
    from ..compliance.audit_log import _row_to_record

    return [_row_to_record(r) for r in rows]
