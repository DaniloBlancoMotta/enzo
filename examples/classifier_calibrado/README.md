# classifier_calibrado

Classificador de intent com golden dataset + SLO.

## Rodar

```bash
export ANTHROPIC_API_KEY=sk-ant-...
python main.py "Quero cancelar conta"
python main.py --eval         # roda eval contra golden.yaml
```

## Demonstra

- `IntentClassifier(ObservableSkill)` com `claude-haiku-4-5`
- `GoldenDataset` carregado de YAML local
- `run_harness()` reportando pass-rate + SLO
- Baseline pronto para regressão em CI
