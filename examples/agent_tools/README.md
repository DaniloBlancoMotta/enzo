# agent_tools

Agente com tool use + guardrails + audit log.

## Rodar

```bash
export ANTHROPIC_API_KEY=sk-ant-...
python main.py "Quanto é 142 * 17?"
python main.py "Quero cancelar conta"   # deve escalar
```

## Demonstra

- Tool calling (`calculator` em Python)
- `RuleEngine` para gatilhos comportamentais
- `detect_escalation()` para sinais de frustração / handoff
- Audit log SQLite registrando cada decisão
