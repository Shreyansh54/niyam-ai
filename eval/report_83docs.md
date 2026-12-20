# Evaluation on the 83-document index

## Original 20 questions

| Metric | Original hybrid | Previous reranked | Reranked on 83 documents |
|---|---:|---:|---:|
| Provisional accuracy | 16/20 | 17/20 | 17/20 |
| Correct supported answers | 12/16 | 13/16 | 13/16 |
| Correct refusals | 4/4 | 4/4 | 4/4 |
| Hit@1 | 14/16 | 16/16 | 15/16 |
| Hit@5 | 16/16 | 16/16 | 16/16 |
| RAGAS ID precision | 0.225 | 0.225 | 0.225 |
| RAGAS ID recall | 1.000 | 1.000 | 1.000 |
| Citation match | 12/16 | 13/16 | 13/16 |
| Semantic similarity of answered cases | 0.704 (12) | 0.714 (13) | 0.704 (14) |

The two old columns rescore saved predictions. The last is a fresh agent run.
09 and 10 recovered. 03 and 13 became abstentions. 12 says payments banks
can lend “only as borrowers”, contradicting the cited restriction. For 07,
12156:147 supports the stated PoS limits for bank-issued PPIs and gives the
same values as 13761:68. I accepted the numeric answer to the original
generic question, although it missed the labelled ID. Requiring an exact
gold ID as well as a correct answer yields 16/20. The 100-case version
explicitly asks about the ATM circular.

## Why precision stayed at 0.225

The evaluator sends RAGAS SingleTurnSample only the final retrieved_context_ids
and reference_context_ids. IDBasedContextPrecision divides the number of
distinct matching IDs by the number of distinct retrieved IDs. IDBasedContextRecall
divides by the number of distinct reference IDs. Neither uses rank, passage text
or the model's answer. The generator sees up to 1,400 characters per hit,
plus up to 400 characters of preceding context from the two prior blocks.
That extra context is not separately scored. Semantic similarity is a different
answer metric and does not establish correctness.

The maximum possible precision with five distinct results is
(3 + 15 × 1) / (16 × 5) = 0.225 for these labels. All 18 labelled IDs are present.
This is a ceiling caused by sparse annotations and the rank-insensitive metric.
It is genuine exact-ID overlap. It cannot determine how many other passages
are useful or establish low semantic precision.

I replayed hybrid retrieval for each final query and independently sorted its
20 candidates by the cross-encoder scores. All 20 ordered lists matched the
agent's five scored IDs. No case retried in the original rerun. For example,
question 06 has one reference, 13761:46.

| Stage | Top five in order | Precision |
|---|---|---:|
| Hybrid | 13762:52, 13761:46, 13761:42, 13761:48, 13761:38 | 0.2 |
| Scored | 13761:46, 13761:48, 13761:42, 13762:52, 13761:38 | 0.2 |

Question 07 also changed membership. Only 13761:68 survived from its original
five. Both lists still score 0.2. See [the rerun](rerun_83docs.jsonl) for every
hybrid pool and final list, and [the methodology](README.md) for replay commands.

## Expanded benchmark

The [100 answers](results_100.jsonl) are provisionally graded by the assistant.
All [question labels](questions.csv) remain unreviewed. The test set changed
substantially, so the difference from 85% cannot be attributed to indexing.

| Category | Correct | Accuracy |
|---|---:|---:|
| KYC | 15/20 | 75% |
| Digital lending | 16/20 | 80% |
| PPIs | 11/20 | 55% |
| Other current circulars | 11/15 | 73.3% |
| Supersession | 1/10 | 10% |
| Unsupported | 10/10 | 100% |
| Multi-paragraph | 0/5 | 0% |
| Overall | 64/100 | 64% |

- Supported accuracy was 54/90 (60%). 69 received an answer and 21 a refusal.
  All ten unsupported questions were correctly refused.
- Hit@1 was 79/90 (87.8%). Hit@5 was 83/90 (92.2%). All labelled passages
  appeared together for 75/90 (83.3%). The 90 questions have 106 reference IDs
  in total. The 450 retrieved slots contained 90 matches, giving 0.200 precision.
  Mean per-question ID recall was 0.8815.
- Citation match was 61/90 (67.8%), or 61/69 (88.4%) of returned supported
  answers. Correct IDs alone do not establish correct claims.
- Average answer time was 6.82 seconds across all 100, one attempt each.
  All 100 ordered top-five lists passed independent replay.

### Diagnosis

I assigned one primary stage to each failure. Four retrieval misses lacked
necessary evidence in the hybrid 20. Nine reranking misses lost necessary
blocks in the final five. Twenty-three generation errors included validation
refusals, wrong claims, incomplete answers and wrong citations with sufficient
evidence available. No definite incorrect expected answer was identified.
These are diagnoses from observed evidence, not controlled causal tests.
Preceding snippets can expose some text outside the scored IDs.

Cases 078 and 084 explicitly assume repeal. Their saving or duration clauses
can answer the question even when the generic repeal clause is absent.
078 correctly cites the saving clause. 084 abstained with the duration
clause at rank two. In four of five multi-paragraph cases both blocks were
available, but the agent's schema allows only one claim and one cited block.
In 096 the deposit limit missed the pool and the loan limit fell out in
reranking. I assigned it to the first missing stage.

