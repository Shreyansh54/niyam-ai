"""Calibrate only on dev. No model calls or holdout inputs."""
import argparse
import csv
from pathlib import Path

from niyam.gate import confidence, THRESHOLD, GAP_WEIGHT
from niyam.search import Search

FILE = Path("eval/release/dev_scores.csv")


def collect() -> None:
    search = Search()
    FILE.parent.mkdir(exist_ok=True)
    with Path("eval/dev.csv").open(newline="") as source, FILE.open("w", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["id", "unsupported", "top", "gap"])
        for case in csv.DictReader(source):
            hits = search.query(case["question"], 5)
            top = hits[0]["score"]
            writer.writerow([case["id"], int(case["category"] == "unsupported"),
                             top, top - hits[4]["score"]])


def sweep(rows: list[dict], weight: float) -> tuple[int, float, float]:
    scores = [(confidence(float(r["top"]), float(r["gap"]), weight),
               r["unsupported"] == "1") for r in rows]
    # Every classification attainable with a strict cutoff occurs at
    # some midpoint or beyond the observed range.
    values = sorted({value for value, _ in scores})
    thresholds = [values[0] - 1, values[-1] + 1, THRESHOLD]
    thresholds.extend((a+b)/2 for a, b in zip(values, values[1:]))
    best = []
    for threshold in sorted(thresholds):
        refused = sum(s < threshold and u for s, u in scores)
        blocked = sum(s < threshold and not u for s, u in scores)
        if weight == GAP_WEIGHT:
            print(f"{threshold:.6f},{refused},{blocked}")
        if refused == sum(u for _, u in scores):
            best.append((blocked, -min(abs(threshold-s) for s, _ in scores), threshold))
    return min(best)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collect", action="store_true", help="Refresh saved scores from dev.csv")
    if parser.parse_args().collect:
        collect()
    with FILE.open() as stream:
        rows = list(csv.DictReader(stream))
    print("threshold,refused,blocked")
    # Among equally selective cutoffs prefer the largest distance to a dev score.
    choices = [(sweep(rows, i/10), i/10) for i in range(10)]
    (blocked, _, threshold), weight = min(choices)
    print(f"Selected weight {weight} and threshold {threshold:.2f}, blocking {blocked} supported cases")
