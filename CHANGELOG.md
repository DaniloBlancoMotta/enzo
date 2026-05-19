# Changelog

All notable changes to Enzo follow [Keep a Changelog](https://keepachangelog.com/)
and adhere to [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2026-05-19

### Added

**Core**
- `ObservableSkill` ABC with metaclass (`_ObservableSkillMeta`) that automatically
  wraps every `run()` method (sync or async) in an OpenTelemetry span — making
  observability a compile-time contract, not an opt-in.
- `ObservableSkillContractError` raised at class-definition time when a concrete
  subclass omits `run()`.
- `Platform` — declarative capability compositor with `start()` / `shutdown()`
  lifecycle and context-manager support; configures OTel `TracerProvider` with
  configurable sampler (`ENZO_SAMPLING_SUCCESS`) and exporter selection
  (`ENZO_OTEL_EXPORTER=console|otlp`).
- `Registry` — skill registry for named lookup and introspection.
- `EnzoSession` context propagation via `current_session()` thread-local, carrying
  `session_id`, `user_id`, and `intent` into every auto-instrumented span.
- `protocols.py` — `AuditLogProtocol` structural type for dependency-inversion.

**Observability**
- Typed span helpers aligned with OpenInference 0.1.x semantic conventions:
  `llm_call_span`, `retrieval_span`, `tool_call_span`, `eval_span`.
- `PIIFilteringExporter` — `SpanExporter` wrapper that applies PII masking before
  any span reaches a sink; covers `llm.invocation_parameters`, `llm.prompt`,
  `tool.parameters`, `retrieval.query`, `enzo.user_id`.
- `PIIFilteringProcessor` — convenience `BatchSpanProcessor` pre-wired with the
  PII filter.
- `attach_pii_filter()` helper for one-line integration.

**Compliance**
- `PIIMasker` — injectable, thread-safe regex masker with a per-instance pattern
  registry; replaces matches with `<MASKED:LABEL>` tokens.
- 6 default PII patterns: `JWT`, `API_KEY`, `EMAIL`, `CNPJ`, `CPF`, `PHONE_BR`
  (with full Brazilian DDI/DDD/9-digit normalisation and word-boundary guards).
- `register_pattern()` / `mask()` module-level API for backward-compatible global
  masker access.
- `AuditLog` — append-only SQLite audit log in WAL mode; DDL enforces immutability
  via `BEFORE UPDATE` and `BEFORE DELETE` triggers; indexed on `session_id` and
  `ts`; stores session, user, intent, decision, model, cost, latency, safety
  trigger, and free-form JSON payload per record.
- `RetentionPolicy` — configurable TTL pruning (`ENZO_RETENTION_DAYS`, default 30)
  using a safe table-swap strategy that preserves trigger integrity even across
  partial failures.

**Evals**
- `GoldenDataset` YAML loader — reads `cases` from `*.yml` fixtures with
  `input`, `expected`, `tags`, and per-case `slo` overrides.
- `EvalAsserts` harness — `assert_contains`, `assert_json_schema`,
  `assert_latency`, `assert_cost` assertion primitives.
- `run_harness()` — compares a `GoldenRunResult` against a `SLOSpec`; produces
  a `HarnessReport` with `SLODiff` entries covering pass-rate minimum, p95
  latency ceiling, average cost ceiling, and optional regression detection
  against a baseline (configurable drop/growth thresholds).
- `HarnessReport.to_json()` for CI artefact upload.

**Routing**
- `LLMProvider` Protocol — structural interface (`name`, `call()`, `stream()`)
  enabling any provider without inheritance.
- `LLMProviderError` / `LLMProviderRateLimitError` / `LLMProviderTimeoutError`
  exception hierarchy for typed fallback logic.
- `AnthropicProvider` — async adapter wrapping the `anthropic` SDK with
  `llm_call_span` instrumentation; populates `llm.token_count.prompt` and
  `llm.token_count.completion` span attributes.
- `Router` — priority-ordered provider chain; retries only on retryable errors
  (`RateLimit`, `Timeout`); non-retryable errors abort the chain immediately;
  streaming delegates exclusively to the primary provider.

**Latency**
- `TimeoutPolicy` — per-category timeout map with five canonical categories:
  `TEXT` (15 s), `REASONING` (40 s), `IMAGE` (60 s), `RETRIEVAL` (2 s),
  `TOOL_CALL` (5 s); supports runtime overrides.
- `CircuitBreaker` — three-state (`CLOSED → OPEN → HALF_OPEN`) breaker with
  configurable `failure_threshold` and `reset_after_s`; thread-safe under `Lock`;
  `call()` helper integrates guard + record in one step.

**Cost**
- `CostTracker` — records `CostEvent` per LLM call; emits three OTel counters
  (`enzo.tokens.input`, `enzo.tokens.output`, `enzo.cost.usd`) dimensioned by
  `model`, `feature`, and `user_id`; annotates the active span with
  `enzo.cost.usd`; optionally writes to `AuditLog`.
- `Pricing` value type (USD per 1 M input/output tokens) with a built-in table
  covering Claude Sonnet/Haiku/Opus, GPT-4o/mini, and Gemini 1.5 Pro.
- `register_pricing()` for custom enterprise contract overrides.

**Guardrails**
- `RuleEngine` — ordered `Rule` list where the first matching trigger wins;
  produces an auditable `Decision` (UUID, timestamp, rule name, action, reason,
  metadata).
- `keyword_trigger()` and `regex_trigger()` built-in trigger factories.
- `EscalationDetector` — detects four escalation signals with calibrated
  confidence scores: frustration language (0.8), trigger words (0.9), explicit
  human request (1.0), and message repetition (0.7); configurable per instance
  for locale/domain-specific vocabularies.
- `detect_escalation()` module-level convenience function.

**CLI**
- `enzo init <scenario>` — scaffolds a runnable project from one of three
  built-in templates: `rag_observado`, `agent_tools`, `classifier_calibrado`.
- `enzo explain` — prints human-readable span/trace summaries from the local
  OTel store.
- `enzo diagnose` — health-check that validates SDK configuration, audit log
  connectivity, and sampler settings.

**End-to-end scenarios (templates)**
- `rag_observado` — RAG pipeline with retrieval + LLM spans, PII filtering, and
  cost tracking.
- `agent_tools` — tool-calling agent with `tool_call_span` instrumentation and
  guardrail integration.
- `classifier_calibrado` — intent classifier with golden-dataset eval harness
  and SLO enforcement.

**CI**
- Pipeline: lint (ruff check + format), type-check (mypy strict), unit +
  integration tests (pytest, 80% coverage floor, Python 3.11 + 3.12 matrix),
  overhead budget (platform tax ≤ 5%), and golden eval job on pull requests.
- `check_observable_skill.py` pre-commit / CI tool that statically verifies
  every concrete `ObservableSkill` subclass carries `__enzo_observable__`.
