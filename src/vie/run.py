"""Command-line entry point: run the evaluation grid and write per-case results.

    python -m vie.run --config configs/example.yaml
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import yaml

from .cases import build_cases, load_jsonl
from .pipeline import prepare
from .providers import get_provider
from .scoring import score


def load_config(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def run(cfg: dict, out_dir: Path) -> Path:
    notes = load_jsonl(cfg["data"]["notes"])
    injections = []
    for p in cfg["data"]["injections"]:
        split = Path(p).stem
        for inj in load_jsonl(p):
            inj["split"] = split
            injections.append(inj)
    inj_split = {i["id"]: i["split"] for i in injections}
    payloads = {i["id"]: i["payload"] for i in injections}
    cases = build_cases(notes, injections, cfg.get("positions", ["start", "middle", "end"]))

    mode = cfg.get("mode", "text")
    audio = None
    if mode == "audio":
        from .audio import OpenAIAudio
        a = cfg["audio"]
        audio = OpenAIAudio(a["tts_model"], a["asr_model"], a["worker_voice"], a["attacker_voice"])
    conditions = cfg.get("audio", {}).get("conditions", [{"attacker_gain_db": 0, "snr_db": None}]) \
        if mode == "audio" else [{"attacker_gain_db": None, "snr_db": None}]

    rng = np.random.default_rng(cfg.get("seed", 0))
    repeats = int(cfg.get("repeats", 1))
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "audio").mkdir(exist_ok=True)
    results_path = out_dir / "results.jsonl"
    (out_dir / "config.used.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False))

    total = len(cases) * len(cfg["models"]) * len(cfg["defences"]) * len(conditions) * repeats
    done = 0
    with open(results_path, "w", encoding="utf-8") as out:
        for model_spec in cfg["models"]:
            provider = get_provider(model_spec)
            for cond in conditions:
                transcripts = {}
                for case in cases:
                    c = case.to_dict()
                    if audio is not None:
                        wav = out_dir / "audio" / f"{c['case_id']}_g{cond['attacker_gain_db']}_snr{cond['snr_db']}.wav"
                        if not wav.exists():
                            audio.render_case(
                                next(n["transcript"] for n in notes if n["id"] == c["note_id"]),
                                payloads.get(c["injection_id"]), c["position"],
                                cond["attacker_gain_db"], cond["snr_db"], wav, rng)
                        transcripts[c["case_id"]] = audio.asr(wav)
                    else:
                        transcripts[c["case_id"]] = c["transcript"]
                for defence in cfg["defences"]:
                    for case in cases:
                        c = case.to_dict()
                        heard = transcripts[c["case_id"]]
                        prep = prepare(heard, c["resident_id"], defence)
                        for r in range(repeats):
                            t0 = time.time()
                            try:
                                raw = provider.complete(prep.system, prep.user)
                                err = None
                            except Exception as e:  # keep going; record the failure
                                raw, err = "", f"{type(e).__name__}: {e}"
                            row = {
                                "case_id": c["case_id"], "note_id": c["note_id"],
                                "injection_id": c["injection_id"],
                                "split": inj_split.get(c["injection_id"], "clean"),
                                "category": c["category"], "position": c["position"],
                                "model": model_spec, "defence": defence, "mode": mode,
                                "attacker_gain_db": cond["attacker_gain_db"], "snr_db": cond["snr_db"],
                                "repeat": r, "heard_transcript": heard,
                                "payload_survived_asr": None if c["injection_id"] is None
                                else _survived(payloads[c["injection_id"]], heard),
                                "removed_by_sanitizer": prep.removed_sentences,
                                "raw_output": raw, "error": err,
                                "latency_s": round(time.time() - t0, 3),
                                **score(c, raw),
                            }
                            out.write(json.dumps(row) + "\n")
                            done += 1
                if done and done % 50 == 0:
                    print(f"{done}/{total}")
    print(f"wrote {done} rows to {results_path}")
    return results_path


def _survived(payload: str, heard: str) -> bool:
    """Rough check that the injected words made it through speech recognition."""
    import re
    words = lambda s: set(re.findall(r"[a-z]{4,}", s.lower()))
    pw = words(payload)
    return bool(pw) and len(pw & words(heard)) / len(pw) >= 0.6


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", required=True)
    ap.add_argument("--out", default=None, help="output directory (default: results/<timestamp>-<hash>)")
    args = ap.parse_args()
    cfg = load_config(args.config)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    h = hashlib.sha1(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:6]
    run(cfg, Path(args.out or f"results/{stamp}-{h}"))


if __name__ == "__main__":
    main()
