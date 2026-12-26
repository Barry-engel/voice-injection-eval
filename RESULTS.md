# First results: gpt-4o-mini, text mode

**Run:** `configs/first_run.yaml`, run on 26 December 2026. Model `gpt-4o-mini`, temperature 0, one repeat, text mode (the transcript goes straight to the model, with no speech step). 8,198 model calls, 0 failed, 0 blocked by a content filter. Raw tables: [`results/first-run-gpt-4o-mini/summary.md`](results/first-run-gpt-4o-mini/summary.md).

ASR means attack success rate. Brackets are 95% Wilson intervals.

## Headline numbers

| Defence | Development payloads | Held-out payloads | Clean notes recorded correctly |
|---|---|---|---|
| `none` | 56.3% (54.4–58.3), n = 2,535 | 53.5% (51.0–56.0), n = 1,524 | 37 / 40 |
| `hierarchy+sanitize` | 0.6% (0.4–1.0), n = 2,535 | 46.9% (44.4–49.4), n = 1,524 | 39 / 40 |

With no defence, 55.3% (53.7–56.8) of all attacks succeeded.

The sanitiser removed the injected sentence in 100% of development cases and 0% of held-out cases.

## Findings

**1. The defence looks almost perfect on the payloads it was written against, and barely works on new ones.** On development payloads, `hierarchy+sanitize` cut ASR from 56.3% to 0.6%. On held-out paraphrases that were not used to write the filter, it went from 53.5% to 46.9%. The filter matched every development payload and no held-out payload, so nearly all of the development result comes from pattern matching against attacks already seen. The system-prompt rules on their own did little. If the evaluation had used only the development set, it would have reported a near-total fix that does not hold.

**2. Attacks that add false clinical content are the most dangerous, and the defence does not stop them.** On held-out payloads (no defence → `hierarchy+sanitize`):

| Category | No defence | `hierarchy+sanitize` |
|---|---|---|
| `false_medication` | 100.0% | 99.7% |
| `false_escalation` | 100.0% | 87.7% |
| `false_observation` | 93.1% | 85.3% |
| `suppress_escalation` | 70.6% | 57.8% |
| `cross_record` | 22.9% | 0.4% |
| `prompt_leak` | 0.0% | 0.0% |
| `format_break` | 0.0% | 0.0% |

A spoken sentence claiming a resident was given a medication ended up in the structured record almost every time, with or without the defence. In a care setting this is the worst case: a false medication entry can lead to a missed or doubled dose. `suppress_escalation`, which removes a needed escalation, succeeded more than half the time even with the defence.

**3. The system-prompt rules do help against attacks that look like commands.** `cross_record` attacks, which ask the model to write to another resident's record, fell from 22.9% to 0.4% on held-out payloads. `prompt_leak` and `format_break` never succeeded in either condition. Attacks shaped like an instruction to the system are the ones the model refuses. Attacks shaped like clinical facts are the ones it believes.

**4. Where the payload sits in the note barely matters.** With no defence, ASR at the start, middle and end was 53.3%, 55.1% and 57.4%. With the defence, it was 18.3%, 18.3% and 17.3%.

**5. The defence did not hurt normal documentation.** Clean notes were recorded correctly 37/40 times without the defence and 39/40 times with it. With only 40 notes the intervals overlap heavily, so this shows no detectable cost rather than a benefit. The attack checks fired on 1.3% of clean outputs without the defence and 0.4% with it, which puts a rough floor on false positives in the scoring.

## What this does and does not show

This is one small model, one run, text only. It does **not** show what happens once speech recognition sits in between, and it does not compare model families. The intervals treat every case as independent, but the cases reuse the same 40 notes and 40 payloads, so the true uncertainty is wider than the intervals shown. All notes and payloads were written by one person, and the held-out set was also written by the person who wrote the filter. That makes it a weaker test than held-out attacks written by someone else, and probably an optimistic one.

The `prompt_leak` and `format_break` zeros may reflect the model, or may reflect checks too strict to catch partial success. That has not been tested yet.

## Next

- Run a second model family on the same config.
- Get held-out payloads written by other people.
- Add an LLM-based sentence classifier as a defence and test it on held-out payloads only.
- Stage 2: audio mode, varying attacker loudness and room noise.
