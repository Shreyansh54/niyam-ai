"""Pre-generation abstention calibrated on reranked dev scores only."""
from math import isfinite

GAP_WEIGHT = 0.7
THRESHOLD = -1.53


def confidence(top: float, gap: float, weight: float = GAP_WEIGHT) -> float:
    """Discount isolated first hits when lower-ranked evidence is weak."""
    return top - weight * gap


def allow_generation(hits: list[dict]) -> bool:
    if not hits:
        return False
    top = hits[0]["score"]
    gap = top - hits[4]["score"] if len(hits) >= 5 else 0.0
    score = confidence(top, gap)
    return isfinite(score) and score >= THRESHOLD
