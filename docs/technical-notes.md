# Niyam AI

Niyam AI can answer questions about Reserve Bank of India (RBI) regulations
and cite the specific paragraphs that support each answer.

## Getting started

Install uv and run `uv sync` from the repository root. The project requires
Python 3.11 or newer. No API keys are needed for setup.

The [83-document dataset](../data/README.md) includes original HTML, cleaned
text, metadata and a repeal ledger. The original 50-document fetch script
would overwrite the enriched metadata. Use the checked-in dataset to rebuild.

## Paragraph search

Run from the repository root after checkout or changes to the cleaned files.

```sh
uv run python -m niyam.search --build
uv run python -m niyam.search --no-rerank --query "What is the minimum cooling-off period for a digital loan?" -k 3
uv run python -m niyam.search --no-rerank --include-superseded --query "Domestic Money Transfer Relaxations monthly cap per remitter"
uv run python -m unittest tests.test_search tests.test_supersession -v
```

The first build downloads the pinned quantized all-MiniLM-L6-v2 encoder
to `~/.cache/niyam`. Paragraphs come exclusively from blank-line-separated
blocks in `data/processed/text`. Multiline table rows stay intact. The local,
Git-ignored `data/processed/index.npz` stores all blocks and normalized
384-dimensional vectors. Long paragraphs use overlapping token windows.
BM25 is built in memory (length normalization b=0.5). Reciprocal rank fusion
combines up to 50 positive hits per channel with constant 60.

Use `Search(rerank=False)` for hybrid retrieval alone. Hits carry the complete
metadata row, source paths, one-based inclusive line range, exact text,
printed label when detected, and any linked replacements. `preceding_number`
gives the last preceding numeric label for context, without asserting parentage.
`data/citation_gaps.csv` reserves positions of removed front matter and
signatures in the original 50 files to keep existing citation IDs stable.
The chunk ID is a locator, separate from the printed RBI numbering.

By default search covers the 53 current documents. Pass
`include_superseded=True` to include all 83, or use `--as-of YYYY-MM-DD`
for an earlier cutoff. A full repeal takes effect on the ledger date, falling
back to the replacement listing date when unspecified. Status always reports
the snapshot value. Exact title repeats and short unlabelled prose may be
excluded from retrieval while remaining available in the index.

## Ask the LangGraph agent

Start Ollama (the desktop app or `ollama serve`). Install the local model once
with `ollama pull qwen2.5:14b` if absent from `ollama list`. After building the index,
run this from the project root.

```sh
unset NIYAM_MODEL  # use the v1.0 default
uv run --locked python -m niyam.agent "How long must PPI issuers retain their transaction logs?"
```

Set `NIYAM_MODEL` in your shell to use another installed Ollama model with
structured output. No hosted API key is needed. Qwen 2.5 14B used about
10 GB of memory on the release machine. CLI and MCP use the same defaults.

The agent retrieves five passages. Direct circular status lookup can answer
without generation. Before each Ollama call, including one possible retry,
the agent computes `top - 0.7 * (top - fifth)` from reranker logits. Below
`-1.53` it returns the standard refusal with no citations. Empty retrieval
also refuses. With fewer than five results the gate uses only the top score.
The diagnostic `--no-rerank` option disables this gate because fusion scores
use a different scale. Allowed questions and excerpts go to Ollama on localhost.
The agent can return multiple claims with separate citations.

The gate can refuse answerable questions. See the [release evaluation](../eval/ablation.md#final-system)
for measured errors. Reproduce calibration on saved dev scores with
`uv run --locked python scripts/sweep_gate.py`. Add `--collect` to refresh
scores from the current index using dev.csv alone.

The local snapshot can be out of date. Source dates are listing dates.
Citation checks cover IDs, quoted text, numeric values and selected rate names.
They cannot prove that a paraphrase captures every condition. Check the linked
document for context and check the repeal coverage below.

For negations and competing spelled-out limits the agent displays the indexed
passage directly to preserve qualifications. Use the final `answer` and
`citations` fields for display. The intermediate draft is unverified.

## Step 4 evaluation

From the project root with the snapshot index present, rescore the saved
[baseline](../eval/baseline.jsonl) without starting Ollama.

```sh
uv run --group eval python scripts/evaluate.py --questions eval/questions_20.csv --replay eval/baseline.jsonl
```

For a fresh dev run, start Ollama with the release model available and run

```sh
uv run --locked --group eval python scripts/evaluate.py --questions eval/dev.csv
uv run --group eval python -m unittest discover -s tests -v
```

See [evaluation notes](../eval/README.md) for the rubric, baseline and limitations.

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
Missing links mean unknown status. The enriched snapshot includes 30 superseded documents.

## Step 6 local MCP deployment

The server uses the existing index. On a fresh checkout, run `uv sync --locked`
and build the index first. Start Ollama for generated answers. Passage search
and repeal lookup work without Ollama. Restart the process after rebuilding
the index because it caches the two most recent snapshot cutoffs.

### Streamable HTTP

To start or restart the service from the repository root, run

```sh
uv run --locked python -m niyam.server --http
```

Connect an MCP client to `http://127.0.0.1:8765/mcp`. This endpoint speaks
MCP and has no browser UI. It binds to loopback without authentication.
Keep it local. Stop a foreground server with Ctrl+C. The server does not
install a login item or restart automatically.

### Standard I/O

For clients that launch their own process, replace the two absolute paths
in this example with the output of `which uv` and the project root (`pwd`).

```json
{
  "mcpServers": {
    "niyam": {
      "command": "/absolute/path/to/uv",
      "args": ["run", "--locked", "--directory", "/absolute/path/to/niyamAI", "python", "-m", "niyam.server"]
    }
  }
}
```

| Tool | Arguments | Result |
| --- | --- | --- |
| `ask_niyam` | `question` | Final answer, abstention flag and quotes with citations |
| `search_circulars` | `query`, optional `limit` from 1 to 10 | Ranked passages with source links |
| `circular_status` | `circular_number` | Recorded repeal status and evidence |

Each accepts an optional `as_of` date in YYYY-MM-DD format and returns the
cutoff plus the latest indexed date. Dates beyond the snapshot do not add data.
Run the client checks in another terminal with Ollama running.

```sh
uv run --locked python scripts/check_mcp.py --http
uv run --locked python scripts/check_mcp.py
```

### Opt-in Langfuse tracking

Copy `.env.example` to an untracked `.env` if you don't already have one.
Fill in your project's Langfuse base URL and both keys, set `NIYAM_TRACE=1`,
and restart with the environment file.

```sh
uv run --locked --env-file .env python -m niyam.server --http
```

The same environment options work for the agent CLI. MCP tool calls and
agent CLI calls create observations named `niyam.ask`, `niyam.search` or
`niyam.status`. We record duration, success or failure, retrieval count,
attempt count, abstention and cited block IDs. Questions, source text, raw
error messages and generated answers are excluded from application trace fields.
The SDK may add runtime metadata. Tracing failures do not retry the operation.
Without credentials or explicit opt-in the server runs locally without tracing.
