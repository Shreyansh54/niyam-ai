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
text, block kind, position, optional printed label, chunk ID and fusion score.
IDs use RBI notification ID and one-based reading order within the saved
body, including table rows and front matter. Positions are local locators,
not official paragraph numbers. Search excludes exact title repeats, initial
RBI reference lines and unlabelled blocks under eight words except table rows.
The integration test uses the original 50-document snapshot.
