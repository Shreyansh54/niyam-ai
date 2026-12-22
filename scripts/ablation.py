"""Freeze stratified folds and summarize independently graded JSONL runs."""
import argparse
import csv
import json
import random
from pathlib import Path
from statistics import mean

ROOT = Path("eval")
TEST = dict(kyc=6, digital_lending=6, ppi=6, current=4, supersession=3, unsupported=3, multi=2)


def read_csv(name: str) -> list[dict]:
    with (ROOT / f"{name}.csv").open(newline="") as stream:
        return list(csv.DictReader(stream))


def split() -> None:
    rng = random.Random(42)
    cases = read_csv("questions")
    held = set()
    for category, size in TEST.items():
        group = [r["id"] for r in cases if r["category"] == category]
        held.update(rng.sample(group, size))
    for fold in ("dev", "test"):
        with (ROOT / f"{fold}.csv").open("x", newline="") as stream:
            writer = csv.DictWriter(stream, cases[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(r for r in cases if (r["id"] in held) == (fold == "test"))


def summary(fold: str, file: Path) -> str:
    cases = read_csv(fold)
    predictions = [json.loads(line) for line in file.read_text().splitlines()]
    rows = {r["id"]: r for r in predictions}
    if len(rows) != len(predictions):
        raise ValueError("Duplicate prediction")
    selected = [rows[c["id"]] for c in cases]
    for c, row in zip(cases, selected, strict=True):
        if row["question"] != c["question"] or type(row["review_pass"]) is not bool:
            raise ValueError(c["id"])
    groups = [[rows[c["id"]] for c in cases if c["category"] == cat] for cat in TEST]
    fields = [f"{sum(r['review_pass'] for r in g)}/{len(g)}" for g in [selected, *groups]]
    supported = [rows[c["id"]] for c in cases if c["reference_ids"]]
    for key in ("hit_at_1", "gold_citation"):
        fields.append(f"{sum(r['scores'][key] for r in supported)}/{len(supported)}")
    fields.append(f"{mean(r['seconds'] for r in selected):.2f}")
    return " | ".join(fields)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["split", "dev", "test", "test_v2"])
    parser.add_argument("file", nargs="?", type=Path, default=ROOT / "results_100.jsonl")
    args = parser.parse_args()
    if args.action == "split":
        split()
    else:
        print(summary(args.action, args.file))
