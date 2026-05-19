# Enzo — AI Engineering Platform

> Plataforma antes de modelo. SDK Python para construir agentes de IA em produção
> com observabilidade obrigatória, evals, latência/custo controlados, guardrails
> e compliance — destilado do guia *AI Engineering — Repositório de Skills*.

[![Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)
![Status](https://img.shields.io/badge/status-alpha-orange)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)

## Por que Enzo

A maioria das falhas em sistemas de IA em produção não vem da escolha do modelo,
e sim da ausência de engenharia ao redor dele — observabilidade, evaluation,
controle de latência e custo, guardrails e arquitetura tolerante a falhas.
Modelos melhoram a cada mês; engenharia, não.

Enzo é o conjunto mínimo dessa engenharia, em código:

| Capability | O que entrega |
|------------|---------------|
| `observability/` | OpenTelemetry + OpenInference spans tipados; PII filter pré-export |
| `evals/` | Golden datasets YAML; harness em CI bloqueando regressão |
| `routing/` | `LLMProvider` adapter; Anthropic default; OpenAI/Google plugáveis |
| `guardrails/` | Regra de decisão fora do prompt; decision log estruturado |
| `latency/` | Timeouts por categoria; circuit breaker; streaming helpers |
| `cost/` | Token e dollar tracking dimensionado (request/user/feature) |
| `compliance/` | PII masking; audit log SQLite append-only; retention TTL |

A premissa contratual: **toda skill herda de `ObservableSkill`**. Sem isso, lint/CI
rejeita. Sem instrumentação, nada do resto funciona.

## Quickstart (5 minutos)

```bash
# 1. Instalar
pip install enzo-agent[routing,evals]

# 2. API key
export ANTHROPIC_API_KEY=sk-ant-...

# 3. Scaffold de um cenário
enzo init rag_observado
cd rag_observado

# 4. Rodar (traces no console por padrão)
python main.py "Qual é a capital do Brasil?"
```

Você verá:

- Resposta gerada
- Trace OTel exportado no console (`skill.RagSkill.run`, `llm.call`, etc.)
- Eval check `answer_contains("Brasília")` passando
- Custo logado (`enzo.tokens.input`, `enzo.tokens.output`, `enzo.cost.usd`)

Para enviar traces a um backend OpenInference-compatible como
[Phoenix](https://docs.arize.com/phoenix):

```bash
docker run -p 6006:6006 arizephoenix/phoenix
export ENZO_OTEL_EXPORTER=otlp
export OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:6006/v1/traces
python main.py "Qual é a capital do Brasil?"
```

## Contrato `ObservableSkill`

```python
from enzo import ObservableSkill
from enzo.routing.impl.anthropic_provider import AnthropicProvider


class RagSkill(ObservableSkill):
    def __init__(self, provider: AnthropicProvider) -> None:
        self.provider = provider

    async def run(self, question: str) -> str:
        resp = await self.provider.call(
            question,
            model="claude-sonnet-4-6",
            max_tokens=512,
        )
        return resp.content[0].text
```

Não há `@trace` para lembrar. A metaclass envolve `run()` em span OTel
automaticamente. Pre-commit + CI rejeitam skills que não herdam de
`ObservableSkill`.

## Comandos CLI

```bash
enzo init <scenario>         # Scaffolda projeto em ≤ 2 min
enzo explain <conceito>      # Docs + comando do próximo passo
enzo diagnose                # Lê audit DB + métricas; explica anomalias
```

## Status

Em desenvolvimento ativo. MVP (`v0.1.0`) — roadmap detalhado em
[`.claude/sdd/features/DEFINE_ENZO_AGENT.md`](.claude/sdd/features/DEFINE_ENZO_AGENT.md)
e [`.claude/sdd/features/DESIGN_ENZO_AGENT.md`](.claude/sdd/features/DESIGN_ENZO_AGENT.md).

Decisões arquiteturais em
[`COUNCIL_REPORT.md`](COUNCIL_REPORT.md).

## Licença

[Apache 2.0](LICENSE).
