"""Local MCP access to the indexed RBI snapshot."""
import argparse
import asyncio
from datetime import date
from functools import lru_cache
from typing import Annotated, Any

import requests
from mcp.server.fastmcp import FastMCP
from pydantic import Field

from niyam.agent import ABSTAIN, build_agent, retrieve_with_context
from niyam.search import INDEX, Search
from niyam.tracing import observe

server = FastMCP(
    "Niyam AI", host="127.0.0.1", port=8765, stateless_http=True, json_response=True,
    instructions="Use only the indexed RBI snapshot. Cite chunk IDs and source URLs. "
                 "Missing repeal records do not establish current validity.",
)
Query = Annotated[str, Field(min_length=1, max_length=1000, pattern=r"\S")]
Limit = Annotated[int, Field(ge=1, le=10)]
FIELDS = ("chunk_id", "label", "position", "title", "circular_number", "department",
          "date", "source_url")


@lru_cache(maxsize=2)
def snapshot(cutoff: date | None) -> Search:
    if not INDEX.exists():
        raise RuntimeError("Build the index with uv run python -m niyam.search --build")
    return Search(as_of=cutoff)


def passage(hit: dict, field: str) -> dict[str, Any]:
    return {k: hit[k] for k in (*FIELDS, field)}


def execute(operation: str, query: str, as_of: date | None, limit: int = 5) -> dict[str, Any]:
    search = snapshot(as_of)
    if operation == "search":
        result = observe("search", lambda: {"hits": search.query(query, limit)})
        payload = {"results": [passage(h, "text") for h in result["hits"]]}
    else:
        if operation == "status":
            result = observe("status", lambda: search.status(query))
        else:
            graph = build_agent(retrieve_with_context(search))
            try:
                result = observe("ask", lambda: graph.invoke({"question": query}))
            except requests.RequestException as exc:
                raise RuntimeError("Check local Ollama and the configured model.") from exc
        payload = {"answer": result["answer"],
                   "citations": [passage(c, "quote") for c in result["citations"]]}
        if operation == "ask":
            payload["abstained"] = result["answer"] == ABSTAIN
    return dict(payload, as_of=search.as_of.isoformat(),
                snapshot_through=max(b["date"] for b in search.blocks))


@server.tool(structured_output=True)
async def search_circulars(query: Query, limit: Limit = 5, as_of: date | None = None) -> dict[str, Any]:
    """Find reranked RBI passages with original text and citation metadata."""
    return await asyncio.to_thread(execute, "search", query, as_of, limit)


@server.tool(structured_output=True)
async def ask_niyam(question: Query, as_of: date | None = None) -> dict[str, Any]:
    """Answer from RBI passages via local Ollama, or abstain if evidence is insufficient."""
    return await asyncio.to_thread(execute, "ask", question, as_of)


@server.tool(structured_output=True)
async def circular_status(circular_number: Query, as_of: date | None = None) -> dict[str, Any]:
    """Check an exact circular reference for explicit repeals in the snapshot."""
    return await asyncio.to_thread(execute, "status", circular_number, as_of)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--http", action="store_true", help="Serve on 127.0.0.1:8765/mcp")
    args = parser.parse_args()
    if not INDEX.exists():
        parser.error("Run uv run python -m niyam.search --build first.")
    server.run(transport="streamable-http" if args.http else "stdio")


if __name__ == "__main__":
    main()
