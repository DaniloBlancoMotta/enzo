# LLM Routing & Multi-Provider

Enzo's routing layer decouples your application code from any specific LLM vendor. A lightweight `LLMProvider` Protocol defines the contract; the `Router` handles fallback chains; `AnthropicProvider` ships as the default implementation.

Install the routing extra before using this module:

```bash
pip install enzo-agent[routing]
```

---

## `LLMProvider` Protocol

`LLMProvider` is a [`typing.Protocol`](https://docs.python.org/3/library/typing.html#typing.Protocol) — structural subtyping, no inheritance required. Any class that exposes the right attributes and methods is accepted at runtime (the protocol is `@runtime_checkable`).

```python
from enzo.routing import LLMProvider, LLMResponse

class MyMockProvider:
    name = "mock"

    async def call(self, prompt: str, *, model: str, **kwargs) -> LLMResponse:
        return LLMResponse(text="ok", model=model)

    async def stream(self, prompt: str, *, model: str, **kwargs):
        yield "ok"

assert isinstance(MyMockProvider(), LLMProvider)  # passes
```

### `LLMResponse`

Every provider returns a standardised, frozen dataclass:

| Field | Type | Description |
|---|---|---|
| `text` | `str` | Concatenated text from all content blocks |
| `model` | `str` | Exact model identifier used |
| `tokens_in` | `int` | Input tokens reported by the provider |
| `tokens_out` | `int` | Output tokens reported by the provider |
| `finish_reason` | `str \| None` | `end_turn`, `max_tokens`, etc. |
| `tool_calls` | `tuple[Mapping, ...]` | Tool-use blocks when present |
| `raw` | `Mapping \| None` | Raw provider payload (debug only, never logged) |

`response.total_tokens` is a convenience property returning `tokens_in + tokens_out`.

---

## Error Hierarchy

All routing errors extend `EnzoError` and can be caught at different levels of specificity:

```
EnzoError
└── LLMProviderError          ← generic provider failure
    ├── LLMProviderTimeoutError   (also inherits TimeoutError)
    └── LLMProviderRateLimitError
```

`LLMProviderTimeoutError` and `LLMProviderRateLimitError` are classified as **retryable** — the `Router` falls back to the next provider on these. Any other `LLMProviderError` aborts the chain immediately.

---

## `Router` — Fallback Chain

```python
from enzo.routing import Router
from enzo.routing.impl.anthropic_provider import AnthropicProvider

primary = AnthropicProvider()
fallback = AnthropicProvider(api_key="backup-key")

router = Router(providers=[primary, fallback])

# Tries primary first; falls back to secondary on timeout or rate-limit.
response = await router.call(
    "Summarise this document.",
    model="claude-sonnet-4-6",
    max_tokens=1024,
    temperature=0.2,
)
print(response.text)
```

!!! info "Fallback scope"
    Fallback only applies to `.call()`. `.stream()` uses the primary provider
    exclusively — switching providers mid-stream would deliver a broken partial
    response to the end user.

The router emits an `llm.route` OpenTelemetry span with:

- `enzo.router.providers` — comma-separated list of all providers
- `enzo.router.chosen` — name of the provider that succeeded
- `enzo.router.fallbacks` — number of providers skipped before success
- `provider.fallback` events on each retryable failure

---

## `AnthropicProvider`

The default provider wraps the official `anthropic` SDK.

### Setup

```python
import os
from enzo.routing.impl.anthropic_provider import AnthropicProvider

# API key from environment (recommended)
os.environ["ANTHROPIC_API_KEY"] = "sk-ant-..."
provider = AnthropicProvider()

# Or pass explicitly (useful in secrets-manager flows)
provider = AnthropicProvider(api_key="sk-ant-...", timeout=30.0, max_retries=3)
```

`api_key` falls back to `ANTHROPIC_API_KEY` in the environment if not passed.

| Parameter | Default | Description |
|---|---|---|
| `api_key` | `None` → env | Anthropic API key |
| `timeout` | `20.0` | Default timeout in seconds per call |
| `max_retries` | `2` | Retries handled by the SDK for transient errors |
| `client` | `None` | Inject a pre-built `AsyncAnthropic` (useful in tests) |

### Calling with tools

```python
tools = [
    {
        "name": "get_weather",
        "description": "Returns current weather for a city.",
        "input_schema": {
            "type": "object",
            "properties": {"city": {"type": "string"}},
            "required": ["city"],
        },
    }
]

response = await provider.call(
    "What is the weather in São Paulo?",
    model="claude-sonnet-4-6",
    tools=tools,
)

if response.tool_calls:
    first_call = response.tool_calls[0]
    print(first_call["name"], first_call["input"])
```

### Streaming

```python
async for delta in provider.stream(
    "Write a haiku about distributed systems.",
    model="claude-haiku-4-5",
    max_tokens=128,
):
    print(delta, end="", flush=True)
```

### OTel spans

Every call emits an `llm.call` (or `llm.stream`) span with OpenInference attributes:

| Span attribute | Value |
|---|---|
| `openinference.span.kind` | `LLM` |
| `llm.provider` | `anthropic` |
| `llm.model_name` | model used |
| `llm.token_count.prompt` | `tokens_in` |
| `llm.token_count.completion` | `tokens_out` |
| `enzo.latency_ms` | wall-clock ms |

---

## Adding a Custom Provider

Implement the two async methods and set `name`:

```python
from collections.abc import AsyncIterator
from enzo.routing.adapter import LLMResponse

class VertexProvider:
    name = "vertex"

    async def call(self, prompt, *, model, max_tokens=512,
                   temperature=0.0, tools=None, timeout=None) -> LLMResponse:
        # ... call Vertex AI ...
        return LLMResponse(text=..., model=model, tokens_in=..., tokens_out=...)

    async def stream(self, prompt, *, model, max_tokens=512,
                     temperature=0.0, timeout=None) -> AsyncIterator[str]:
        # ... stream deltas ...
        yield "..."
```

Drop it into a `Router` and fallback logic applies automatically.

---

## See Also

- [Cost Tracking](cost.md) — record token spend after each `LLMResponse`
- [Latency Management](latency.md) — `TimeoutPolicy` and `CircuitBreaker`
- [ObservableSkill](concepts/observable-skill.md) — wrap routing calls inside instrumented skills
