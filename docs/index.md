# Enzo

> Plataforma antes de modelo.

Enzo é uma plataforma Python para construir agentes de IA em produção com
**observabilidade obrigatória**, evals, latência e custo controlados,
guardrails fora do prompt e compliance LGPD/GDPR desde o dia zero.

## Filosofia

A maior parte das falhas em sistemas de IA em produção não vem da escolha
do modelo, e sim da **ausência de engenharia ao redor dele**. Modelos
melhoram a cada mês; engenharia, não.

Enzo é o conjunto mínimo dessa engenharia, em código.

## Capabilities

- [Observabilidade](capitulos/02-observabilidade.md): OpenTelemetry + OpenInference, spans tipados, PII filter pré-export.
- [Evals & Testes](capitulos/03-evals.md): golden datasets YAML, harness com SLO bloqueando regressão.
- **Routing**: `LLMProvider` adapter; Anthropic default; multi-provider fallback chain.
- **Guardrails**: regra de decisão fora do prompt, decision log estruturado, escalation automático.
- **Latency**: timeouts por categoria, circuit breaker.
- **Cost**: token e dollar tracking dimensionado.
- **Compliance**: PII masking, SQLite audit append-only, retention TTL.

## Quickstart em 5 minutos

```bash
pip install enzo-agent[routing,evals]
export ANTHROPIC_API_KEY=sk-ant-...
enzo init rag_observado
cd rag_observado
python main.py "Qual é a capital do Brasil?"
```

Ver [Quickstart completo](quickstart.md).

## Decisões arquiteturais

[`COUNCIL_REPORT.md`](https://github.com/enzo-agent/enzo/blob/main/COUNCIL_REPORT.md)
documenta as decisões de arquitetura com posições minoritárias preservadas.
[`DEFINE_ENZO_AGENT.md`](https://github.com/enzo-agent/enzo/blob/main/.claude/sdd/features/DEFINE_ENZO_AGENT.md)
contém os requisitos formalizados (clarity 14/15).
