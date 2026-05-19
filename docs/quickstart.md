# Quickstart — 5 minutos

## 1. Instalar

```bash
pip install enzo-agent[routing,evals]
```

Extras disponíveis:

- `routing` — adiciona o SDK `anthropic` (provider default).
- `evals` — adiciona `pyyaml` para carregar golden datasets.
- `all` — `routing` + `evals`.

## 2. Configurar

```bash
export ANTHROPIC_API_KEY=sk-ant-...
# opcional — manda traces para Phoenix local em vez de console
docker run -p 6006:6006 arizephoenix/phoenix
export ENZO_OTEL_EXPORTER=otlp
export OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:6006/v1/traces
```

## 3. Scaffold de um cenário

```bash
enzo init rag_observado
cd rag_observado
```

Estrutura gerada:

```
rag_observado/
├── main.py          # Skill RAG instrumentada
├── README.md
└── requirements.txt
```

## 4. Rodar

```bash
python main.py "Qual é a capital do Brasil?"
```

Você verá no terminal:

- Spans estruturados (`retrieval`, `llm.call`, `skill.RagSkill.run`)
- Atributos `enzo.cost.usd`, `llm.token_count.input`, `llm.token_count.output`
- Em `~/.enzo/audit.db`, um registro append-only com a decisão
- PII (e-mails, CPFs, telefones, JWT, API keys) mascarado em **todos** os
  sinks antes de qualquer export

## 5. Próximos passos

- [Capítulo 2 — Observabilidade](capitulos/02-observabilidade.md)
- [Capítulo 3 — Evals](capitulos/03-evals.md)
- `enzo explain <conceito>` — exploração interativa via CLI
- `enzo diagnose` — resumo do audit log local
