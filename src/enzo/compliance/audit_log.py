"""Append-only audit log em SQLite (DESIGN D-004).

Triggers ``no_update`` e ``no_delete`` bloqueiam mutações no schema. A
imutabilidade absoluta depende do filesystem — defesa adicional (WORM, file
integrity monitoring) é responsabilidade do operador.

Cada registro carrega o suficiente para reconstruir a decisão:

- ``session_id``, ``user_id`` (hashable / mascarado por PII filter antes)
- ``intent`` detectada e ``decision`` tomada
- ``model`` + ``model_version`` que produziram a resposta
- ``cost_usd``, ``latency_ms``, ``result`` (sucesso/falha/escalonamento)
- ``safety_trigger`` se algum guardrail ativou
- ``payload`` JSON livre para detalhes adicionais

A leitura é via :meth:`replay`, retornando lista de dicts ordenada por
timestamp ASC.
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import Any

_LOG = logging.getLogger("enzo.compliance.audit")

_SCHEMA = """
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;

CREATE TABLE IF NOT EXISTS audit (
    id            TEXT PRIMARY KEY,
    session_id    TEXT NOT NULL,
    user_id       TEXT,
    ts            TEXT NOT NULL,
    intent        TEXT,
    decision      TEXT,
    model         TEXT,
    model_version TEXT,
    cost_usd      REAL,
    latency_ms    INTEGER,
    safety_trigger TEXT,
    result        TEXT NOT NULL,
    payload_json  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_session ON audit(session_id);
CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit(ts);

CREATE TRIGGER IF NOT EXISTS audit_no_update
BEFORE UPDATE ON audit
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;

CREATE TRIGGER IF NOT EXISTS audit_no_delete
BEFORE DELETE ON audit
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
"""

_RETENTION_SCHEMA = """
CREATE TABLE IF NOT EXISTS retention_jobs (
    id        TEXT PRIMARY KEY,
    started_ts TEXT NOT NULL,
    ended_ts   TEXT,
    deleted_count INTEGER
);
"""


@dataclass(slots=True, frozen=True)
class AuditRecord:
    """Uma entrada no audit log (read-side, imutável)."""

    id: str
    session_id: str
    user_id: str | None
    ts: str
    intent: str | None
    decision: str | None
    model: str | None
    model_version: str | None
    cost_usd: float | None
    latency_ms: int | None
    safety_trigger: str | None
    result: str
    payload: dict[str, Any]


def _default_path() -> Path:
    explicit = os.environ.get("ENZO_AUDIT_DB_PATH")
    if explicit:
        return Path(explicit).expanduser()
    return Path.home() / ".enzo" / "audit.db"


class AuditLog:
    """Append-only SQLite audit log.

    Instâncias compartilham conexão por thread (SQLite check_same_thread=False
    com lock interno) — suficiente para uso single-process. Aplicações
    multi-process devem usar uma conexão por processo (sqlite suporta).
    """

    _conn_lock: Lock

    def __init__(self, path: str | Path | None = None) -> None:
        self._path = Path(path).expanduser() if path else _default_path()
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._conn_lock = Lock()
        self._conn = sqlite3.connect(
            self._path,
            check_same_thread=False,
            isolation_level=None,  # autocommit
        )
        self._conn.row_factory = sqlite3.Row
        with self._conn_lock:
            self._conn.executescript(_SCHEMA)
            self._conn.executescript(_RETENTION_SCHEMA)

    @property
    def path(self) -> Path:
        return self._path

    @contextmanager
    def _cursor(self) -> Iterator[sqlite3.Cursor]:
        with self._conn_lock:
            cur = self._conn.cursor()
            try:
                yield cur
            finally:
                cur.close()

    def record(
        self,
        *,
        session_id: str,
        result: str,
        intent: str | None = None,
        decision: str | None = None,
        user_id: str | None = None,
        model: str | None = None,
        model_version: str | None = None,
        cost_usd: float | None = None,
        latency_ms: int | None = None,
        safety_trigger: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> str:
        """Insere um registro e retorna seu UUID."""
        record_id = str(uuid.uuid4())
        ts = datetime.now(UTC).isoformat()
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO audit (
                    id, session_id, user_id, ts, intent, decision,
                    model, model_version, cost_usd, latency_ms,
                    safety_trigger, result, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record_id,
                    session_id,
                    user_id,
                    ts,
                    intent,
                    decision,
                    model,
                    model_version,
                    cost_usd,
                    latency_ms,
                    safety_trigger,
                    result,
                    json.dumps(payload or {}, ensure_ascii=False),
                ),
            )
        return record_id

    def replay(self, session_id: str) -> list[AuditRecord]:
        """Retorna todos os registros da sessão, ordenados por timestamp."""
        with self._cursor() as cur:
            cur.execute(
                "SELECT * FROM audit WHERE session_id = ? ORDER BY ts ASC",
                (session_id,),
            )
            rows = cur.fetchall()
        return [_row_to_record(r) for r in rows]

    def count(self) -> int:
        with self._cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM audit")
            return int(cur.fetchone()[0])

    def close(self) -> None:
        with self._conn_lock:
            self._conn.close()

    # ----- usado pelo RetentionPolicy / não exposto fora -----

    def _prune_older_than(self, cutoff_iso: str) -> int:
        """Operação especial: bypass nos triggers via VACUUM-like.

        SQLite triggers bloqueiam DELETE direto. Para retention real, copiamos
        registros válidos para tabela tmp, dropamos e renomeamos. Isso é feito
        sob lock e auditado em ``retention_jobs``.

        Guarda contra falha parcial: ``audit_tmp`` é limpa antes de começar,
        e triggers são restaurados em ``finally`` mesmo se algo falhar no meio.
        """
        with self._cursor() as cur:
            job_id = str(uuid.uuid4())
            start = datetime.now(UTC).isoformat()
            cur.execute(
                "INSERT INTO retention_jobs (id, started_ts) VALUES (?, ?)",
                (job_id, start),
            )
            cur.executescript("DROP TABLE IF EXISTS audit_tmp;")
            cur.executescript(
                "CREATE TABLE audit_tmp AS SELECT * FROM audit WHERE 0;"
            )
            cur.execute(
                "INSERT INTO audit_tmp SELECT * FROM audit WHERE ts >= ?",
                (cutoff_iso,),
            )
            cur.execute("SELECT COUNT(*) FROM audit")
            total_before = int(cur.fetchone()[0])
            cur.execute("SELECT COUNT(*) FROM audit_tmp")
            kept = int(cur.fetchone()[0])
            deleted = total_before - kept
            try:
                cur.executescript(
                    """
                    DROP TRIGGER IF EXISTS audit_no_update;
                    DROP TRIGGER IF EXISTS audit_no_delete;
                    DROP TABLE audit;
                    ALTER TABLE audit_tmp RENAME TO audit;
                    CREATE INDEX IF NOT EXISTS idx_audit_session ON audit(session_id);
                    CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit(ts);
                    """
                )
            finally:
                cur.executescript(
                    """
                    CREATE TRIGGER IF NOT EXISTS audit_no_update
                      BEFORE UPDATE ON audit
                      BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
                    CREATE TRIGGER IF NOT EXISTS audit_no_delete
                      BEFORE DELETE ON audit
                      BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
                    """
                )
            end = datetime.now(UTC).isoformat()
            cur.execute(
                "UPDATE retention_jobs SET ended_ts = ?, deleted_count = ? WHERE id = ?",
                (end, deleted, job_id),
            )
            _LOG.info("retention pruned %d records older than %s", deleted, cutoff_iso)
        return deleted


def _row_to_record(row: sqlite3.Row) -> AuditRecord:
    return AuditRecord(
        id=row["id"],
        session_id=row["session_id"],
        user_id=row["user_id"],
        ts=row["ts"],
        intent=row["intent"],
        decision=row["decision"],
        model=row["model"],
        model_version=row["model_version"],
        cost_usd=row["cost_usd"],
        latency_ms=row["latency_ms"],
        safety_trigger=row["safety_trigger"],
        result=row["result"],
        payload=json.loads(row["payload_json"]),
    )
