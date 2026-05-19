"""`enzo explain <concept>` — explica conceito + comando do próximo passo."""

from __future__ import annotations

import json as _json
from typing import Annotated

import typer
from rich.console import Console
from rich.markdown import Markdown

_CONCEPTS: dict[str, str] = {
    "observability": """\
# Observability

Capacidade de reconstruir, depois do fato, exatamente o que aconteceu em uma
execução: qual prompt entrou, quais documentos foram recuperados, quais
ferramentas foram chamadas, quais decisões intermediárias, quanto custou e
por que o resultado foi aquele.

**Em Enzo:** toda skill herda de `ObservableSkill` (auto-instrumentação OTel).
PII é mascarado *antes* de qualquer span deixar o processo.

**Próximo passo:**
```bash
enzo init rag_observado && cd rag_observado && python main.py 'Olá'
```
""",
    "evals": """\
# Evals

Não se testa para outputs exatos — testa-se para **faixas de comportamento**
e padrões de confiabilidade. Cada cenário roda N vezes; pass-rate, custo e
latência são medidos contra SLOs documentados no golden dataset.

**Em Enzo:** golden datasets em YAML (`tests/eval/golden/*.yaml`);
`enzo.evals.run_dataset(...)` no harness; CI falha se SLO ou regressão excede.

**Próximo passo:** ver `tests/eval/golden/rag_observado.yaml` no projeto.
""",
    "latency": """\
# Latency

Em produção, P95/P99 e timeouts importam mais que média. Timeouts por
categoria evitam que uma chamada lenta paralise o worker pool.

**Em Enzo:** `enzo.latency.TimeoutPolicy` carrega defaults por categoria
(text 15s, reasoning 40s, retrieval 2s, tool_call 5s); circuit breaker
abre após N falhas consecutivas.

**Próximo passo:**
```python
from enzo.latency import TimeoutPolicy, CircuitBreaker
```
""",
    "cost": """\
# Cost

Métrica importante: **custo por resultado entregue**, não por chamada.
Planejamento prévio reduz tokens 60-80%. Track por request, user, feature
e modelo.

**Em Enzo:** `enzo.cost.CostTracker` emite métricas OTel dimensionadas
e anexa custo ao audit log.

**Próximo passo:**
```python
from enzo.cost import default_tracker
default_tracker().record(model='claude-sonnet-4-6', tokens_in=100, tokens_out=50)
```
""",
    "guardrails": """\
# Guardrails

Regra de decisão fica **fora do prompt** — em código rastreável. Cada
decisão (intent, ação, gatilho de segurança) vai ao audit log.

**Em Enzo:** `enzo.guardrails.RuleEngine` + `detect_escalation()` para
handoff humano.

**Próximo passo:** ver `examples/agent_tools/main.py` no projeto.
""",
    "compliance": """\
# Compliance

LGPD/GDPR-ready desde o dia 1: PII masking em **todos** os sinks (logs,
spans, audit), audit log append-only (triggers SQLite), retention TTL
configurável (`ENZO_RETENTION_DAYS`).

**Em Enzo:** `enzo.compliance.mask()`, `enzo.compliance.AuditLog`,
`enzo.compliance.RetentionPolicy`.

**Próximo passo:**
```python
from enzo.compliance import mask
mask('e-mail foo@bar.com').text  # 'e-mail <MASKED:EMAIL>'
```
""",
    "routing": """\
# Routing

Multi-provider com fallback chain. Provider primário tenta; em
timeout/rate-limit faz fallback para o próximo. Streaming usa apenas
o primário (cancelar mid-stream quebra UX).

**Em Enzo:** `enzo.routing.LLMProvider` Protocol; `AnthropicProvider`
default; `Router(providers=[...])`.

**Próximo passo:**
```python
from enzo.routing import Router
from enzo.routing.impl.anthropic_provider import AnthropicProvider
router = Router(providers=[AnthropicProvider()])
```
""",
}


def explain(
    concept: Annotated[
        str,
        typer.Argument(help="Conceito a explicar (use 'list' para ver todos)."),
    ],
    json: Annotated[
        bool,
        typer.Option("--json", help="Output JSON (machine-readable for agents/harnesses)."),
    ] = False,
) -> None:
    """Mostra definição + próximo passo para um conceito Enzo."""
    console = Console()
    if concept == "list":
        if json:
            print(_json.dumps({"concepts": sorted(_CONCEPTS)}, indent=2))
        else:
            for name in sorted(_CONCEPTS):
                console.print(f"  - {name}")
        return
    body = _CONCEPTS.get(concept.lower())
    if body is None:
        if json:
            print(_json.dumps({"error": f"unknown concept: {concept}", "available": sorted(_CONCEPTS)}))
        else:
            console.print(
                f"[red]Unknown concept:[/red] {concept!r}. "
                f"Use [bold]enzo explain list[/bold] to see available concepts."
            )
        raise typer.Exit(code=2)
    if json:
        print(_json.dumps({"concept": concept.lower(), "body": body.strip()}, indent=2))
    else:
        console.print(Markdown(body))
