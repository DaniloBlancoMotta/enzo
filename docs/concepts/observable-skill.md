# `ObservableSkill` — o contrato

Toda skill em Enzo herda de `enzo.ObservableSkill`. A metaclass envolve
`run()` em um span OpenTelemetry automático — não há `@trace` para esquecer.

## Forma mínima

```python
from enzo import ObservableSkill

class HelloSkill(ObservableSkill):
    def run(self, name: str) -> str:
        return f"Hello, {name}!"
```

## Async funciona igual

```python
class AsyncSkill(ObservableSkill):
    async def run(self, x: int) -> int:
        await asyncio.sleep(0)
        return x * 2
```

A metaclass detecta `iscoroutinefunction` e aplica o wrapper async correto.

## O que o span carrega

Atributos injetados automaticamente:

| Atributo | Origem |
|----------|--------|
| `enzo.skill` | Nome da classe |
| `enzo.session_id` | `EnzoSession.id` se `session_scope` estiver ativo |
| `enzo.user_id` | `EnzoSession.user_id` |
| `enzo.intent` | `EnzoSession.intent` |

Exceções são automaticamente registradas no span com `status=ERROR`.

## Defesa em profundidade

1. **Runtime**: `__init_subclass__` rejeita classes que não implementam
   `run()` com `ObservableSkillContractError`.
2. **Pre-commit**: `tools/check_observable_skill.py` faz AST scan; classes
   `*Skill` que não herdam de `ObservableSkill` em `src/enzo/` são
   rejeitadas antes do commit.
3. **CI**: o mesmo check roda em GitHub Actions.

Não tente burlar — adicione a herança.

## Por que metaclass

Decorator (`@trace`) é fácil de esquecer. Linting puro detecta mas não
auto-instrumenta. A metaclass garante que **a única forma de definir uma
skill é com instrumentação ativa**.
