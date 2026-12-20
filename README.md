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
