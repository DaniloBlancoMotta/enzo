# CLI Reference

## `enzo init <scenario>`

Scaffolda um projeto mínimo rodável.

```bash
enzo init <rag_observado|agent_tools|classifier_calibrado> [--target DIR] [--force]
```

Cenários disponíveis:

- **`rag_observado`** — RAG simples instrumentado com retrieval, cost, PII masking.
- **`agent_tools`** — Agente com tool use + guardrails + audit log.
- **`classifier_calibrado`** — Classifier de intent com golden dataset + SLO.

## `enzo explain <concept>`

Mostra definição + próximo passo para um conceito Enzo.

```bash
enzo explain observability    # ou: evals, latency, cost, guardrails, compliance, routing
enzo explain list             # lista todos
```

## `enzo diagnose`

Resumo do audit log local: total cost, latência P95, distribuição de modelos.

```bash
enzo diagnose                       # default DB em ~/.enzo/audit.db
enzo diagnose --db /path/audit.db
enzo diagnose --session sess-xyz    # filtra por session_id
enzo diagnose --limit 500
```

Saída exemplo:

```
                 enzo diagnose
┏━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ metric            ┃ value                        ┃
┡━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ records analyzed  │ 142                          │
│ total cost (USD)  │ $0.4283                      │
│ latency P95 (ms)  │ 1823.4                       │
│ results           │ ok=139, escalated=2, error=1 │
│ models            │ claude-sonnet-4-6=142        │
└───────────────────┴──────────────────────────────┘
```
