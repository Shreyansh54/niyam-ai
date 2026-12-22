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
