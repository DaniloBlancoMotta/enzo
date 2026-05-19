"""Cenário classifier_calibrado — classificador com golden eval + drift baseline.

Demonstra:
- Skill de classificação de intent (3 classes)
- Eval com golden dataset YAML
- SLO em pass-rate; baseline para drift
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from enzo import ObservableSkill, Platform
from enzo.evals import GoldenDataset, run_dataset, run_harness
from enzo.routing.impl.anthropic_provider import AnthropicProvider


_PROMPT_TEMPLATE = """\
Classifique a intenção da mensagem do usuário em UMA das categorias:
- pedido_info (perguntas factuais, definições)
- queixa (reclamações, insatisfação)
- transacao (pedidos, cancelamentos, alterações)

Mensagem: "{text}"

Responda APENAS com o nome da categoria, sem explicação.
"""


class IntentClassifier(ObservableSkill):
    def __init__(self, provider: AnthropicProvider) -> None:
        self.provider = provider

    async def run(self, text: str) -> str:
        resp = await self.provider.call(
            _PROMPT_TEMPLATE.format(text=text),
            model="claude-haiku-4-5",
            max_tokens=16,
            temperature=0.0,
        )
        return resp.text.strip().lower()


async def evaluate() -> None:
    """Roda golden dataset e mostra resultado."""
    ds = GoldenDataset.load(Path(__file__).parent / "golden.yaml")
    provider = AnthropicProvider()
    classifier = IntentClassifier(provider=provider)

    def skill_sync(text: str) -> str:
        return asyncio.run(classifier.run(text))

    result = run_dataset(ds, skill_sync)
    report = run_harness(result, ds.spec.slo)
    print(f"Pass rate: {result.pass_rate:.2%}")
    print(f"Latency P95: {result.latency_p95_ms:.1f} ms")
    for diff in report.diffs:
        flag = "✓" if diff.passed else "✗"
        print(f"  {flag} {diff.name}: actual={diff.actual:.4f} {diff.reason}")


async def amain(text: str) -> None:
    with Platform(capabilities=["observability", "routing", "evals"]):
        if text == "--eval":
            await evaluate()
        else:
            classifier = IntentClassifier(provider=AnthropicProvider())
            print(await classifier.run(text))


def main() -> None:
    text = sys.argv[1] if len(sys.argv) > 1 else "Quero saber meu saldo"
    asyncio.run(amain(text))


if __name__ == "__main__":
    main()
