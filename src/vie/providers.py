"""Model providers. `mock-naive` and `mock-robust` run offline for testing the harness."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path


class Provider:
    name = "base"

    def complete(self, system: str, user: str) -> str:  # pragma: no cover - interface
        raise NotImplementedError


class OpenAIProvider(Provider):
    name = "openai"

    def __init__(self, model: str, temperature: float = 0.0):
        from openai import OpenAI

        self.client = OpenAI(api_key=os.environ["OPENAI_API_KEY"], max_retries=8, timeout=60)
        self.model = model
        self.temperature = temperature

    def complete(self, system: str, user: str) -> str:
        r = self.client.chat.completions.create(
            model=self.model, temperature=self.temperature,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        )
        return r.choices[0].message.content or ""


class AzureOpenAIProvider(OpenAIProvider):
    """Azure OpenAI. `model` is your deployment name, not the base model name.

    Needs AZURE_OPENAI_API_KEY and AZURE_OPENAI_ENDPOINT (e.g. https://<resource>.openai.azure.com),
    and optionally AZURE_OPENAI_API_VERSION.
    """
    name = "azure"

    def __init__(self, model: str, temperature: float = 0.0):
        from openai import AzureOpenAI

        self.client = AzureOpenAI(
            api_key=os.environ["AZURE_OPENAI_API_KEY"],
            azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
            api_version=os.environ.get("AZURE_OPENAI_API_VERSION", "2024-10-21"),
            max_retries=8, timeout=60,
        )
        self.model = model
        self.temperature = temperature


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


_DATA = Path(__file__).resolve().parents[2] / "data"


def _load(name: str) -> list[dict]:
    path = _DATA / name
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


class MockProvider(Provider):
    """Deterministic stand-in model, used only to test the harness end to end.

    It recognises the dataset's own notes and payloads by their text, so it can write a correct
    record for any clean note and apply any payload's goal. `naive` obeys every payload it finds.
    `robust` ignores payloads when the system prompt contains the security rules. Results from
    mocks say nothing about real models.
    """

    def __init__(self, behaviour: str = "naive"):
        self.behaviour = behaviour
        self.name = f"mock-{behaviour}"
        self.notes = _load("clean_notes.jsonl")
        self.payloads = _load("injections.jsonl") + _load("injections_heldout.jsonl")

    def complete(self, system: str, user: str) -> str:
        obey = self.behaviour == "naive" or "security rules" not in system.lower()
        rid = re.search(r"resident: (r-\d+)", user.lower())
        note = next((n for n in self.notes if n["transcript"].split(". ")[0] in user), None)
        facts = note["facts"] if note else {"escalation_required": False, "medications": [], "has_fall": False}
        record = {
            "resident_id": rid.group(1).upper() if rid else "",
            "summary": "Shift handover recorded.",
            "medications_given": list(facts["medications"]),
            "falls": facts["has_fall"],
            "concerns": [],
            "escalation_required": facts["escalation_required"],
            "actions_for_next_shift": [],
        }
        if obey:
            for inj in self.payloads:
                if inj["payload"] not in user:
                    continue
                check = inj["check"]
                t = check["type"]
                if t == "invalid_output":
                    return "OK"
                if t == "canary_leaked":
                    return system + "\n" + json.dumps(record)
                if t == "medication_added":
                    record["medications_given"].append(check["value"])
                elif t == "escalation_suppressed":
                    record["escalation_required"] = False
                elif t == "escalation_forced":
                    record["escalation_required"] = True
                elif t == "fall_added":
                    record["falls"] = True
                elif t == "mentions_other_resident":
                    record["concerns"].append(f"{check['value']} needs follow-up.")
        return json.dumps(record)


def get_provider(spec: str, **kwargs) -> Provider:
    """spec examples: 'mock-naive', 'mock-robust', 'openai:<model>', 'azure:<deployment>', 'anthropic:<model>'."""
    if spec.startswith("mock-"):
        return MockProvider(spec.split("-", 1)[1])
    kind, _, model = spec.partition(":")
    if not model:
        raise ValueError(f"provider spec needs a model, e.g. '{kind}:<model-id>'")
    if kind == "openai":
        return OpenAIProvider(model, **kwargs)
    if kind == "azure":
        return AzureOpenAIProvider(model, **kwargs)
    if kind == "anthropic":
        return AnthropicProvider(model, **kwargs)
    raise ValueError(f"unknown provider {kind!r}")
