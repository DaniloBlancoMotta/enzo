# Cost Tracking & Token Economics

`enzo.cost` measures token consumption and dollar spend per LLM call, emits OpenTelemetry counters dimensioned by model, feature, and user, and optionally writes entries to the [audit log](compliance.md).

No extra install is required — cost tracking is part of the core package.

---

## Quick Start

```python
from enzo.cost.tracker import CostTracker, default_tracker

tracker = CostTracker()  # per-session instance, or use default_tracker()

response = await provider.call("Hello", model="claude-sonnet-4-6", max_tokens=256)

event = tracker.record(
    model=response.model,
    tokens_in=response.tokens_in,
    tokens_out=response.tokens_out,
    feature="chat",
    user_id="user-42",
)

print(f"${event.cost_usd:.6f}  ({event.total_tokens} tokens)")
print(f"Session total: ${tracker.total_cost_usd:.4f}")
```

---

## `CostTracker`

A mutable accumulator. Instantiate one per agent session or use `default_tracker()` for a process-level singleton.

```python
@dataclass(slots=True)
class CostTracker:
    events: list[CostEvent]
    total_cost_usd: float
    total_tokens_in: int
    total_tokens_out: int
```

### `.record()` parameters

| Parameter | Type | Description |
|---|---|---|
| `model` | `str` | Model identifier, e.g. `"claude-sonnet-4-6"` |
| `tokens_in` | `int` | Input token count from `LLMResponse` |
| `tokens_out` | `int` | Output token count from `LLMResponse` |
| `feature` | `str \| None` | Logical feature name for metric dimensions |
| `user_id` | `str \| None` | User identifier (mask PII before passing) |
| `audit_log` | `AuditLog \| None` | If provided, writes a cost entry to the audit log |
| `session_id` | `str \| None` | Required when `audit_log` is set |

Returns a `CostEvent` snapshot.

### `CostEvent`

```python
@dataclass(slots=True, frozen=True)
class CostEvent:
    model: str
    tokens_in: int
    tokens_out: int
    cost_usd: float
    feature: str | None
    user_id: str | None

    @property
    def total_tokens(self) -> int: ...
```

---

## Pricing Table

Prices are USD per 1 million tokens (input / output). Last updated May 2026.

| Model | Input / 1M | Output / 1M |
|---|---|---|
| `claude-sonnet-4-6` | $3.00 | $15.00 |
| `claude-haiku-4-5` | $0.80 | $4.00 |
| `claude-opus-4-7` | $15.00 | $75.00 |
| `gpt-4o` | $5.00 | $15.00 |
| `gpt-4o-mini` | $0.15 | $0.60 |
| `gemini-1.5-pro` | $1.25 | $5.00 |

Unknown models are tracked for tokens but report `cost_usd = 0.0` — Enzo never invents numbers.

### Overriding pricing (enterprise contracts)

```python
from enzo.cost.tracker import register_pricing, Pricing

register_pricing(
    "claude-sonnet-4-6",
    Pricing(input_per_million=2.50, output_per_million=12.00),
)
```

`register_pricing` is thread-safe and takes effect immediately for all subsequent `.record()` calls.

---

## OTel Metrics

Every `.record()` call increments three OpenTelemetry counters:

| Metric name | Unit | Dimensions |
|---|---|---|
| `enzo.tokens.input` | tokens | `model`, `feature` (opt), `user_id` (opt) |
| `enzo.tokens.output` | tokens | `model`, `feature` (opt), `user_id` (opt) |
| `enzo.cost.usd` | USD | `model`, `feature` (opt), `user_id` (opt) |

If a span is active at the time of recording, `enzo.cost.usd` and `enzo.cost.feature` are also written as span attributes — visible directly in your APM without a separate metrics query.

---

## Audit Integration

Pass `audit_log` and `session_id` to write a cost entry to the append-only audit log:

```python
from enzo.compliance.audit_log import AuditLog
from enzo.cost.tracker import CostTracker

audit = AuditLog()  # defaults to ~/.enzo/audit.db
tracker = CostTracker()

event = tracker.record(
    model="claude-sonnet-4-6",
    tokens_in=120,
    tokens_out=340,
    feature="support-chat",
    user_id="u-1234",
    audit_log=audit,
    session_id="sess-abc",
)
```

The audit entry stores `tokens_in`, `tokens_out`, `feature`, model, and `cost_usd` — enabling per-user cost attribution for LGPD/GDPR data subject requests.

---

## Aggregating Across a Session

```python
tracker = CostTracker()

for turn in conversation_turns:
    response = await router.call(turn.prompt, model="claude-sonnet-4-6")
    tracker.record(model=response.model,
                   tokens_in=response.tokens_in,
                   tokens_out=response.tokens_out,
                   feature="conversation")

print(f"Total input  tokens: {tracker.total_tokens_in}")
print(f"Total output tokens: {tracker.total_tokens_out}")
print(f"Total cost USD     : ${tracker.total_cost_usd:.4f}")

# Inspect individual calls
for ev in tracker.events:
    print(f"  {ev.model}: ${ev.cost_usd:.6f}")
```

---

## See Also

- [LLM Routing](routing.md) — `LLMResponse` carrying `tokens_in` / `tokens_out`
- [Compliance & Audit](compliance.md) — append-only audit log
- [Latency Management](latency.md) — control costs indirectly through timeouts
