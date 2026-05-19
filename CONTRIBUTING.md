# Contributing to Enzo

Thank you for contributing. This document covers everything needed to get from zero to a passing pull request.

## Prerequisites

- Python 3.11 or 3.12
- Git
- A Unix-like shell or PowerShell (all commands below work on both)

---

## Development Setup

### 1. Clone and create a virtual environment

```bash
git clone https://github.com/enzo-agent/enzo.git
cd enzo
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\Activate.ps1
```

### 2. Install in editable mode with dev dependencies

```bash
pip install -e ".[dev]"
```

This installs the package in editable mode (source changes are reflected immediately) plus all development tools: `ruff`, `mypy`, `pytest`, `pytest-asyncio`, `pytest-benchmark`, `respx`, and `pre-commit`.

To include optional capabilities (routing SDK, evals YAML):

```bash
pip install -e ".[dev,all]"
```

### 3. Install pre-commit hooks

```bash
pre-commit install
```

Hooks run `ruff` (lint + format) and the `ObservableSkill` AST check before every commit.

### 4. Set your API key (for integration tests)

```bash
export ANTHROPIC_API_KEY=sk-ant-...
```

Integration tests are skipped automatically when the key is absent — unit tests always run without it.

---

## Running Tests

### Full test suite (unit + overhead + evals)

```bash
pytest
```

Coverage is enforced at 80 % (`--cov-fail-under=80`). The report prints to the terminal automatically.

### Unit tests only (fast feedback loop)

```bash
pytest tests/unit/
```

### Integration tests (requires `ANTHROPIC_API_KEY`)

```bash
pytest tests/integration/ -m integration
```

### Overhead / budget tests

These tests assert that the Enzo platform layer adds less than a defined latency budget to each call:

```bash
pytest tests/overhead/ -m overhead
```

### Eval tests (golden datasets)

```bash
pytest tests/eval/ -m eval
```

### Running a single test file

```bash
pytest tests/unit/test_routing.py -v
```

---

## Linting and Formatting

### Check and auto-fix with ruff

```bash
# Lint
ruff check src/ tests/

# Format
ruff format src/ tests/

# Lint + fix in one pass
ruff check --fix src/ tests/ && ruff format src/ tests/
```

Ruff is configured in `pyproject.toml` with rule sets `E`, `F`, `W`, `I`, `B`, `UP`, `SIM`, `RUF`. Line length is 100; `E501` is ignored (the formatter handles wrapping).

### Type checking with mypy (strict)

```bash
mypy src/enzo
```

The project runs mypy in strict mode (`strict = true`). All public functions must carry fully annotated signatures. Third-party stubs (`anthropic`, `openinference`, `opentelemetry`) are exempted via `ignore_missing_imports`.

Common patterns to follow:

```python
# Explicit return type and typed parameters
def record(self, *, model: str, tokens_in: int) -> CostEvent: ...

# Use X | None instead of Optional[X]
def get(self, key: str) -> str | None: ...

# Protocol for structural subtyping — no ABC inheritance needed
@runtime_checkable
class LLMProvider(Protocol):
    name: str
    async def call(self, prompt: str, *, model: str) -> LLMResponse: ...
```

---

## Code Style

### `ObservableSkill` contract

Every class whose name ends in `Skill` inside `src/enzo/` **must** inherit from `ObservableSkill`. The pre-commit hook and CI enforce this via AST scan:

```python
from enzo import ObservableSkill

class MySkill(ObservableSkill):
    async def run(self, input: str) -> str:
        ...
```

Attempting to commit a bare `class FooSkill:` will be rejected by the hook.

### Dataclasses

Prefer `@dataclass(slots=True, frozen=True)` for value objects (responses, events, records) and `@dataclass(slots=True)` for mutable accumulators. Avoid writing `__init__` by hand.

### Error hierarchy

All Enzo errors must extend `EnzoError` from `enzo.core.exceptions`. Create sub-hierarchies per module (e.g. `LLMProviderError → LLMProviderTimeoutError`).

### Async

Use `async def` for all I/O-bound operations. Do not call `asyncio.run()` inside library code — leave event loop management to the caller.

---

## Pull Request Process

### Branch naming

```
feat/<short-description>
fix/<issue-number>-<short-description>
docs/<short-description>
refactor/<short-description>
```

### Commit conventions

Follow [Conventional Commits](https://www.conventionalcommits.org/):

```
feat(cost): add register_pricing() for enterprise contracts
fix(routing): handle 429 from Anthropic SDK as RateLimitError
docs(latency): add circuit breaker state diagram
test(guardrails): add repetition detection golden cases
refactor(audit): extract _row_to_record helper
```

Breaking changes must include `BREAKING CHANGE:` in the commit footer.

### Checklist before opening a PR

- [ ] `ruff check src/ tests/` passes with no errors
- [ ] `ruff format --check src/ tests/` passes
- [ ] `mypy src/enzo` passes with no errors
- [ ] `pytest` passes with coverage >= 80 %
- [ ] New public APIs have type annotations and docstrings
- [ ] New `*Skill` classes inherit from `ObservableSkill`
- [ ] Any new pricing values reference a public source in a comment
- [ ] New capabilities include a docs page and a `docs/mkdocs.yml` nav entry

### Review expectations

- All CI checks must be green before review begins.
- Reviewers will request tests for any logic branch not covered.
- New adapters (providers, observability backends, compliance engines) require an RFC issue before implementation. Open an issue using the RFC template and wait for discussion before investing in code.

---

## Project Layout

```
src/enzo/
├── core/           # ObservableSkill, EnzoSession, Registry, exceptions
├── routing/        # LLMProvider Protocol, Router, AnthropicProvider
├── cost/           # CostTracker, Pricing, OTel counters
├── latency/        # TimeoutPolicy, CircuitBreaker
├── guardrails/     # RuleEngine, detect_escalation
├── compliance/     # AuditLog, mask(), RetentionPolicy
├── observability/  # OTel spans, PII filter, adapter
├── evals/          # Harness, golden datasets, asserts
└── cli/            # Typer CLI (init, explain, diagnose)

tests/
├── unit/           # Fast, no I/O, no API keys
├── integration/    # Requires ANTHROPIC_API_KEY
├── overhead/       # Platform-tax budget assertions
└── eval/           # Golden dataset evaluation tests
```

---

## Getting Help

- Open a [GitHub Discussion](https://github.com/enzo-agent/enzo/discussions) for design questions.
- Open an [Issue](https://github.com/enzo-agent/enzo/issues) for bugs — include a minimal reproducer.
- Read `COUNCIL_REPORT.md` for architecture rationale before proposing large structural changes.
