# Niyam AI

Niyam AI will answer questions about Reserve Bank of India (RBI) regulations
and cite the specific paragraphs that support each answer.

## Getting started

Install uv and run `uv sync` from the repository root. The project requires
Python 3.11 or newer. No API keys are needed for setup.

Step 1 covers data collection. Keep original documents in `data/raw/` and
reserve `data/processed/` for later processing. Raw PDFs are excluded from Git.

Run `uv run scripts/fetch_rbi_circulars.py` to refresh the latest 50 entries
from [RBI Notifications](https://www.rbi.org.in/Scripts/NotificationUser.aspx).
Existing HTML files are reused. Each run rebuilds `data/raw/metadata.csv`
using listing dates and document numbers. Departments come from the RBI
circular index or document headers. The semicolon-separated `supersedes`
field captures explicit numbered repeals, including two manually identified
annex lists. Review new formats manually. A blank field is inconclusive.

## Paragraph search

Run from the repository root after collection or whenever the inputs change.

```sh
uv run python -m niyam.search --build
uv run python -m niyam.search --query "What is the new repo rate?" -k 3
uv run python -m unittest discover -s tests -v
```

The first build downloads a pinned quantized all-MiniLM-L6-v2 model and
tokenizer from Hugging Face to `~/.cache/niyam`. Inference runs locally.
The generated `data/processed/index.npz` stores JSON chunks and normalized
384-dimensional vectors. Long paragraphs use overlapping token windows.
Search builds BM25 in memory and combines the top 50 lexical and cosine
hits using reciprocal rank fusion (constant 60).

`Search().query(text)` in `niyam.search` returns the original CSV fields,
text, block kind, position, optional printed label, chunk ID and ranking score.
IDs use RBI notification ID and one-based reading order within the saved
body, including table rows and front matter. Positions are local locators,
not official paragraph numbers. Search excludes exact title repeats, initial
RBI reference lines and unlabelled blocks under eight words except table rows.
The integration test uses the original 50-document snapshot.

## Ask the LangGraph agent

Start Ollama (the desktop app or `ollama serve`). Install the local model once
with `ollama pull llama3` if absent from `ollama list`. After building the index,
run this from the project root.

```sh
uv run python -m niyam.agent "What is the new repo rate?"
```

Set `NIYAM_MODEL` in your shell to use another installed Ollama model with
structured output. No hosted API key is needed. The agent sends the question
and excerpts to Ollama on localhost. It retrieves five hits and can try one
alternative search when the model reports insufficient evidence. It returns
one concise answer with an excerpt and source link or abstains.

The local snapshot can be out of date. Source dates are listing dates.
Citation checks cover IDs, quoted text, numeric values and selected rate names.
They cannot prove that a paraphrase captures every condition. Check the linked
document for context and check the repeal coverage below.

For negations and competing spelled-out limits the agent displays the indexed
passage directly to preserve qualifications. Use the final `answer` and
`citations` fields for display. The intermediate draft is unverified.

## Step 4 evaluation

From the project root with the snapshot index present, rescore the saved
[baseline](eval/baseline.jsonl) without starting Ollama.

```sh
uv run --group eval python scripts/evaluate.py --replay eval/baseline.jsonl
```

For a fresh run, start Ollama with the Step 3 model available and run

```sh
uv run --group eval python scripts/evaluate.py
uv run --group eval python -m unittest discover -s tests -v
```

See [evaluation notes](eval/README.md) for the rubric, baseline and limitations.

## Step 5 reranking and explicit repeals

The agent and search CLI rerank the best 20 hybrid candidates (more if
requested) with a pinned quantized `cross-encoder/ms-marco-MiniLM-L6-v2`.
First use downloads the model to the same local cache. Table rows include
their inferred column header for scoring. The returned score is a raw model
logit. Use `--no-rerank` to keep the original reciprocal rank fusion scores.
No index rebuild is needed.

```sh
uv run python -m niyam.agent --status 'RBI/DOR/2025-26/269'
uv run python -m niyam.search --status 'DOR.CRE.REC.225/07-03-006/2025-26' --as-of 2026-12-15
uv run python -m niyam.agent --as-of 2026-12-04 "What is the new repo rate?"
```

Both CLIs accept an exact superseded reference via `--status`, including
the date for reused A.P. numbers. This bypasses LLM generation. The default
cutoff is the latest listing date in the index. Earlier cutoffs exclude later
listings. Later dates project only known repeals. These commands never fetch
new circulars or establish current legal validity.

Before retrieval, remove a document only when a reviewed, effective whole
repeal matches its circular number or a matching departmental ID in its first
block. Immediate rules use the listing date. Partial and phased repeals and
unreviewed new notices require manual review and do not hide a whole document.
See `src/niyam/supersession.py` for reviewed commencement provisions. The
filter does not reconstruct amendments or check every provision's commencement.
Missing links mean unknown status. The 50 documents contain 154 references to
152 distinct earlier identifiers, none of which is itself in the index.
