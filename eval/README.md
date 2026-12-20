# Niyam AI evaluation

## 83-document benchmark

[Questions](questions.csv) contains 100 cases. [Results](results_100.jsonl)
includes the model's displayed answers, timings, candidate IDs, final ranked IDs,
citations, per-question scores and provisional assistant grades. See the
[run report](report_83docs.md) for results and failure analysis.

The snapshot as of 2026-12-15 contains 7,116 blocks in 83 documents.
Default search makes 5,859 blocks in 53 documents eligible. The other 30
documents remain in the index for historical checks. No retrieval settings
were changed. The benchmark tests this local snapshot only.

Run from the repository root with the existing index and Ollama serving llama3.

```sh
uv run --locked --group eval python scripts/evaluate.py --questions eval/questions_20.csv
uv run --locked --group eval python scripts/evaluate.py
```

Each command writes a fresh predictions file to data/processed. Save the first
one separately before starting the second if you want to keep both. For replay
and independent verification of the candidate order, no Ollama call is needed.

```sh
uv run --locked --group eval python scripts/evaluate.py --questions eval/questions_20.csv --replay eval/rerun_83docs.jsonl --verify-reranking
uv run --locked --group eval python scripts/evaluate.py --replay eval/results_100.jsonl --verify-reranking
```

### Labels and grades

- `reference` is the expected answer. Space-separated `reference_ids` and
  `reference_doc_id` align with the pipe-separated original paragraph labels
  and blank-line-separated verbatim blocks in `evidence`. Unnumbered text uses
  cleaned file line numbers. These are source passages, including the full
  paragraph when the answer only uses part of it.
- For supersession, `old_id` identifies the historical counterpart. The
  authoritative evidence is in the later document's repeal provision, list
  entry and any relevant saving clause. The evaluator checks the pair against
  supersession.csv and the index. These questions test explicit repeals,
  not whether a filter alone prevented retrieval of an obsolete document.
- Unsupported rows have no source, paragraph or quote. The expected response
  is the agent's standard refusal. These mostly personal, future and off-topic
  requests are easier than missing provisions on closely related topics.
- `reviewed=no` means the gold set awaits independent review. The assistant
  graded this run separately using the rubric below. Read `review_pass`
  as provisional answer correctness with supporting citations. Accept an
  alternative citation only if it supports the requested facts and scope.
  For multi-part questions all parts must be supported. A list entry alone
  cannot establish repeal. Exact ID match is reported independently.
- The benchmark includes questions adapted from the original 20 and is
  not a held-out estimate. Scores across the two differently composed sets
  cannot isolate the impact of growing the index.

### Interpreting scores

Hit@k counts any reference. Citation match (`gold_citation`) requires at least
one citation and every cited ID to be both retrieved and listed. A single
matching citation can pass that metric even when the answer is incomplete.
Retrieval and citation averages use only supported questions, including
abstentions. ID recall is the mean fraction of reference IDs found per question.
Average latency measures elapsed time around agent.invoke, including retrieval,
reranking, generation, validation and retries. It excludes model startup outside
the invocation, diagnostic candidate reconstruction and scoring.

## Original 20 questions

[Original questions](questions_20.csv) contains 16 answerable cases from the saved RBI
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

## Step 5 comparison

[Step 5 predictions](step5.jsonl) use the same model, questions and snapshot
with the top 20 hybrid candidates reranked by the MiniLM cross-encoder.
Replay with `uv run --group eval python scripts/evaluate.py --questions eval/questions_20.csv --replay eval/step5.jsonl`.

| Measure | Step 4 | Step 5 |
|---|---:|---:|
| Reviewed accuracy | 16/20 | 17/20 |
| Answerable questions correct and cited | 12/16 | 13/16 |
| Unsupported questions declined | 4/4 | 4/4 |
| Hit@1 | 14/16 | 16/16 |
| Hit@5 | 16/16 | 16/16 |
| RAGAS ID precision / recall | 0.225 / 1.000 | 0.225 / 1.000 |
| Semantic similarity on answered cases | 0.704 | 0.714 |

I compared displayed answers with the reviewed baseline and checked changes
against the reference passages. Cases 02 and 03 improved. Case 10 regressed
to an abstention. Cases 09 and 12 remained abstentions. All three had the
right passage first. The set was used to refine table context during development.
This is a single run on a small, reused set. No indexed document was removed
by the repeal filter, so these scores do not measure its effectiveness.
