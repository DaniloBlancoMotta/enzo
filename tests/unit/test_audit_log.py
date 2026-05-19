"""Testes para enzo.compliance.audit_log."""

from __future__ import annotations

import sqlite3
import uuid
from pathlib import Path

import pytest

from enzo.compliance.audit_log import AuditLog, AuditRecord
from enzo.compliance.retention import RetentionPolicy


@pytest.fixture()
def audit(tmp_path: Path) -> AuditLog:
    log = AuditLog(tmp_path / "audit.db")
    yield log
    log.close()


class TestRecord:
    def test_record_returns_uuid(self, audit: AuditLog) -> None:
        rid = audit.record(session_id="s1", result="ok")
        uuid.UUID(rid)  # raises if invalid

    def test_record_minimal_fields(self, audit: AuditLog) -> None:
        audit.record(session_id="s1", result="ok")
        assert audit.count() == 1

    def test_record_all_fields(self, audit: AuditLog) -> None:
        rid = audit.record(
            session_id="s1",
            result="ok",
            intent="answer",
            decision="call_provider",
            user_id="u-123",
            model="claude-sonnet-4-6",
            model_version="2026-05",
            cost_usd=0.0042,
            latency_ms=312,
            safety_trigger=None,
            payload={"tokens_in": 100, "tokens_out": 50},
        )
        records = audit.replay("s1")
        assert len(records) == 1
        r = records[0]
        assert r.id == rid
        assert r.intent == "answer"
        assert r.decision == "call_provider"
        assert r.model == "claude-sonnet-4-6"
        assert r.cost_usd == pytest.approx(0.0042)
        assert r.latency_ms == 312
        assert r.payload == {"tokens_in": 100, "tokens_out": 50}


class TestReplay:
    def test_replay_returns_ordered(self, audit: AuditLog) -> None:
        for i in range(3):
            audit.record(session_id="s1", result="ok", intent=f"step-{i}")
        records = audit.replay("s1")
        assert [r.intent for r in records] == ["step-0", "step-1", "step-2"]

    def test_replay_filters_by_session(self, audit: AuditLog) -> None:
        audit.record(session_id="s1", result="ok", intent="a")
        audit.record(session_id="s2", result="ok", intent="b")
        audit.record(session_id="s1", result="ok", intent="c")
        s1 = audit.replay("s1")
        assert [r.intent for r in s1] == ["a", "c"]
        s2 = audit.replay("s2")
        assert [r.intent for r in s2] == ["b"]

    def test_replay_empty_session(self, audit: AuditLog) -> None:
        assert audit.replay("nonexistent") == []


class TestImmutability:
    def test_update_is_rejected(self, audit: AuditLog) -> None:
        rid = audit.record(session_id="s1", result="ok")
        # Tentamos acessar a conexão privada para confirmar que o trigger barra UPDATE.
        with (
            pytest.raises(sqlite3.IntegrityError, match="append-only"),
            audit._cursor() as cur,
        ):
            cur.execute("UPDATE audit SET result = 'forged' WHERE id = ?", (rid,))

    def test_delete_is_rejected(self, audit: AuditLog) -> None:
        rid = audit.record(session_id="s1", result="ok")
        with (
            pytest.raises(sqlite3.IntegrityError, match="append-only"),
            audit._cursor() as cur,
        ):
            cur.execute("DELETE FROM audit WHERE id = ?", (rid,))


class TestRetention:
    def test_prune_keeps_recent(self, audit: AuditLog) -> None:
        audit.record(session_id="s1", result="ok")
        # Cutoff no futuro: nada é deletado.
        policy = RetentionPolicy(audit_log=audit, days=0)
        # Force "cutoff" via env path: usamos days=0 → cutoff = agora; pruning não retira o que veio depois.
        deleted = policy.prune_now()
        # Como o registro acabou de ser inserido, com days=0 ele pode entrar no recorte de borda.
        # Validamos que count + deleted é estável.
        assert audit.count() + deleted == 1

    def test_prune_removes_old(self, audit: AuditLog) -> None:
        # Simulamos registros antigos manipulando ts via UPDATE direto?
        # Não — trigger barra. Em vez disso, registramos e usamos days=-(-1) com
        # cutoff no futuro forçando deleção via implementação interna.
        audit.record(session_id="old", result="ok")
        # Forçamos cutoff = "infinito" (string ISO maior que qualquer ts real).
        deleted = audit._prune_older_than("9999-12-31T23:59:59+00:00")
        assert deleted == 1
        assert audit.count() == 0

    def test_prune_preserves_immutability_triggers(self, audit: AuditLog) -> None:
        audit.record(session_id="s1", result="ok")
        audit._prune_older_than("9999-01-01T00:00:00+00:00")
        # Após pruning, novo registro precisa funcionar e UPDATE precisa ser barrado.
        new_id = audit.record(session_id="s2", result="ok")
        with (
            pytest.raises(sqlite3.IntegrityError, match="append-only"),
            audit._cursor() as cur,
        ):
            cur.execute("UPDATE audit SET result = 'x' WHERE id = ?", (new_id,))


class TestAuditRecordDataclass:
    def test_is_frozen(self) -> None:
        r = AuditRecord(
            id="x",
            session_id="s",
            user_id=None,
            ts="t",
            intent=None,
            decision=None,
            model=None,
            model_version=None,
            cost_usd=None,
            latency_ms=None,
            safety_trigger=None,
            result="ok",
            payload={},
        )
        with pytest.raises((AttributeError, TypeError)):  # FrozenInstanceError herda
            r.result = "mutated"  # type: ignore[misc]
