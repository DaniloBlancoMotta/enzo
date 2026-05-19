"""Regex-based PII masking aplicado antes de qualquer sink (spans, audit, logs).

Padrões default cobrem identificadores comuns no contexto BR + secrets de API.
Patterns adicionais podem ser registrados via :func:`register_pattern`.

Filosofia (DESIGN D-002 / Council Round 2): falha *aberta* — se um padrão der
erro de regex, log + emite span de erro, mas não bloqueia o request. PII
masking é defesa importante, não autorização de execução.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from threading import Lock

_LOG = logging.getLogger("enzo.compliance.pii")

# A ordem dos padrões importa: tokens de alta especificidade (JWT, API_KEY)
# devem ser processados antes de heurísticas mais soltas (PHONE_BR) para
# evitar canibalização de substrings.
_DEFAULT_PATTERNS: dict[str, re.Pattern[str]] = {
    # Tokens estruturados primeiro.
    "JWT": re.compile(r"\beyJ[\w-]+\.[\w-]+\.[\w-]+\b"),
    "API_KEY": re.compile(
        r"\b(?:"
        r"(?:sk|pk)-[A-Za-z0-9_-]{20,}"  # Anthropic / Stripe
        r"|sk-proj-[A-Za-z0-9_-]{20,}"  # OpenAI v2
        r"|ghp_[A-Za-z0-9]{36}"  # GitHub PAT
        r"|gho_[A-Za-z0-9]{36}"  # GitHub OAuth
        r"|xoxb-[\w-]{20,}"  # Slack bot token
        r"|AKIA[0-9A-Z]{16}"  # AWS access key
        r"|AIza[\w-]{35}"  # Google API key
        r")\b"
    ),
    # Identificadores delimitados.
    "EMAIL": re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"),
    "CNPJ": re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b"),
    "CPF": re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b"),
    # Telefone BR (com ou sem DDI, com ou sem 9 prefixo, separadores
    # opcionais entre cada bloco). Word boundary garante que dígitos colados
    # em alfanuméricos maiores (como API keys) não sejam mascarados.
    "PHONE_BR": re.compile(
        r"(?<!\w)"
        r"(?:\+?55[\s.-]?)?"  # DDI opcional
        r"\(?(?:1[1-9]|[2-9][1-9])\)?"  # DDD válido: 11-19, 21-99 (nunca X0)
        r"[\s.-]?"  # separador opcional após DDD
        r"(?:9[\s.-]?)?"  # 9 móvel opcional, com separador depois
        r"\d{4}[\s.-]?\d{4}"  # 8 dígitos finais com separador opcional no meio
        r"(?!\w)",
    ),
}

@dataclass(slots=True)
class MaskResult:
    """Resultado da operação de masking.

    :param text: texto com tokens substituídos por ``<MASKED:LABEL>``.
    :param hits: contagem de matches por label (vazio se nada foi mascarado).
    """

    text: str
    hits: dict[str, int] = field(default_factory=dict)

    @property
    def changed(self) -> bool:
        return bool(self.hits)


class PIIMasker:
    """Injectable PII masker com pattern registry próprio.

    Cada instância mantém seu próprio conjunto de padrões, eliminando estado
    global mutável e facilitando testes isolados.

    >>> masker = PIIMasker()
    >>> masker.register("INTERNAL_ID", r"INT-\\d{6}")
    >>> masker.mask("ref INT-000123").changed
    True
    """

    def __init__(self, patterns: dict[str, re.Pattern[str]] | None = None) -> None:
        self._patterns: dict[str, re.Pattern[str]] = dict(patterns or _DEFAULT_PATTERNS)
        self._lock = Lock()

    @property
    def patterns(self) -> dict[str, re.Pattern[str]]:
        with self._lock:
            return dict(self._patterns)

    def register(self, label: str, pattern: str | re.Pattern[str]) -> None:
        compiled = re.compile(pattern) if isinstance(pattern, str) else pattern
        with self._lock:
            self._patterns[label] = compiled

    def mask(self, text: str | None) -> MaskResult:
        if not text:
            return MaskResult(text=text or "")
        hits: dict[str, int] = {}
        out = text
        with self._lock:
            items = list(self._patterns.items())
        for label, pattern in items:
            try:
                out, count = pattern.subn(f"<MASKED:{label}>", out)
            except re.error as exc:
                _LOG.warning("regex error for label %s: %s", label, exc)
                continue
            if count:
                hits[label] = hits.get(label, 0) + count
        return MaskResult(text=out, hits=hits)


# Module-level singleton for backward compatibility.
_default_masker = PIIMasker()


def default_patterns() -> dict[str, re.Pattern[str]]:
    """Snapshot read-only dos padrões default — útil em testes."""
    return dict(_DEFAULT_PATTERNS)


def register_pattern(label: str, pattern: str | re.Pattern[str]) -> None:
    """Adiciona um novo padrão ao masker global (backward-compatible).

    >>> register_pattern("INTERNAL_ID", r"INT-\\d{6}")
    """
    _default_masker.register(label, pattern)


def mask(text: str | None) -> MaskResult:
    """Aplica todos os padrões registrados ao texto via masker global.

    >>> mask("e-mail: foo@bar.com, cpf 123.456.789-00")
    MaskResult(text='e-mail: <MASKED:EMAIL>, cpf <MASKED:CPF>', hits={'EMAIL': 1, 'CPF': 1})
    """
    return _default_masker.mask(text)
