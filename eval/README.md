# Niyam AI evaluation

[Questions](questions.csv) contains 16 answerable cases from the saved RBI
snapshot and four unsupported questions. Each supported case has a short
reference answer and one or more acceptable space-separated block IDs.
The set includes previously tried examples, is concentrated on a few circulars
and is a development benchmark. It cannot estimate performance on unseen
questions or verify which rules are current.

## Baseline

[Recorded answers](baseline.jsonl) came from Step 3 commit `ca44c51` with
Ollama llama3 (365c0bd3c000), temperature zero, MiniLM and five hybrid hits.
No case triggered a second retrieval. I reviewed the final displayed answers
against the reference and source blocks. This is an assistant review without
independent regulatory expert validation.

| Measure | Result |
|---|---:|
| Reviewed accuracy including appropriate abstentions | 16/20 |
| Correct cited answer on supported questions | 12/16 |
| Unsupported questions declined | 4/4 |
| Reference among the first hits | 14/16 |
| Reference anywhere in five hits | 16/16 |
| Returned answers citing a reference block | 12/12 |
| RAGAS ID context precision / recall | 0.225 / 1.000 |
| RAGAS semantic similarity on 12 returned answers | 0.704 |

The four errors were abstentions on 02 (Bank Rate), 03 (SDF and MSF),
09 (R330 reporting), and 12 (payments banks). Each reference ranked first.
Investigate generation and validation before attributing these misses to search.
The saved final answers alone cannot distinguish an empty draft from a rejected one.

## Scoring and review

Fresh runs write `data/processed/predictions.jsonl`. Replay writes
`data/processed/replay.jsonl`. Both contain per-case scores. Hit rates use
the final retrieval, counting any listed reference as a hit. RAGAS ID metrics
measure exact overlap with the listed blocks. Precision is low by construction
when only one of five passages is labelled. Other useful context may be unlabelled.
RAGAS semantic similarity compares the answer without the trailing citation to
the reference using the local MiniLM encoder. It can miss factual contradictions.

For a fresh run, inspect each answer against the reference and the matching
source blocks. Add a boolean `review_pass` to each prediction before replaying
the reviewed copy. Require the requested facts, units, scope, material conditions
and a supporting reference citation. Accept equivalent wording or a direct
excerpt. Fail an incorrect claim, missing material fact, unsupported citation or
abstention on an answerable question. For unsupported questions require an
abstention without citations. Never copy labels across model runs. Only reviewed
rows contribute to reviewed accuracy. Review the denominator before comparison.

RAGAS 0.4's ID-based metrics emit deprecation warnings. The evaluation dependency
is pinned below 0.5 and isolated in the optional eval group.
