# 1. Plataforma antes de modelo

A premissa de todo o material é simples: **a maior parte das falhas em
sistemas de IA em produção não vem da escolha do modelo, e sim da
ausência de engenharia ao redor dele** — observabilidade, evaluation,
controle de latência e custo, guardrails e arquitetura tolerante a
falhas. Modelos melhoram a cada mês; engenharia, não.

## Sintomas de plataforma ausente

- Modelo com alta accuracy que não loga decisões — inútil em auditoria.
- Inferência rápida que não degrada graciosamente sob carga — risco operacional.
- Integração com sistemas legados sem policy-as-code — meses de lag em
  compliance a cada atualização.
- Cada migração de modelo exige refazer instrumentação.

## Resultado prático

Com plataforma, trocar de modelo em produção leva horas e é reversível.
Sem ela, cada troca é um tiro no escuro.

## Em Enzo

Toda skill **deve** herdar de `ObservableSkill` — instrumentação OTel é
contrato, não opcional. Adapters são obrigatórios apenas para infra
transversal (providers, observability backends, compliance engines).
YAGNI vale para tudo o mais.

Próximo: [Capítulo 2 — Observabilidade](02-observabilidade.md)
