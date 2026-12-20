"""Run the snapshot benchmark or rescore saved predictions without Ollama."""
import argparse
import csv
import json
import logging
import os
import re
from pathlib import Path
from statistics import mean

os.environ["RAGAS_DO_NOT_TRACK"] = "true"

from ragas import SingleTurnSample
from ragas.embeddings.base import BaseRagasEmbedding
from ragas.metrics import IDBasedContextPrecision, IDBasedContextRecall
from ragas.metrics.collections import SemanticSimilarity

from niyam.agent import ABSTAIN, build_agent, retrieve_with_context
from niyam.embeddings import Encoder
from niyam.search import Search, OUT


class LocalEmbedding(BaseRagasEmbedding):
    def __init__(self, encoder: Encoder) -> None:
        super().__init__()
        self.encoder = encoder

    def embed_text(self, text: str, **kwargs: object) -> list[float]:
        return self.encoder.encode([text])[0].tolist()

    async def aembed_text(self, text: str, **kwargs: object) -> list[float]:
        return self.embed_text(text)


def questions(search: Search) -> list[dict]:
    with Path("eval/questions.csv").open(encoding="utf8", newline="") as stream:
        cases = list(csv.DictReader(stream))
    known = {c["chunk_id"] for c in search.chunks}
    if len({r["id"] for r in cases}) != len(cases):
        raise ValueError("Duplicate question ID")
    for case in cases:
        ids = set(case["reference_ids"].split())
        if not ids <= known or bool(ids) != bool(case["reference"]):
            raise ValueError(f"Invalid reference or mismatched snapshot for {case['id']}")
    return cases


def predict(search: Search, cases: list[dict]) -> list[dict]:
    agent = build_agent(retrieve_with_context(search))
    predictions = []
    for case in cases:
        logging.info("Running %s: %s", case["id"], case["question"])
        state = agent.invoke({"question": case["question"]})
        predictions.append(dict(
            id=case["id"], question=case["question"], answer=state["answer"],
            hits=[h["chunk_id"] for h in state["hits"]],
            citations=[c["chunk_id"] for c in state["citations"]],
            attempts=state["attempts"], model=os.getenv("NIYAM_MODEL", "llama3"),
        ))
    return predictions


def score(case: dict, row: dict, similarity: SemanticSimilarity) -> dict:
    if (case["id"], case["question"]) != (row["id"], row["question"]):
        raise ValueError("Predictions do not match the question set")
    refs = case["reference_ids"].split()
    abstained = row["answer"] == ABSTAIN and not row["citations"]
    if not refs:
        return {"correct_abstention": abstained}

    hits = row["hits"]
    sample = SingleTurnSample(retrieved_context_ids=hits, reference_context_ids=refs)
    scores = {
        "hit_at_1": bool(set(hits[:1]) & set(refs)),
        "hit_at_5": bool(set(hits[:5]) & set(refs)),
        "ragas_id_precision": IDBasedContextPrecision().single_turn_score(sample),
        "ragas_id_recall": IDBasedContextRecall().single_turn_score(sample),
        "answered": not abstained,
        "gold_citation": bool(row["citations"]) and set(row["citations"]) <= set(refs) & set(hits),
    }
    if not abstained:
        response = re.sub(r"\s*\[\d+:\d+\]$", "", row["answer"])
        scores["ragas_similarity_answered"] = similarity.score(
            reference=case["reference"], response=response).value
    return scores


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=Path, help="Rescore a saved JSONL run")
    args = parser.parse_args()
    search = Search()
    cases = questions(search)
    if args.replay:
        rows = [json.loads(line) for line in args.replay.read_text().splitlines()]
    else:
        rows = predict(search, cases)
    metric = SemanticSimilarity(embeddings=LocalEmbedding(search.encoder))
    for case, row in zip(cases, rows, strict=True):
        row["scores"] = score(case, row, metric)
        if "review_pass" in row:
            row["scores"]["reviewed_accuracy"] = row["review_pass"]
    path = OUT / ("replay.jsonl" if args.replay else "predictions.jsonl")
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    logging.info("Saved %s", path)
    for name in sorted({k for r in rows for k in r["scores"]}):
        values = [r["scores"][name] for r in rows if name in r["scores"]]
        print(f"{name:28} {mean(values):.4f}  n={len(values)}")


if __name__ == "__main__":
    main()
