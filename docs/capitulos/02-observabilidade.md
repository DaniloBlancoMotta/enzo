# 2. Observabilidade

Observabilidade em sistemas de IA é a capacidade de reconstruir, depois
do fato, exatamente o que aconteceu em uma execução: qual prompt entrou,
quais documentos foram recuperados, quais ferramentas foram chamadas em
qual ordem, quais foram as decisões intermediárias, quanto custou,
quanto demorou, e por que o resultado final foi aquele.

## Os três pilares

| Pilar | Pergunta que responde | Onde mora em Enzo |
|-------|----------------------|-------------------|
| Evaluation | O que funciona? | `enzo.evals` |
| Cost tracking | O que custa? | `enzo.cost` |
| Audit logging | O que aconteceu? | `enzo.compliance.AuditLog` |

## OpenTelemetry + OpenInference

Enzo emite spans com [OpenInference semantic conventions](https://github.com/Arize-ai/openinference):

- `llm.call`, `llm.stream` — modelos
- `retrieval` — vector store
- `tool.<name>` — invocação de ferramenta
- `eval.<name>` — execução de eval
- `skill.<Class>.run` — wrapper automático de `ObservableSkill`

Qualquer backend OTLP-compatible consome (Phoenix, Langfuse, Jaeger, Datadog).

## API rápida

```python
from enzo.observability import (
    llm_call_span,
    retrieval_span,
    tool_call_span,
    eval_span,
)

with retrieval_span(query=q, index="kb", top_k=3) as span:
    docs = vector_store.search(q)
    span.set_attribute("retrieval.documents.count", len(docs))
```

## PII filter pré-export

Por DESIGN D-002, **PII nunca chega a um sink sem masking**. O
`PIIFilteringProcessor` envolve qualquer `SpanExporter`, mascarando atributos
sensíveis (`llm.prompt`, `tool.parameters`, `retrieval.query`, etc.) antes de
exportar. Padrões cobertos: e-mail, CPF, CNPJ, telefone BR, JWT, API key.

```python
from enzo.observability import attach_pii_filter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry import trace

provider = trace.get_tracer_provider()
attach_pii_filter(provider, OTLPSpanExporter())
```

## Armadilhas comuns

- Tratar logs textuais como observabilidade — eles não são consultáveis
  nem comparáveis.
- Instrumentar só a camada de aplicação e ignorar a camada do agente —
  perde-se o porquê das decisões.
- Não versionar prompts: impossível reproduzir um incidente.
- Esperar incidente para começar a observar.

Próximo: [Capítulo 3 — Evals](03-evals.md)
