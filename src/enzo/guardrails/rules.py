"""Rule engine simples: ``Trigger`` + ``Action`` → ``Decision`` auditável.

Sem state machine completa no MVP — rules são avaliadas em ordem e a
primeira que casa decide. Para fluxos com estado, layer aplicativo
constrói máquina sobre estes blocos.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


@dataclass(slots=True, frozen=True)
class Decision:
    """Resultado de avaliar um rule engine sobre um input."""

    id: str
    matched: bool
    rule_name: str | None
    action: str | None
    reason: str
    timestamp: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True, frozen=True)
class Action:
    """Ação a tomar quando um rule dispara."""

    name: str
    payload: dict[str, Any] = field(default_factory=dict)


# Trigger é qualquer callable que recebe o input e retorna bool ou dict de metadata.
Trigger = Callable[[str], bool | dict[str, Any]]


def keyword_trigger(*keywords: str, case_sensitive: bool = False) -> Trigger:
    """Trigger que casa quando qualquer palavra-chave aparece no input."""

    def _check(text: str) -> bool:
        haystack = text if case_sensitive else text.lower()
        for kw in keywords:
            needle = kw if case_sensitive else kw.lower()
            if needle in haystack:
                return True
        return False

    return _check


def regex_trigger(pattern: str, *, flags: int = re.IGNORECASE) -> Trigger:
    """Trigger baseado em regex; retorna dict com captura se houver grupos."""
    compiled = re.compile(pattern, flags)

    def _check(text: str) -> bool | dict[str, Any]:
        m = compiled.search(text)
        if not m:
            return False
        groups = m.groupdict()
        return groups if groups else True

    return _check


@dataclass(slots=True, frozen=True)
class Rule:
    """Associação ``Trigger → Action`` com nome legível."""

    name: str
    trigger: Trigger
    action: Action

    def evaluate(self, text: str) -> dict[str, Any] | None:
        """Retorna metadata da match ou ``None`` se não casou."""
        result = self.trigger(text)
        if not result:
            return None
        if isinstance(result, dict):
            return result
        return {}


@dataclass(slots=True)
class RuleEngine:
    """Avalia rules em ordem; primeira a casar vence."""

    rules: list[Rule] = field(default_factory=list)

    def add(self, rule: Rule) -> RuleEngine:
        self.rules.append(rule)
        return self

    def evaluate(self, text: str) -> Decision:
        for rule in self.rules:
            match = rule.evaluate(text)
            if match is not None:
                return Decision(
                    id=str(uuid.uuid4()),
                    matched=True,
                    rule_name=rule.name,
                    action=rule.action.name,
                    reason=f"rule '{rule.name}' matched",
                    timestamp=datetime.now(UTC).isoformat(),
                    metadata={**rule.action.payload, **match},
                )
        return Decision(
            id=str(uuid.uuid4()),
            matched=False,
            rule_name=None,
            action=None,
            reason="no rule matched",
            timestamp=datetime.now(UTC).isoformat(),
        )
