# Guardrails & Governance

Enzo's guardrails run **outside the prompt** — they are deterministic code, not instructions to the model. This makes them auditable, testable, and immune to prompt injection.

The module provides two complementary mechanisms:

- `RuleEngine` — a first-match rule evaluator that maps text patterns to named actions.
- `detect_escalation` — a signal detector that identifies when a conversation should be handed off to a human operator.

---

## `RuleEngine`

### Building a rule set

```python
from enzo.guardrails.rules import (
    Action, Rule, RuleEngine,
    keyword_trigger, regex_trigger,
)

engine = RuleEngine()

engine.add(Rule(
    name="block_pii_request",
    trigger=keyword_trigger("cpf", "cartão de crédito", "senha"),
    action=Action(name="block", payload={"reason": "pii_request"}),
))

engine.add(Rule(
    name="flag_competitor_mention",
    trigger=regex_trigger(r"\b(competitor_a|competitor_b)\b"),
    action=Action(name="flag", payload={"severity": "low"}),
))

engine.add(Rule(
    name="catch_all_escalation",
    trigger=keyword_trigger("reclamar", "cancelar conta"),
    action=Action(name="escalate"),
))
```

Rules are evaluated in the order they were added. The first rule whose trigger matches wins.

### Evaluating input

```python
decision = engine.evaluate("Quero cancelar minha conta imediatamente")

if decision.matched:
    print(decision.action)       # "escalate"
    print(decision.rule_name)    # "catch_all_escalation"
    print(decision.reason)       # "rule 'catch_all_escalation' matched"
    print(decision.timestamp)    # ISO-8601 UTC
    print(decision.id)           # UUID for audit correlation
else:
    print("no rule matched — allow")
```

### `Decision` fields

| Field | Type | Description |
|---|---|---|
| `id` | `str` | UUID — use for audit log correlation |
| `matched` | `bool` | Whether any rule fired |
| `rule_name` | `str \| None` | Name of the matching rule |
| `action` | `str \| None` | Action name from `Action.name` |
| `reason` | `str` | Human-readable explanation |
| `timestamp` | `str` | ISO-8601 UTC string |
| `metadata` | `dict` | Merged `Action.payload` + regex capture groups |

---

## Trigger Types

### `keyword_trigger`

Checks whether any of the given words appear in the text. Case-insensitive by default.

```python
trigger = keyword_trigger("urgent", "asap", case_sensitive=False)
trigger("Please respond ASAP!")  # True
```

### `regex_trigger`

Returns `True` for a plain match, or a `dict` of named capture groups when the pattern uses `(?P<name>...)`:

```python
trigger = regex_trigger(r"ticket #(?P<ticket_id>\d+)")
result = trigger("See ticket #4821 for details")
# result == {"ticket_id": "4821"}
```

When capture groups are returned, they are merged into `Decision.metadata`.

### Custom triggers

A trigger is any `Callable[[str], bool | dict]`:

```python
def sentiment_trigger(text: str) -> bool:
    score = my_sentiment_model(text)
    return score < -0.7  # very negative

engine.add(Rule(
    name="negative_sentiment",
    trigger=sentiment_trigger,
    action=Action(name="escalate", payload={"reason": "negative_sentiment"}),
))
```

---

## Escalation Detection

`detect_escalation` inspects a message and optional conversation history for signals that indicate the user should be transferred to a human:

```python
from enzo.guardrails.escalation import detect_escalation, EscalationSignal

signals = detect_escalation(
    current_message="Isso é um absurdo!! Quero falar com um humano!",
    history=["Como rastreio meu pedido?", "Como rastreio meu pedido?"],
    repeat_threshold=2,
)

for sig in signals:
    if sig.should_escalate:   # confidence >= 0.5
        print(f"{sig.kind} ({sig.confidence:.0%}): {sig.reason}")
```

### Signal kinds and confidence

| Kind | Confidence | Trigger condition |
|---|---|---|
| `frustration` | 0.80 | Profanity, repeated `!`, words like "absurdo" / "inaceitável" |
| `trigger_word` | 0.90 | Terms: "gerente", "cancelar conta", "procon", "reclamação", etc. |
| `explicit_request` | 1.00 | User explicitly asks for a human agent |
| `repetition` | 0.70 | Same message appears ≥ `repeat_threshold` times in history |

`EscalationSignal.should_escalate` returns `True` when `confidence >= 0.5`.

### Handoff pattern

```python
from enzo.guardrails.escalation import detect_escalation

async def respond(message: str, history: list[str], session_id: str) -> str:
    signals = detect_escalation(
        current_message=message,
        history=history,
    )
    high_confidence = [s for s in signals if s.should_escalate]

    if high_confidence:
        # Log to audit before handing off
        audit.record(
            session_id=session_id,
            result="escalation",
            safety_trigger=high_confidence[0].kind,
            payload={"reason": high_confidence[0].reason},
        )
        return transfer_to_human_queue(session_id)

    return await llm_response(message)
```

---

## Integrating with `ObservableSkill`

```python
from enzo import ObservableSkill
from enzo.guardrails.rules import RuleEngine, Rule, Action, keyword_trigger

class SupportSkill(ObservableSkill):
    def __init__(self, engine: RuleEngine) -> None:
        self.engine = engine

    async def run(self, message: str) -> str:
        decision = self.engine.evaluate(message)
        if decision.matched and decision.action == "block":
            return "Desculpe, não posso ajudar com esse tipo de solicitação."
        response = await router.call(message, model="claude-haiku-4-5")
        return response.text
```

The span wrapping provided by `ObservableSkill` will capture the full call, including any guardrail-triggered early returns.

---

## See Also

- [Compliance & Audit](compliance.md) — persist `Decision.id` and `safety_trigger` to the audit log
- [ObservableSkill](concepts/observable-skill.md) — embed guardrails inside instrumented skills
- [LLM Routing](routing.md) — routing layer that guardrails sit in front of
