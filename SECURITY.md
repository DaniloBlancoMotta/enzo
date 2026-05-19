# Security Policy

## Versões suportadas

Apenas a versão mais recente em `main` recebe correções de segurança durante o
estágio alpha (`0.x.y`). A partir de `1.0.0`, o último minor receberá patches.

## Reportando uma vulnerabilidade

**Não abra issue pública.** Report vulnerabilities via [GitHub Security Advisories](https://github.com/enzo-agent/enzo/security/advisories/new). For critical issues, email professor.daniloblanco@gmail.com. Include:

- Descrição da vulnerabilidade
- Passos para reproduzir
- Impacto observado / blast radius
- Versão afetada
- Sua sugestão de mitigação (opcional)

Responderemos em até 5 dias úteis. Resolução visada em ≤ 30 dias para severidade
crítica.

## Áreas de risco conhecidas

- **API keys em logs**: PII filter mascara `sk-*` e `pk-*` por padrão. Se você
  encontrar uma key vazando em span/audit, é bug — reporte.
- **Audit log mutável**: o SQLite tem triggers `no_update`/`no_delete` mas a
  imutabilidade depende do filesystem. Defesa adicional (WORM storage, file
  integrity monitoring) é responsabilidade do operador.
- **Injection em PII regex**: ataques que reformatem CPF/CNPJ podem evadir
  masking. Testes adversariais aceitos como contribuição.

## Compliance

Enzo é projetado para suportar LGPD/GDPR mas **não constitui aconselhamento
jurídico**. Compliance final é responsabilidade do operador.
