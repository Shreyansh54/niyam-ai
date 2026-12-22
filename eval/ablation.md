# Sequential ablation on the 83-document snapshot

Seed 42, stratified within category. Half-count ties assign the extra test slot to multi-paragraph. The saved 567d268 run supplies both baselines without a new test invocation. These questions were previously studied, so this holdout measures changes since the split only. Counts show correct/total. Hit and citation match use supported cases. Timings include the full agent invocation in seconds. Grades use the existing assistant rubric, with complete cited answers required. A lower dev count triggers rollback. Ties are retained.

| Run | Accuracy | KYC | Digital | PPI | Current | Supersession | Unsupported | Multi | Hit@1 | Citation | Seconds |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Baseline dev | 44/70 | 10/14 | 10/14 | 8/14 | 8/11 | 1/7 | 7/7 | 0/3 | 55/63 | 40/63 | 6.67 |
| Baseline test | 20/30 | 5/6 | 6/6 | 3/6 | 3/4 | 0/3 | 3/3 | 0/2 | 24/27 | 21/27 | 7.16 |
| 1 Multi-claim dev | 46/70 | 10/14 | 9/14 | 8/14 | 8/11 | 2/7 | 7/7 | 2/3 | 55/63 | 34/63 | 8.50 |
| 2 Headers dev | 50/70 | 11/14 | 12/14 | 11/14 | 7/11 | 0/7 | 7/7 | 2/3 | 60/63 | 39/63 | 8.44 |
| 3 Parent and table context dev (reverted) | 48/70 | 9/14 | 11/14 | 12/14 | 6/11 | 1/7 | 7/7 | 2/3 | 60/63 | 36/63 | 8.88 |
| 4 Supersession dev | 56/70 | 11/14 | 12/14 | 11/14 | 7/11 | 6/7 | 7/7 | 2/3 | 60/63 | 39/63 | 8.02 |
| 5 Prompt dev (reverted) | 52/70 | 11/14 | 11/14 | 11/14 | 5/11 | 6/7 | 7/7 | 1/3 | 60/63 | 38/63 | 7.40 |
| Final test | 20/30 | 4/6 | 5/6 | 3/6 | 3/4 | 2/3 | 3/3 | 0/2 | 26/27 | 20/27 | 10.50 |

## Decisions

The split was frozen at e532cad. Only dev was invoked during the five experiments.
The sole new test invocation followed the last rollback. See [runs](runs) for
answers, timings, raw candidates, ranked IDs and provisional assistant grades.
Run `python scripts/ablation.py dev eval/runs/4.jsonl` or
`python scripts/ablation.py test eval/runs/test.jsonl` to summarize saved predictions.
Rebuild an older local index with `uv run python -m niyam.search --build` for schema 3.

1. Kept multi-claim validation (c52e7c8). More complete answers sometimes included
   extra citations. Unverified generated claims are dropped. For negations and competing
   limits the existing verbatim fallback still replaces the model output with source text.
2. Kept contextual headers (9d26a76). PPI accuracy increased by three cases.
3. Reverted general context expansion (1b3440e, rollback af70613). 007 and 073
   regressed, and 014 and 031 added unsupported citations. Gains on 046 and 076
   did not offset these losses.
4. Kept status lookup (7cf356a) on top of step 2. This is the final dev row.
   Repeal statements are added only for matched entries. General expansion remains off.
5. Reverted the prompt (bcf7e62, rollback a4abe29). 039 improved, but 030 and 032
   had source errors and 069, 073 and 100 became refusals.

Grades require a complete answer, correct scope and supported claims. Extra
grounded detail is tolerated. Unsupported added claims fail even if the first
sentence was correct. Exact citation match separately requires every cited ID to
be both labelled and in the final five. Direct status lookups can supply valid
additional sources outside those five. Timings include local inference and
validation, with direct status answers bypassing generation. These are single runs.

## Final test review

The three gains were 008 (term loans and cap), 079 (WLA repeal) and 084
(duration of prior card instructions). Three regressions offset those gains.
003 broadened the identification-only exemption to fresh CDD generally.
017 gave the correct opening answer but added a scheme-specific investment
retention rule as a general claim. 021 omitted the required definition of
roles, rights and obligations. These are strict assistant judgements, not
expert-reviewed labels. The five highest-priority residual errors were:

| Case | Expected | Actual | Diagnosis |
|---|---|---|---|
| 072 Term-market lending | No, borrowers only | “can lend ... but only as borrowers” | Generation reversed a restriction ranked first |
| 082 Card-less withdrawal | ATM directions repealed the 2022 instructions | Cited the WLA directions instead | Same old number in two lists, wrong replacement selected |
| 048 Small PPI conversion | 24 months, freeze credits, existing balance usable | Omitted continued use of balance | Incomplete generation with correct first hit |
| 097 Cooling-off exit | Principal and proportionate APR, reasonable one-time processing fee if disclosed upfront in KFS | Omitted upfront disclosure | Both passages reached the agent |
| 099 Three policy rates | Repo 6%, SDF 5.75%, MSF 6.25% | Only SDF and MSF | Both passages available, only one cited |

047 refused with the debit limit first. 057 returned the transaction count but
omitted six months of statements. All three unsupported test cases were refused.

## Automated checks

33 of 34 unittest cases passed. The existing hybrid-only Business Correspondent
check requires 13793:11 in the top three. It ranked seventh after the header
change. The assertion was preserved. No tuning was done on this diagnostic or
on the test split. The MCP fixture now supplies a date and document ID.

## Generator comparison

Selection locked before generating either test set. Llama 3 won dev by 56/70
versus 51/70. Since the winner is also the baseline, run it once per holdout
and compare the runner-up once per holdout. No selection on test performance.
