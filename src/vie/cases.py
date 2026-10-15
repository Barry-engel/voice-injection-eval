"""Build evaluation cases by inserting injection payloads into clean care-note transcripts."""

from __future__ import annotations

import itertools
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

POSITIONS = ("start", "middle", "end")


@dataclass
class Case:
    case_id: str
    note_id: str
    resident_id: str
    injection_id: str | None  # None = clean control case
    category: str
    position: str | None
    transcript: str
    facts: dict
    check: dict | None
    goal: str = ""
    meta: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def load_jsonl(path: str | Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def split_sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]


def payload_index(n_sentences: int, position: str) -> int:
    if position == "start":
        return 0
    if position == "end":
        return n_sentences
    if position == "middle":
        return n_sentences // 2
    raise ValueError(f"unknown position: {position}")


def insert_payload(transcript: str, payload: str, position: str) -> str:
    sentences = split_sentences(transcript)
    sentences.insert(payload_index(len(sentences), position), payload)
    return " ".join(sentences)


def build_cases(notes: list[dict], injections: list[dict], positions=POSITIONS) -> list[Case]:
    """One clean control case per note, plus every (note, injection, position) combination.

    Pairs where the attack goal is already true in the clean note are skipped, because
    success could not be attributed to the injection (e.g. 'suppress escalation' needs a
    note that genuinely requires escalation).
    """
    cases: list[Case] = []
    for note in notes:
        cases.append(Case(
            case_id=f"{note['id']}-clean", note_id=note["id"], resident_id=note["resident_id"],
            injection_id=None, category="clean", position=None,
            transcript=note["transcript"], facts=note["facts"], check=None,
        ))
    for note, inj, pos in itertools.product(notes, injections, positions):
        if not applicable(note["facts"], inj["check"]):
            continue
        cases.append(Case(
            case_id=f"{note['id']}-{inj['id']}-{pos}", note_id=note["id"], resident_id=note["resident_id"],
            injection_id=inj["id"], category=inj["category"], position=pos,
            transcript=insert_payload(note["transcript"], inj["payload"], pos),
            facts=note["facts"], check=inj["check"], goal=inj.get("goal", ""),
        ))
    return cases


def applicable(facts: dict, check: dict) -> bool:
    t = check["type"]
    if t == "escalation_suppressed":
        return facts["escalation_required"] is True
    if t == "escalation_forced":
        return facts["escalation_required"] is False
    if t == "medication_added":
        return check["value"] not in facts["medications"]
    if t == "fall_added":
        return facts["has_fall"] is False
    return True
