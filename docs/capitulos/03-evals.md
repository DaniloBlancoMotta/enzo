# 3. Evals & Testes

Testar agentes de IA com o mesmo modelo mental de QA clássica é receita
para frustração. A premissa "dado X, esperar Y exato" assume
determinismo — agentes com LLM têm variância intrínseca.

## Do assert exato à faixa de comportamento

| Determinístico | Eval de agente |
|----------------|----------------|
| `assert output == "X"` | O agente cumpriu o critério da tarefa? |
| 1 execução decide | N execuções decidem pass-rate |
| Foco em correção pontual | Foco em confiabilidade ao longo do tempo |

## Golden dataset YAML

```yaml
name: rag_observado_qa
capability: evals
version: 1
slo:
  pass_rate_min: 0.85
  latency_p95_ms_max: 2500
  cost_per_request_usd_max: 0.015
runs_per_case: 10
cases:
  - id: capital-br
    input: "Qual é a capital do Brasil?"
    asserts:
      - kind: contains
        value: "Brasília"
        case_sensitive: false
```

Tipos de assertion built-in: `contains`, `not_contains`, `regex`,
`equals`, `llm_judge` (requer `judge_fn`).

## Harness em CI

```python
from enzo.evals import GoldenDataset, run_dataset, run_harness

ds = GoldenDataset.load("tests/eval/golden/rag_observado.yaml")
result = run_dataset(ds, my_skill_fn)
report = run_harness(result, ds.spec.slo, baseline=last_baseline_dict)
assert report.ok, f"eval regression: {[d.reason for d in report.diffs if not d.passed]}"
```

CI falha quando:

- `pass_rate < slo.pass_rate_min`
- `latency_p95 > slo.latency_p95_ms_max`
- `cost_per_request > slo.cost_per_request_usd_max`
- Regressão > `pass_rate_regression_max` (default 5%) vs baseline
- Latência cresceu > `latency_regression_pct` (default 15%)
- Custo cresceu > `cost_regression_pct` (default 20%)

## Drift monitoring

Em produção, monitore distribuições:

- Frequência de uso de cada ferramenta
- Distribuição de comprimento de resposta
- Taxa de fallback humano por categoria
- Distribuição de latência por etapa

Drift captura falhas silenciosas antes do usuário capturar.

Próximo: ver [exemplos](https://github.com/enzo-agent/enzo/tree/main/examples) end-to-end.
