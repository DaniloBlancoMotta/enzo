# Latency Management

`enzo.latency` provides two complementary primitives: `TimeoutPolicy` maps operation categories to sensible time budgets, and `CircuitBreaker` protects downstream services from cascading failure.

---

## `TimeoutPolicy`

### Categories and defaults

Operations are grouped by the nature of their latency profile:

| `TimeoutCategory` | Default (s) | Typical use |
|---|---|---|
| `TEXT` | 15 | Standard text generation |
| `REASONING` | 40 | Extended thinking / chain-of-thought |
| `IMAGE` | 60 | Vision / multimodal calls |
| `RETRIEVAL` | 2 | Vector store / search |
| `TOOL_CALL` | 5 | Tool/function execution |

### Basic usage

```python
from enzo.latency.timeouts import TimeoutPolicy, TimeoutCategory

policy = TimeoutPolicy()

# Read the configured timeout for a category
t = policy.get(TimeoutCategory.TEXT)   # 15.0

# Override for this application instance
policy.override(TimeoutCategory.REASONING, 60.0)

# Pass to the provider call
response = await provider.call(
    prompt,
    model="claude-sonnet-4-6",
    timeout=policy.get(TimeoutCategory.TEXT),
)
```

### Lenient policy for load tests

```python
# All timeouts doubled — prevents false positives under CI load
policy = TimeoutPolicy.lenient()
```

!!! warning "Shared mutation"
    `TimeoutPolicy` is mutable. Create one instance per application component;
    avoid sharing a single instance between unrelated services or it becomes a
    global mutable config.

### Custom policy from scratch

```python
policy = TimeoutPolicy(timeouts={
    TimeoutCategory.TEXT: 10.0,
    TimeoutCategory.RETRIEVAL: 1.5,
    TimeoutCategory.TOOL_CALL: 3.0,
    TimeoutCategory.IMAGE: 45.0,
    TimeoutCategory.REASONING: 90.0,
})
```

---

## `CircuitBreaker`

### State machine

```
         failure_threshold reached
CLOSED ─────────────────────────────► OPEN
  ▲                                     │
  │  success on probe                   │ reset_after_s elapsed
  │                                     ▼
  └──────────────────────────── HALF_OPEN
         failure on probe ──────────► OPEN (clock reset)
```

- **CLOSED**: all calls pass through; consecutive failure counter increments on each failure.
- **OPEN**: all calls are rejected immediately with `CircuitOpenError` until `reset_after_s` elapses.
- **HALF_OPEN**: exactly one probe call is allowed. Success closes the circuit; failure re-opens it and resets the timer.

### Creating a breaker

```python
from enzo.latency.circuit_breaker import CircuitBreaker, CircuitOpenError

breaker = CircuitBreaker(
    failure_threshold=5,   # consecutive failures before opening
    reset_after_s=30.0,    # seconds to wait before half-open probe
)
```

| Parameter | Default | Description |
|---|---|---|
| `failure_threshold` | `5` | Consecutive failures that trip the breaker |
| `reset_after_s` | `30.0` | Seconds in OPEN before transitioning to HALF_OPEN |

### Using the `call()` helper

`call()` wraps any callable, records success/failure, and raises `CircuitOpenError` when the circuit is open:

```python
import httpx

async def fetch_documents(query: str) -> list[str]:
    resp = httpx.get(f"https://search.example.com/?q={query}")
    resp.raise_for_status()
    return resp.json()["results"]

try:
    results = breaker.call(fetch_documents, query="enzo docs")
except CircuitOpenError as exc:
    # Circuit is open — return cached results or degrade gracefully
    print(exc)  # circuit is OPEN (failures=5); retry after ~30.0s
    results = []
```

### Manual state management

For async code or when you need finer control:

```python
if not breaker.allow():
    raise CircuitOpenError("circuit open, skipping call")

try:
    response = await provider.call(prompt, model="claude-sonnet-4-6")
    breaker.record_success()
except Exception:
    breaker.record_failure()
    raise
```

### Inspecting state

```python
from enzo.latency.circuit_breaker import CircuitState

print(breaker.state)               # CircuitState.CLOSED / OPEN / HALF_OPEN
print(breaker.consecutive_failures)  # int
```

---

## Combining Both Primitives

A common pattern is to read the timeout from `TimeoutPolicy` and guard the call with a `CircuitBreaker`:

```python
from enzo.latency.timeouts import TimeoutPolicy, TimeoutCategory
from enzo.latency.circuit_breaker import CircuitBreaker, CircuitOpenError

policy = TimeoutPolicy()
breaker = CircuitBreaker(failure_threshold=3, reset_after_s=20.0)

async def safe_llm_call(prompt: str) -> str:
    if not breaker.allow():
        raise CircuitOpenError("LLM circuit is open")
    try:
        response = await provider.call(
            prompt,
            model="claude-sonnet-4-6",
            timeout=policy.get(TimeoutCategory.TEXT),
        )
        breaker.record_success()
        return response.text
    except Exception:
        breaker.record_failure()
        raise
```

!!! note "Multi-process deployments"
    `CircuitBreaker` state is in-process only. Each worker process maintains
    its own breaker independently. For cluster-level state, use a shared
    backing store (Redis, etc.) and update `record_success` / `record_failure`
    from the shared counter.

---

## See Also

- [LLM Routing](routing.md) — pass `timeout=` to `AnthropicProvider.call()`
- [Cost Tracking](cost.md) — tighter timeouts reduce runaway spend
- [Guardrails](guardrails.md) — combine with circuit breaker for end-to-end resilience
