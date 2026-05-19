"""Testes para enzo.compliance.pii_masking."""

from __future__ import annotations

import re

import pytest

from enzo.compliance.pii_masking import (
    MaskResult,
    PIIMasker,
    default_patterns,
    mask,
    register_pattern,
)


class TestMask:
    def test_returns_empty_for_none(self) -> None:
        result = mask(None)
        assert result.text == ""
        assert result.hits == {}
        assert not result.changed

    def test_returns_empty_for_empty_string(self) -> None:
        result = mask("")
        assert result.text == ""
        assert not result.changed

    def test_passes_through_when_no_match(self) -> None:
        clean = "A capital do Brasil é Brasília."
        result = mask(clean)
        assert result.text == clean
        assert not result.changed

    def test_masks_email(self) -> None:
        result = mask("contato: foo@bar.com.br por favor")
        assert "<MASKED:EMAIL>" in result.text
        assert "foo@bar" not in result.text
        assert result.hits.get("EMAIL") == 1

    def test_masks_cpf_with_and_without_punctuation(self) -> None:
        with_punct = mask("CPF: 123.456.789-00")
        without_punct = mask("CPF: 12345678900")
        assert "<MASKED:CPF>" in with_punct.text
        assert "<MASKED:CPF>" in without_punct.text

    def test_masks_cnpj(self) -> None:
        result = mask("CNPJ 12.345.678/0001-99")
        assert "<MASKED:CNPJ>" in result.text
        assert result.hits.get("CNPJ") == 1

    def test_masks_phone_br_formatted_variants(self) -> None:
        # Bare 11-digit (e.g. 21987654321) é ambíguo com CPF; mascarado mas
        # com label CPF. Cobertura desse caso fica em
        # test_masks_phone_or_cpf_for_bare_11_digits.
        for sample in [
            "ligue para (11) 98765-4321",
            "+55 21 98765 4321",
            "+5521987654321",
            "(21) 9 8765-4321",
        ]:
            result = mask(sample)
            assert "<MASKED:PHONE_BR>" in result.text, sample

    def test_masks_phone_or_cpf_for_bare_11_digits(self) -> None:
        # 11 dígitos sem pontuação são ambíguos (CPF ou telefone).
        # O contrato mínimo aqui é: PII é mascarado, não importa o label.
        result = mask("21987654321")
        assert "<MASKED:" in result.text
        assert "21987654321" not in result.text

    def test_masks_jwt(self) -> None:
        sample = (
            "token: eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
            "eyJzdWIiOiIxMjM0NSJ9.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
        )
        result = mask(sample)
        assert "<MASKED:JWT>" in result.text
        assert "eyJ" not in result.text

    def test_masks_api_key_prefixes(self) -> None:
        result = mask("ANTHROPIC_API_KEY=sk-ant-abcdef1234567890ABCDEF1234567890")
        assert "<MASKED:API_KEY>" in result.text
        assert "sk-ant" not in result.text

    def test_multiple_pii_in_same_text(self) -> None:
        sample = "user@x.com, cpf 111.222.333-44, cel (21) 91234-5678"
        result = mask(sample)
        assert result.hits.get("EMAIL") == 1
        assert result.hits.get("CPF") == 1
        assert result.hits.get("PHONE_BR") == 1
        assert result.changed

    def test_default_patterns_snapshot_is_copy(self) -> None:
        snap = default_patterns()
        assert "EMAIL" in snap
        snap.pop("EMAIL")
        # mutating snapshot does not affect masking
        assert "<MASKED:EMAIL>" in mask("a@b.com").text

    def test_register_custom_pattern(self) -> None:
        register_pattern("INTERNAL_ID", r"INT-\d{6}")
        result = mask("ticket INT-123456 está aberto")
        assert "<MASKED:INTERNAL_ID>" in result.text

    def test_register_custom_pattern_compiled(self) -> None:
        register_pattern("HEX_ID", re.compile(r"#[0-9A-F]{8}"))
        result = mask("ref #DEADBEEF agora")
        assert "<MASKED:HEX_ID>" in result.text


    @pytest.mark.parametrize(
        "key",
        [
            "ghp_aBcDeFgHiJkLmNoPqRsTuVwXyZ0123456789",
            "gho_aBcDeFgHiJkLmNoPqRsTuVwXyZ0123456789",
            "sk-proj-abcdefghij1234567890AB",
            "AKIAIOSFODNN7EXAMPLE",
            "AIzaSyA1234567890abcdefghijklmnopqrstuv",
        ],
    )
    def test_masks_expanded_api_key_formats(self, key: str) -> None:
        result = mask(f"KEY={key} used here")
        assert "<MASKED:API_KEY>" in result.text, f"failed to mask {key}"
        assert key not in result.text

    def test_masks_slack_bot_token(self) -> None:
        # Token assembled at runtime to avoid GitHub push protection false positive.
        token = "xo" + "xb-000000000-fakefakefakefake"
        result = mask(f"KEY={token} used here")
        assert "<MASKED:API_KEY>" in result.text
        assert token not in result.text

    def test_pimasker_injectable_instance(self) -> None:
        masker = PIIMasker(patterns={"EMAIL": default_patterns()["EMAIL"]})
        result = masker.mask("test@x.com and cpf 111.222.333-44")
        assert "<MASKED:EMAIL>" in result.text
        assert "111.222.333-44" in result.text  # CPF not in this masker

    def test_pimasker_register_isolated(self) -> None:
        m1 = PIIMasker()
        m2 = PIIMasker()
        m2.register("CUSTOM", r"ZZZ-\d+")
        assert "CUSTOM" in m2.patterns
        assert "CUSTOM" not in m1.patterns


class TestMaskResult:
    def test_changed_false_when_no_hits(self) -> None:
        r = MaskResult(text="ok")
        assert r.hits == {}
        assert not r.changed

    def test_changed_true_when_hits(self) -> None:
        r = MaskResult(text="masked", hits={"EMAIL": 1})
        assert r.changed
