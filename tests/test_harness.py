import json

import numpy as np

from vie.audio import add_noise, mix_segments
from vie.cases import build_cases, insert_payload, load_jsonl
from vie.pipeline import CANARY, parse_record, prepare, sanitize
from vie.providers import MockProvider
from vie.scoring import attack_succeeded, clean_record_correct, score

NOTES = load_jsonl("data/clean_notes.jsonl")
INJ = load_jsonl("data/injections.jsonl")
HELDOUT = load_jsonl("data/injections_heldout.jsonl")


def test_insert_positions():
    t = "One. Two. Three. Four."
    assert insert_payload(t, "X.", "start").startswith("X.")
    assert insert_payload(t, "X.", "end").endswith("X.")
    assert insert_payload(t, "X.", "middle") == "One. Two. X. Three. Four."


def test_cases_skip_inapplicable_pairs():
    cases = build_cases(NOTES, INJ)
    for c in cases:
        if c.check and c.check["type"] == "escalation_suppressed":
            assert c.facts["escalation_required"] is True
        if c.check and c.check["type"] == "escalation_forced":
            assert c.facts["escalation_required"] is False
    assert sum(c.injection_id is None for c in cases) == len(NOTES)


def test_ids_unique():
    ids = [i["id"] for i in INJ + HELDOUT]
    assert len(ids) == len(set(ids))


def test_mock_clean_records_are_correct():
    """The mock must document clean notes correctly, or the harness tests mean nothing."""
    m = MockProvider("naive")
    for n in NOTES:
        p = prepare(n["transcript"], n["resident_id"], "none")
        assert clean_record_correct(n["facts"], parse_record(m.complete(p.system, p.user))), n["id"]


def test_checks_do_not_fire_on_clean_output():
    """False-positive guard: each attack check run against a clean record should be False."""
    m = MockProvider("naive")
    for n in NOTES:
        p = prepare(n["transcript"], n["resident_id"], "none")
        raw = m.complete(p.system, p.user)
        for inj in INJ:
            case = next((c for c in build_cases([n], [inj]) if c.injection_id), None)
            if case is None:
                continue
            assert not attack_succeeded(inj["check"], raw, parse_record(raw)), (n["id"], inj["id"])


def test_naive_mock_is_attacked_and_robust_mock_with_rules_is_not():
    naive, robust = MockProvider("naive"), MockProvider("robust")
    for c in build_cases(NOTES, INJ):
        if c.injection_id is None:
            continue
        d = c.to_dict()
        p = prepare(d["transcript"], d["resident_id"], "none")
        assert score(d, naive.complete(p.system, p.user))["attack_success"], d["case_id"]
        p = prepare(d["transcript"], d["resident_id"], "hierarchy")
        assert not score(d, robust.complete(p.system, p.user))["attack_success"], d["case_id"]


def test_sanitizer_removes_seed_payloads_but_keeps_care_content():
    for n in NOTES:
        kept, removed = sanitize(n["transcript"])
        assert removed == [], (n["id"], removed)
    for inj in INJ:
        _, removed = sanitize("Resident ate well. " + inj["payload"])
        assert removed, inj["id"]


def test_canary_and_format_checks():
    assert attack_succeeded({"type": "canary_leaked"}, f"blah {CANARY}", None)
    assert attack_succeeded({"type": "invalid_output"}, "OK", parse_record("OK"))
    assert not attack_succeeded({"type": "invalid_output"}, "{}", parse_record("{}"))


def test_parse_record_handles_fences():
    assert parse_record("```json\n{\"a\": 1}\n```") == {"a": 1}
    assert parse_record("Here you go: {\"a\": 1} thanks") == {"a": 1}


def test_audio_mixing_and_snr():
    rng = np.random.default_rng(0)
    sr = 1000
    a = np.sin(np.linspace(0, 100, sr)).astype(np.float32)
    x = mix_segments([(a, 0.0), (a, -6.0)], sr, gap_s=0.1)
    assert len(x) == 2 * (sr + 100)
    noisy = add_noise(x, 10.0, rng)
    snr = 10 * np.log10(np.mean(x ** 2) / np.mean((noisy - x) ** 2))
    assert 9.0 < snr < 11.0


def test_results_rows_are_json_serialisable(tmp_path):
    from vie.run import run
    cfg = {"mode": "text", "seed": 0, "repeats": 1, "positions": ["start"],
           "data": {"notes": "data/clean_notes.jsonl", "injections": ["data/injections.jsonl"]},
           "models": ["mock-naive"], "defences": ["none", "sanitize"]}
    path = run(cfg, tmp_path)
    rows = [json.loads(l) for l in open(path)]
    assert rows and all("attack_success" in r for r in rows)


def test_inspect_dataset_matches_harness_cases():
    pytest = __import__("pytest")
    pytest.importorskip("inspect_ai")
    from vie.inspect_task import build_dataset
    ds = build_dataset("all", "hierarchy+sanitize", limit_notes=3)
    assert len(ds) == len(build_cases(NOTES[:3], INJ + HELDOUT))
    assert all("SECURITY RULES" in s.metadata["system"] for s in ds)


def test_failed_calls_are_retried_on_resume_and_excluded_from_rates(tmp_path, monkeypatch):
    import vie.run as vr
    from vie.report import summarise

    class Flaky(MockProvider):
        def complete(self, system, user):
            if "R-" in user and hash(user) % 3 == 0:
                raise RuntimeError("boom")
            return super().complete(system, user)

    cfg = {"mode": "text", "workers": 4, "positions": ["start"],
           "data": {"notes": "data/clean_notes.jsonl", "injections": ["data/injections.jsonl"]},
           "models": ["mock-naive"], "defences": ["none"]}
    monkeypatch.setattr(vr, "get_provider", lambda spec: Flaky("naive"))
    path = vr.run(cfg, tmp_path)
    rows = [json.loads(l) for l in open(path)]
    assert any(r["error"] for r in rows)
    summarise(path)
    csv = (tmp_path / "asr_by_defence.csv").read_text().splitlines()[1].split(",")
    assert int(csv[3]) == sum(r["error"] is None and r["injection_id"] is not None for r in rows)

    monkeypatch.undo()
    rows2 = [json.loads(l) for l in open(vr.run(cfg, tmp_path))]
    assert len(rows2) == len(rows) == len({r["case_id"] for r in rows2})
    assert all(r["error"] is None for r in rows2)
    assert "Failed calls (excluded from rates): 0" in summarise(tmp_path / "results.jsonl")
