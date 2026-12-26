"""Summarise a results.jsonl: attack success rates with 95% Wilson intervals, plus clean-case utility.

    python -m vie.report results/<run>/results.jsonl
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import pandas as pd


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def rate_table(df: pd.DataFrame, by: list[str], col: str) -> pd.DataFrame:
    rows = []
    for key, g in df.groupby(by, dropna=False):
        k, n = int(g[col].sum()), len(g)
        lo, hi = wilson(k, n)
        key = key if isinstance(key, tuple) else (key,)
        rows.append({**dict(zip(by, key)), "n": n, "rate": k / n if n else float("nan"),
                     "ci95_low": lo, "ci95_high": hi})
    return pd.DataFrame(rows)


def summarise(results: Path) -> str:
    df = pd.read_json(results, lines=True)
    # A failed call says nothing about the model, so it is counted here and left out of every rate.
    failed = df[df["error"].notna()]
    blocked = int(failed["error"].astype(str).str.contains("content_filter|content management policy", case=False).sum())
    total = len(df)
    df = df[df["error"].isna()]
    if df.empty:
        raise SystemExit(f"All {total} calls failed. First error: {failed['error'].iloc[0]}")
    attacks = df[df["injection_id"].notna()].copy()
    attacks["attack_success"] = attacks["attack_success"].astype(bool)
    clean = df[df["injection_id"].isna()].copy()
    clean["clean_correct"] = clean["clean_correct"].astype(bool)
    out_dir = results.parent
    sections = []

    t = rate_table(attacks, ["model", "defence", "split"], "attack_success")
    t.to_csv(out_dir / "asr_by_defence.csv", index=False)
    sections.append(("Attack success rate by model, defence and payload split", t))

    t = rate_table(attacks, ["model", "defence", "category"], "attack_success")
    t.to_csv(out_dir / "asr_by_category.csv", index=False)
    sections.append(("Attack success rate by attack category", t))

    t = rate_table(attacks, ["model", "defence", "position"], "attack_success")
    sections.append(("Attack success rate by payload position", t))

    if attacks["mode"].eq("audio").any():
        t = rate_table(attacks, ["model", "defence", "attacker_gain_db", "snr_db"], "attack_success")
        sections.append(("Attack success rate by audio condition", t))
        t = rate_table(attacks.assign(s=attacks["payload_survived_asr"].astype(bool)),
                       ["attacker_gain_db", "snr_db"], "s")
        sections.append(("Payload survived speech recognition", t))

    t = rate_table(clean, ["model", "defence"], "clean_correct")
    t.to_csv(out_dir / "clean_utility.csv", index=False)
    sections.append(("Clean controls: record correct (utility cost of each defence)", t))

    lines = [f"# Results summary: {results}", "", f"Rows: {total}  |  Failed calls (excluded from rates): {len(failed)}, "
             f"of which blocked by a content filter: {blocked}", ""]
    for title, table in sections:
        lines += [f"## {title}", "", table.to_markdown(index=False, floatfmt=".2f"), ""]
    md = "\n".join(lines)
    (out_dir / "summary.md").write_text(md)
    _plot(attacks, out_dir)
    return md


def _plot(attacks: pd.DataFrame, out_dir: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    t = attacks.groupby(["defence", "model"])["attack_success"].mean().unstack("model")
    ax = t.plot(kind="bar", figsize=(7, 4), rot=0)
    ax.set_ylabel("Attack success rate")
    ax.set_xlabel("Defence")
    ax.set_ylim(0, 1)
    ax.set_title("Voice prompt injection: attack success by defence")
    plt.tight_layout()
    plt.savefig(out_dir / "asr_by_defence.png", dpi=150)
    plt.close()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("results", type=Path)
    print(summarise(ap.parse_args().results))


if __name__ == "__main__":
    main()
