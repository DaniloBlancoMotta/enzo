# rag_observado

Cenário RAG instrumentado com Enzo.

## Rodar

```bash
export ANTHROPIC_API_KEY=sk-ant-...
python main.py "Qual é a capital do Brasil?"
```

Você verá no console:

- Spans `retrieval` → `llm.call` → `skill.RagSkill.run` (do mais interno ao raiz)
- Atributos `enzo.cost.usd`, `enzo.tokens.input`, `enzo.tokens.output`
- PII (e-mail/CPF/telefone) é mascarado antes de qualquer export

## Estrutura

- `main.py` — Skill RAG simples com KB estática (3 docs)
- `requirements.txt` — deps mínimas