### Ten highest-priority failures

I prioritised misleading permissions, wrong amounts, omitted conditions,
misleading citations and representative failures on replacement rules.
The following answers are verbatim, including citations.

#### 072 — Can payments banks lend in the term money market?

**Expected** — No. Payments banks may participate in the term money market only as borrowers. (13769:49)

**Agent**

> Payments Banks can lend in the term money market only as borrowers. [13769:49]

**Generation error** — Contradicts the borrower-only restriction despite citing the correct paragraph ranked first.

#### 047 — What is the monthly debit limit on a small PPI with cash loading?

**Expected** — ₹10,000 per month. (12156:117)

**Agent**

> The monthly debit limit on a small PPI with cash loading is Rs.50,000/- per month. [12156:69]

**Reranking miss** — The debit limit dropped from candidate 18. The answer substituted a general loading limit for a debit limit.

#### 046 — What monthly and financial year loading limits apply to small PPIs with cash loading?

**Expected** — ₹10,000 per month and ₹1,20,000 per financial year. (12156:115)

**Agent**

> Small PPIs with cash loading have a monthly limit of Rs.50,000 and an overall financial year limit. [12156:69]

**Generation error** — Gave the general cash loading ceiling and omitted the annual amount despite the small-PPI rule ranking third.

#### 020 — Can a commercial bank continue an existing correspondent relationship with a shell bank?

**Expected** — No. It cannot enter into or continue such a relationship. (13141:638)

**Agent**

> (8) The bank shall ensure that the respondent banks do not permit their accounts to be used by shell banks. [13141:639]

**Generation error** — Cited the adjacent restriction on respondent accounts being used by shell banks. It never addresses continuation of the correspondent relationship.

#### 006 — What aggregate deposit balance cap applies to non-face-to-face Aadhaar OTP e-KYC accounts and what happens if it is exceeded?

**Expected** — One lakh rupees across all deposit accounts. Operations must cease until the required CDD is complete. (13141:291)

**Agent**

> (6) The bank shall not allow accounts, both deposit and borrowal, opened using OTP based e-KYC to operate for more than one year unless it carries out identification as per paragraph 23 or as per paragraphs 26 and 27 (V-CIP). If the bank uses Aadhaar details under paragraphs 26 and 27, it shall follow the process in its entirety, including fresh Aadhaar OTP authentication. [13141:294]

**Reranking miss** — Dropped the balance ceiling and remedy. The response instead gives a one-year identification deadline.

#### 055 — When should a PPI with no financial transactions be made inactive?

**Expected** — After one consecutive year without a financial transaction and after sending notice to the holder. (12156:250)

**Agent**

> A PPI with no financial transactions should be made inactive after a consecutive period of one year. [12156:250]

**Generation error** — Omitted the required notice before making the PPI inactive.

#### 042 — When must an authorised non-bank PPI issuer submit its annual net-worth certificate?

**Expected** — Within six months of the financial year ending. (12156:39)

**Agent**

> 4.7 Authorised non-bank PPI issuer shall submit a net-worth certificate every year in the enclosed format (Annex-2) to evidence compliance with the applicable net-worth requirement as per the audited balance sheet of the financial year within six months of completion of that financial year.
> 4.8 Newly incorporated non-bank entities that may not have an audited statement of financial accounts shall submit a certificate in the enclosed format (Annex-2) from their CA regarding the current net-worth along with provisional balance sheet. [12156:40]

**Generation error** — The rendered text contains the deadline via the prepended previous paragraph 4.7, but the actual citation points to 4.8, which does not support the deadline.

#### 097 — What must a borrower repay to exit a digital loan during cooling-off without penalty, and what fee may the bank retain?

**Expected** — Principal and proportionate APR. A reasonable one-time processing fee may be retained if disclosed upfront in the KFS. (13156:275 13156:276)

**Agent**

> (1) The borrower shall be given an explicit option to exit a digital loan by paying the principal and the proportionate APR without any penalty during an initial “cooling-off period”. The cooling off period shall be determined by the bank in terms of its credit policy, subject to the period so determined not being less than one day. For borrower continuing with the loan even after cooling-off period, pre-payment shall continue to be allowed as per the Reserve Bank of India (Commercial Banks - Responsible Business Conduct) Directions, 2025. [13156:275]

**Generation error** — Both passages ranked first and second, but the answer omits the processing fee and disclosure.

#### 099 — What were the policy repo, SDF and MSF rates respectively under the December 4, 2026 Liquidity Adjustment Facility announcement?

**Expected** — Repo 6.00%, SDF 5.75% and MSF 6.25%. (13775:6 13775:7)

**Agent**

> The policy repo rate was increased by 50 basis points from 5.50 per cent to 6.00 per cent with immediate effect. [13775:6]

**Generation error** — Returned only the repo rate despite having the SDF and MSF rates at rank three.

#### 083 — Is the December 20, 2023 Card-on-File Tokenisation circular S-919 still a standalone instruction after the new card directions?

**Expected** — No. Its instructions stand repealed. (13760:154 13760:179)

**Agent**

> I couldn't find enough evidence in the indexed RBI circulars to answer this.

**Retrieval miss** — The tokenisation entry ranked first but the repeal statement was absent from the pool.
