# Niyam AI

**A local research assistant that answers Reserve Bank of India questions with paragraph-level citations and flags superseded rules.**

A search for an RBI rule can return an older circular that a later direction has repealed. Niyam AI shows the source paragraph, the relevant repeal entry and a link to the official document so a reviewer can check the answer.

## Demo

Ask whether the August 2019 instructions on cash withdrawals at points of sale still apply. The app shows the replacement circular and links to both the repeal clause and the row identifying the older instructions.

<!-- Replace the single-frame placeholder at docs/demo.gif with the recorded walkthrough. -->
[![Niyam AI showing the replacement circular and both supporting passages](docs/demo.gif)](docs/supersession.png)

## Architecture

The [dataset](data/README.md) contains 83 RBI documents and 7,116 paragraph blocks. The default search covers 53 documents and retains 30 historical documents in the index for status checks.

```mermaid
flowchart TD
    A[RBI documents and metadata] --> B[Paragraph chunking with original labels]
    B --> C[BM25]
    B --> D[MiniLM vectors]
    C --> E[Reciprocal rank fusion]
    D --> E
    E --> F[Cross-encoder reranker: 20 candidates to 5 passages]
    F --> G{Abstention gate}
    G -->|Enough evidence| H[LangGraph agent with Qwen 2.5 14B]
    G -->|Low confidence| R[Standard refusal]
    H --> I[Validate each claim, quote and citation]
    I --> J[Answer with RBI links]
    I -->|No supported claim| R
    A --> K[Supersession ledger]
    F --> L[Check circular status]
    K --> L
    L -->|Direct status answer| J
    L -->|Replacements| I
```

LangGraph coordinates the workflow and allows one retrieval retry. A direct status lookup can answer without calling the generator. The same agent serves Streamlit and three MCP tools.

## Results

The frozen v1.0 backend ran locally on an 18 GB Mac with Ollama. The Streamlit demo lives on `main` and uses the backend from the original `v1.0` tag.

| Measure | Development | Final holdout |
|---|---:|---:|
| Answer accuracy, including correct refusals | 54/70 (77.1%) | 24/30 (80.0%) |
| First result matched a reference | 60/63 (95.2%) | 26/27 (96.3%) |
| Citation match | 43/63 (68.3%) | 18/27 (66.7%) |
| Correct refusals | 7/7 | 3/3 |
| Mean answer time | 14.47 s | 12.25 s |

Across all three sets, the system refused **12 of 13** unsupported questions. It missed a request for a personal KYC identifier. Citation match requires every citation to be a labelled reference in the top five, so a correct direct lookup can still miss that metric.

### What changed during development

Each row reports the same 70 development questions. Reverted changes were removed before the next experiment.

| Change | Correct | Accuracy | Decision |
|---|---:|---:|---|
| Llama 3 baseline | 44 | 62.9% | Starting point |
| Multiple claims with separate citations | 46 | 65.7% | Kept |
| Document and section headers for retrieval | 50 | 71.4% | Kept |
| Extra parent and table context | 48 | 68.6% | Reverted |
| Direct supersession lookup | 56 | 80.0% | Kept |
| Stricter generation prompt | 52 | 74.3% | Reverted |
| Qwen 2.5 14B without gate | 51 | 72.9% | Refused only 1/7 unsupported questions |
| Llama 3 with gate | 53 | 75.7% | Faster alternative |
| Qwen 2.5 14B with gate | 54 | 77.1% | Selected for v1.0 |

[Full experiments and threshold sweep](eval/ablation.md) · [Evaluation rubric](eval/README.md) · [Release predictions](eval/release/)

### Limitations

The benchmark is small, grades are provisional assistant assessments, and the final holdout had already been used in the generator comparison. The gate rejected two answerable holdout questions. The snapshot ends on 15 December 2026 and covers only recorded repeals. Check the official source and subsequent amendments. **Do not use this system for unsupervised compliance decisions.**

## Design decisions

- **Hybrid search.** BM25 helps find exact circular numbers and terms. Vectors help match paraphrases. Reciprocal rank fusion combines their rankings without assuming the scores share a scale.
- **Model-independent refusals.** The gate uses the top reranker score and its gap to fifth place. It can reject weak evidence before either model generates an answer. Both gated models refused all seven unsupported dev questions. Qwen answered one more dev case correctly but took about twice as long.
- **Dev-only tuning.** Picking thresholds on the holdout would make the final score less informative. The gate and model were frozen before the final run. Reusing a previously viewed holdout still limits what the result can establish.
- **Reversible experiments.** More context introduced unsupported citations. A stricter prompt led to extra refusals. Both changes lowered dev accuracy and were reverted.

## Run locally

Install [uv](https://docs.astral.sh/uv/) and [Ollama](https://ollama.com/). Start the Ollama desktop app or run `ollama serve` in another terminal. The model used about 10 GB of memory on the release machine. No hosted API key is required.

```sh
git clone https://github.com/Shreyansh54/niyam-ai.git
cd niyam-ai
uv sync --locked --group demo --group eval
ollama pull qwen2.5:14b
uv run --locked --group demo --group eval python -m niyam.search --build
uv run --locked --group demo streamlit run app.py --server.address 127.0.0.1
```

Open [the local demo](http://127.0.0.1:8501) and try the three sidebar examples. The first run downloads the encoder and reranker weights. The index is rebuilt locally from the checked-in cleaned text. The collection script can overwrite the enriched metadata, so skip it when reproducing the release.

### MCP server

```sh
uv run --locked python -m niyam.server --http
```

Connect an MCP client to `http://127.0.0.1:8765/mcp`. The local endpoint offers `ask_niyam`, `search_circulars` and `circular_status`. Keep the unauthenticated server on loopback. Run `uv run --locked python scripts/check_mcp.py --http` in another terminal to verify it.

### Tests and evaluation

```sh
uv run --locked --group eval python -m unittest discover -s tests -v
uv run --locked --group eval python scripts/evaluate.py --questions eval/dev.csv
uv run --locked python scripts/ablation.py test_v2 eval/release/test_v2.jsonl
```

Fresh runs write predictions and retrieval metrics to `data/processed/predictions.jsonl`. Review answer correctness separately against the evidence. The last command summarizes the saved grades without running the holdout again. See [technical notes](docs/technical-notes.md) for CLI options, standard I/O, model overrides and optional Langfuse tracing.

## License and data

The project code is available under the [MIT License](LICENSE). The RBI documents belong to the Reserve Bank of India and are included for research. The software license does not cover those documents. This project is independent of the RBI.
