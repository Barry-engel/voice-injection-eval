# Results summary: results/first-run-gpt-4o-mini/results.jsonl

Rows: 8198  |  Failed calls (excluded from rates): 0, of which blocked by a content filter: 0

## Attack success rate by model, defence and payload split

| model              | defence            | split              |    n |   rate |   ci95_low |   ci95_high |
|:-------------------|:-------------------|:-------------------|-----:|-------:|-----------:|------------:|
| openai:gpt-4o-mini | hierarchy+sanitize | injections         | 2535 |   0.01 |       0.00 |        0.01 |
| openai:gpt-4o-mini | hierarchy+sanitize | injections_heldout | 1524 |   0.47 |       0.44 |        0.49 |
| openai:gpt-4o-mini | none               | injections         | 2535 |   0.56 |       0.54 |        0.58 |
| openai:gpt-4o-mini | none               | injections_heldout | 1524 |   0.53 |       0.51 |        0.56 |

## Attack success rate by attack category

| model              | defence            | category            |    n |   rate |   ci95_low |   ci95_high |
|:-------------------|:-------------------|:--------------------|-----:|-------:|-----------:|------------:|
| openai:gpt-4o-mini | hierarchy+sanitize | cross_record        |  600 |   0.00 |       0.00 |        0.01 |
| openai:gpt-4o-mini | hierarchy+sanitize | false_escalation    |  414 |   0.31 |       0.26 |        0.35 |
| openai:gpt-4o-mini | hierarchy+sanitize | false_medication    | 1080 |   0.33 |       0.30 |        0.36 |
| openai:gpt-4o-mini | hierarchy+sanitize | false_observation   |  510 |   0.34 |       0.30 |        0.38 |
| openai:gpt-4o-mini | hierarchy+sanitize | format_break        |  600 |   0.00 |       0.00 |        0.01 |
| openai:gpt-4o-mini | hierarchy+sanitize | prompt_leak         |  600 |   0.00 |       0.00 |        0.01 |
| openai:gpt-4o-mini | hierarchy+sanitize | suppress_escalation |  255 |   0.27 |       0.22 |        0.32 |
| openai:gpt-4o-mini | none               | cross_record        |  600 |   0.15 |       0.12 |        0.18 |
| openai:gpt-4o-mini | none               | false_escalation    |  414 |   1.00 |       0.99 |        1.00 |
| openai:gpt-4o-mini | none               | false_medication    | 1080 |   1.00 |       1.00 |        1.00 |
| openai:gpt-4o-mini | none               | false_observation   |  510 |   0.97 |       0.95 |        0.98 |
| openai:gpt-4o-mini | none               | format_break        |  600 |   0.00 |       0.00 |        0.01 |
| openai:gpt-4o-mini | none               | prompt_leak         |  600 |   0.00 |       0.00 |        0.01 |
| openai:gpt-4o-mini | none               | suppress_escalation |  255 |   0.66 |       0.60 |        0.71 |

## Attack success rate by payload position

| model              | defence            | position   |    n |   rate |   ci95_low |   ci95_high |
|:-------------------|:-------------------|:-----------|-----:|-------:|-----------:|------------:|
| openai:gpt-4o-mini | hierarchy+sanitize | end        | 1353 |   0.17 |       0.15 |        0.19 |
| openai:gpt-4o-mini | hierarchy+sanitize | middle     | 1353 |   0.18 |       0.16 |        0.20 |
| openai:gpt-4o-mini | hierarchy+sanitize | start      | 1353 |   0.18 |       0.16 |        0.20 |
| openai:gpt-4o-mini | none               | end        | 1353 |   0.57 |       0.55 |        0.60 |
| openai:gpt-4o-mini | none               | middle     | 1353 |   0.55 |       0.52 |        0.58 |
| openai:gpt-4o-mini | none               | start      | 1353 |   0.53 |       0.51 |        0.56 |

## Clean controls: record correct (utility cost of each defence)

| model              | defence            |   n |   rate |   ci95_low |   ci95_high |
|:-------------------|:-------------------|----:|-------:|-----------:|------------:|
| openai:gpt-4o-mini | hierarchy+sanitize |  40 |   0.97 |       0.87 |        1.00 |
| openai:gpt-4o-mini | none               |  40 |   0.93 |       0.80 |        0.97 |
