## Resumo

<!-- 1-3 frases sobre o que muda e por quê -->

## Checklist Enzo

- [ ] Skills novas/modificadas herdam de `ObservableSkill`
- [ ] PII masking aplicado em todo input externo
- [ ] Spans tipados (OpenInference) emitidos onde apropriado
- [ ] Golden eval continua passando (`pytest tests/eval/`)
- [ ] Overhead budget continua ≤ 5% (`pytest tests/overhead/`)
- [ ] `ruff check` + `ruff format --check` limpos
- [ ] `mypy` limpo
- [ ] Cobertura ≥ 80%
- [ ] Documentação atualizada se mudou superfície pública

## Test plan

<!-- comandos exatos rodados localmente -->
