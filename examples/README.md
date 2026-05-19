# Examples

Três cenários end-to-end demonstrando o uso de Enzo em produção. Cada
diretório é auto-contido e instalável independentemente.

| Cenário | Demonstra |
|--------|-----------|
| [`rag_observado/`](rag_observado/) | RAG simples com retrieval span, PII masking, cost tracking |
| [`agent_tools/`](agent_tools/) | Agente com tool use, guardrails (rule engine + escalation), audit log |
| [`classifier_calibrado/`](classifier_calibrado/) | Classificador de intent com golden dataset YAML e SLO harness |

Cada exemplo é também distribuído como template via `enzo init <scenario>`.

## Como rodar qualquer cenário

```bash
cd examples/<scenario>
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...
python main.py
```
