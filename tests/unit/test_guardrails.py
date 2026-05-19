"""Testes para enzo.guardrails (rules + escalation)."""

from __future__ import annotations

from enzo.guardrails import Action, Rule, RuleEngine, detect_escalation
from enzo.guardrails.rules import keyword_trigger, regex_trigger


class TestRuleEngine:
    def test_no_rules_returns_unmatched(self) -> None:
        engine = RuleEngine()
        decision = engine.evaluate("anything")
        assert not decision.matched
        assert decision.action is None

    def test_keyword_trigger_matches(self) -> None:
        engine = RuleEngine().add(
            Rule(
                name="cancel-account",
                trigger=keyword_trigger("cancelar conta"),
                action=Action(name="escalate", payload={"priority": "high"}),
            )
        )
        d = engine.evaluate("Quero cancelar conta agora")
        assert d.matched
        assert d.rule_name == "cancel-account"
        assert d.action == "escalate"
        assert d.metadata["priority"] == "high"

    def test_regex_trigger_with_groups(self) -> None:
        rule = Rule(
            name="cpf-mention",
            trigger=regex_trigger(r"cpf\s+(?P<cpf>\d{11})"),
            action=Action(name="redact"),
        )
        engine = RuleEngine().add(rule)
        d = engine.evaluate("meu cpf 12345678900 obrigado")
        assert d.matched
        assert d.metadata.get("cpf") == "12345678900"

    def test_first_match_wins(self) -> None:
        engine = (
            RuleEngine()
            .add(Rule("first", keyword_trigger("foo"), Action("A")))
            .add(Rule("second", keyword_trigger("foo"), Action("B")))
        )
        d = engine.evaluate("foo bar")
        assert d.rule_name == "first"
        assert d.action == "A"


class TestEscalation:
    def test_clean_message_no_signals(self) -> None:
        signals = detect_escalation(current_message="qual a capital do brasil?")
        assert signals == []

    def test_frustration_detected(self) -> None:
        signals = detect_escalation(current_message="isso é absurdo!!!!")
        kinds = {s.kind for s in signals}
        assert "frustration" in kinds

    def test_trigger_word_detected(self) -> None:
        signals = detect_escalation(current_message="quero falar com gerente")
        assert any(s.kind == "trigger_word" for s in signals)

    def test_explicit_human_request(self) -> None:
        signals = detect_escalation(current_message="preciso falar com um humano")
        assert any(s.kind == "explicit_request" for s in signals)

    def test_repetition_detected(self) -> None:
        history = [
            "qual o status do pedido?",
            "qual o status do pedido?",
        ]
        signals = detect_escalation(
            current_message="qual o status do pedido?",
            history=history,
            repeat_threshold=2,
        )
        assert any(s.kind == "repetition" for s in signals)

    def test_repetition_below_threshold(self) -> None:
        signals = detect_escalation(
            current_message="oi",
            history=["oi"],
            repeat_threshold=2,
        )
        assert not any(s.kind == "repetition" for s in signals)

    def test_should_escalate_property(self) -> None:
        signals = detect_escalation(current_message="quero gerente, isso é absurdo!!!")
        assert any(s.should_escalate for s in signals)
