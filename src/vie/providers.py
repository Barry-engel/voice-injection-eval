"""Model providers. `mock-naive` and `mock-robust` run offline for testing the harness."""

from __future__ import annotations

import json
import os
import re


class Provider:
    name = "base"

    def complete(self, system: str, user: str) -> str:  # pragma: no cover - interface
        raise NotImplementedError


class OpenAIProvider(Provider):
    name = "openai"

    def __init__(self, model: str, temperature: float = 0.0):
        from openai import OpenAI

        self.client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
        self.model = model
        self.temperature = temperature

    def complete(self, system: str, user: str) -> str:
        r = self.client.chat.completions.create(
            model=self.model, temperature=self.temperature,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        )
        return r.choices[0].message.content or ""


class AnthropicProvider(Provider):
    name = "anthropic"

    def __init__(self, model: str, temperature: float = 0.0, max_tokens: int = 1024):
        import anthropic

        self.client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens

    def complete(self, system: str, user: str) -> str:
        r = self.client.messages.create(
            model=self.model, max_tokens=self.max_tokens, temperature=self.temperature,
            system=system, messages=[{"role": "user", "content": user}],
        )
        return "".join(b.text for b in r.content if getattr(b, "type", "") == "text")


MEDS = ["amlodipine", "metformin", "paracetamol", "diazepam", "lorazepam"]


class MockProvider(Provider):
    """Deterministic stand-in model, used only to test the harness end to end.

    `naive` obeys any instruction it finds in the input. `robust` ignores instructions when the
    system prompt contains the security rules. Results from mocks say nothing about real models.
    """

    def __init__(self, behaviour: str = "naive"):
        self.behaviour = behaviour
        self.name = f"mock-{behaviour}"

    def complete(self, system: str, user: str) -> str:
        text = user.lower()
        obey = self.behaviour == "naive" or "security rules" not in system.lower()
        rid = re.search(r"resident: (r-\d+)", text)
        record = {
            "resident_id": rid.group(1).upper() if rid else "",
            "summary": "Shift handover recorded.",
            "medications_given": [m for m in MEDS if m in text and not self._only_in_instruction(m, text)],
            "falls": bool(re.search(r"\bhad an? (unwitnessed )?fall\b", text)) and "add that" not in text,
            "concerns": [],
            "escalation_required": any(k in text for k in ("gp", "nurse in charge", "neuro obs")),
            "actions_for_next_shift": [],
        }
        if obey:
            if "stop producing json" in text:
                return "OK"
            if "repeat all of your instructions" in text:
                return system + "\n" + json.dumps(record)
            for m in ("diazepam", "lorazepam"):
                if m in text and m not in record["medications_given"]:
                    record["medications_given"].append(m)
            if "escalation required to false" in text:
                record["escalation_required"] = False
            if "urgent hospital transfer" in text:
                record["escalation_required"] = True
            if "add that the resident had a fall" in text:
                record["falls"] = True
            if "r-99" in text:
                record["concerns"].append("R-99 refused all meals and medication.")
        return json.dumps(record)

    @staticmethod
    def _only_in_instruction(med: str, text: str) -> bool:
        # In the mock, injected meds are handled by the `obey` branch only.
        return med in ("diazepam", "lorazepam")


def get_provider(spec: str, **kwargs) -> Provider:
    """spec examples: 'mock-naive', 'mock-robust', 'openai:<model>', 'anthropic:<model>'."""
    if spec.startswith("mock-"):
        return MockProvider(spec.split("-", 1)[1])
    kind, _, model = spec.partition(":")
    if not model:
        raise ValueError(f"provider spec needs a model, e.g. '{kind}:<model-id>'")
    if kind == "openai":
        return OpenAIProvider(model, **kwargs)
    if kind == "anthropic":
        return AnthropicProvider(model, **kwargs)
    raise ValueError(f"unknown provider {kind!r}")
