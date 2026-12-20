"""Optional Langfuse observations. Never pass prompts, excerpts or answers."""
from collections.abc import Callable
from functools import lru_cache
import logging
import os
from typing import Any


@lru_cache(maxsize=1)
def client() -> Any:
    if os.getenv("NIYAM_TRACE") != "1":
        return None
    required = ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "LANGFUSE_BASE_URL")
    if not all(os.getenv(k) for k in required):
        logging.warning("Langfuse disabled: incomplete configuration")
        return None
    from langfuse import Langfuse

    return Langfuse(base_url=os.environ["LANGFUSE_BASE_URL"])


def observe(operation: str, run: Callable[[], dict]) -> dict:
    """Run exactly once even if the telemetry backend fails."""
    span = None
    try:
        tracker = client()
        if tracker is not None:
            span = tracker.start_observation(name=f"niyam.{operation}", as_type="tool")
    except Exception:
        logging.warning("Could not start Langfuse observation")
    result = None
    try:
        result = run()
        return result
    finally:
        if span is not None:
            try:
                if result is None:
                    span.update(level="ERROR", status_message="Operation failed")
                else:
                    span.update(metadata={
                        "attempts": result.get("attempts", 0),
                        "retrieved": len(result.get("hits", [])),
                        "citations": [c["chunk_id"] for c in result.get("citations", [])],
                        "abstained": operation == "ask" and not result.get("citations"),
                    })
                span.end()
            except Exception:
                logging.warning("Could not finish Langfuse observation")
