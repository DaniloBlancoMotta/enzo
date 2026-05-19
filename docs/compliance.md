# Compliance & Audit

`enzo.compliance` provides three building blocks for operating AI agents under data-governance requirements (LGPD, GDPR, SOC 2):

- **`AuditLog`** — append-only SQLite log with database-level write protection.
- **`mask()`** — regex PII masking applied before any sink (spans, logs, exports).
- **`RetentionPolicy`** — TTL-based pruning of old audit records.

---

## `AuditLog`

### Opening a log

```python
from enzo.compliance.audit_log import AuditLog

# Default path: ~/.enzo/audit.db (overridable via ENZO_AUDIT_DB_PATH)
audit = AuditLog()

# Explicit path — useful for tests or per-service isolation
audit = AuditLog(path="/var/app/audit/prod.db")
```

The database is created on first use. Parent directories are created automatically.

### Recording an entry

```python
record_id = audit.record(
    session_id="sess-abc123",
    result="ok",                        # required; "ok", "error", "escalation"
    intent="product_question",
    decision="answered",
    user_id="<MASKED:EMAIL>",           # always pass post-masked user identifiers
    model="claude-sonnet-4-6",
    model_version="20260101",
    cost_usd=0.000234,
    latency_ms=1420,
    safety_trigger=None,                # set when a guardrail fired
    payload={"tokens_in": 120, "tokens_out": 340},
)
print(record_id)  # UUID for correlation
```

`record()` returns a UUID string that can be included in API responses or correlated with OTel trace IDs.

### Replaying a session

```python
records = audit.replay(session_id="sess-abc123")

for r in records:
    print(r.ts, r.result, r.cost_usd)
```

Records are returned in ascending timestamp order. `replay()` returns a list of `AuditRecord` frozen dataclasses.

### `AuditRecord` fields

| Field | Type | Description |
|---|---|---|
| `id` | `str` | UUID primary key |
| `session_id` | `str` | Conversation / request session |
| `user_id` | `str \| None` | Masked user identifier |
| `ts` | `str` | ISO-8601 UTC timestamp |
| `intent` | `str \| None` | Detected or labelled intent |
| `decision` | `str \| None` | Outcome taken by the agent |
| `model` | `str \| None` | LLM model identifier |
| `cost_usd` | `float \| None` | Dollar cost of the call |
| `latency_ms` | `int \| None` | Wall-clock latency |
| `safety_trigger` | `str \| None` | Guardrail kind that fired, if any |
| `result` | `str` | Top-level outcome: `ok`, `error`, `escalation` |
| `payload` | `dict` | Arbitrary JSON for additional context |

### Append-only enforcement

Two SQLite triggers block any `UPDATE` or `DELETE` on the `audit` table:

```sql
CREATE TRIGGER audit_no_update
BEFORE UPDATE ON audit
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;

CREATE TRIGGER audit_no_delete
BEFORE DELETE ON audit
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
```

!!! warning "Filesystem-level protection"
    SQLite triggers prevent application-level mutations. Full WORM guarantees
    require filesystem-level controls (immutable S3 bucket, WORM-enabled
    storage, file integrity monitoring). This is the operator's responsibility.

---

## PII Masking

`mask()` scans text with ordered regex patterns and replaces matches with `<MASKED:LABEL>` tokens. Apply it before passing any user-sourced text to spans, logs, or the audit log.

```python
from enzo.compliance.pii_masking import mask

result = mask("Contato: joao@empresa.com, CPF 123.456.789-00, tel (11) 99999-8888")

print(result.text)
# Contato: <MASKED:EMAIL>, CPF <MASKED:CPF>, tel <MASKED:PHONE_BR>

print(result.hits)
# {'EMAIL': 1, 'CPF': 1, 'PHONE_BR': 1}

print(result.changed)  # True
```

### Built-in patterns

Patterns are applied in this order (high-specificity first to avoid substring canibalisation):

| Label | Matches |
|---|---|
| `JWT` | `eyJ...` bearer tokens |
| `API_KEY` | `sk-...` / `pk-...` style keys (≥ 20 chars) |
| `EMAIL` | Standard email addresses |
| `CNPJ` | Brazilian company tax ID (with or without formatting) |
| `CPF` | Brazilian individual tax ID (with or without formatting) |
| `PHONE_BR` | Brazilian phone numbers (with/without country code, DDD, mobile 9) |

### Registering custom patterns

```python
from enzo.compliance.pii_masking import register_pattern

register_pattern("INTERNAL_ID", r"INT-\d{6}")
register_pattern("ACCOUNT_NUM", r"\bACC-[A-Z0-9]{8}\b")
```

`register_pattern` is thread-safe and takes effect immediately.

### Fail-open design

If a registered regex raises `re.error` at match time, it is skipped with a warning log — the rest of the patterns still run and the call is not blocked. Masking is a defence-in-depth layer, not an execution gate.

---

## Retention Policy

### Basic usage

```python
from enzo.compliance.audit_log import AuditLog
from enzo.compliance.retention import RetentionPolicy

audit = AuditLog()
policy = RetentionPolicy(audit_log=audit)  # days from ENZO_RETENTION_DAYS or 30

deleted = policy.prune_now()
print(f"Pruned {deleted} records older than {policy.cutoff.date()}")
```

### Configuring retention

| Method | Default | Description |
|---|---|---|
| `ENZO_RETENTION_DAYS` env var | `30` | Days to retain records |
| `RetentionPolicy(audit_log=..., days=90)` | — | Override per instance |

```python
# 90-day retention for compliance-heavy environments
policy = RetentionPolicy(audit_log=audit, days=90)
```

### Scheduling pruning

`prune_now()` is synchronous and can be called from any scheduler:

```python
# cron / systemd timer / GitHub Actions cron job
policy.prune_now()

# or wrap in a simple script
if __name__ == "__main__":
    from enzo.compliance.audit_log import AuditLog
    from enzo.compliance.retention import RetentionPolicy
    deleted = RetentionPolicy(AuditLog()).prune_now()
    print(f"Deleted {deleted} records.")
```

### How pruning works

SQLite `DELETE` is blocked by the append-only triggers. Pruning uses a copy-swap strategy:

1. Copies qualifying rows (those within the retention window) to `audit_tmp`.
2. Drops the triggers.
3. Drops the old `audit` table and renames `audit_tmp` to `audit`.
4. Restores the triggers in a `finally` block — they are always recreated even if an error occurs mid-swap.
5. Logs the operation to `retention_jobs` for auditability.

---

## LGPD Considerations

| Requirement | Enzo mechanism |
|---|---|
| Data minimisation | `mask()` before any sink; `raw=None` in `LLMResponse` |
| Right to erasure (individual records) | `_prune_older_than` + targeted copy-swap |
| Audit trail | Append-only `audit` table with `session_id` / `user_id` |
| Retention limits | `RetentionPolicy` with configurable TTL |
| Portability | `audit.replay(session_id)` returns structured records |

!!! info "Operator responsibilities"
    Enzo provides the tooling. Regulatory compliance requires your organisation to
    define retention periods, appoint a DPO, publish a privacy notice, and respond
    to data subject requests. Review with your legal team.

---

## See Also

- [Cost Tracking](cost.md) — `CostTracker.record()` can write to the audit log directly
- [Guardrails](guardrails.md) — set `safety_trigger` in audit entries when rules fire
- [Observability](capitulos/02-observabilidade.md) — PII filter in OTel span export pipeline
