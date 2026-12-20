"""Exercise a running HTTP deployment or start an isolated stdio process."""
import argparse
import asyncio
import logging
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client


async def check(session: ClientSession) -> None:
    await session.initialize()
    names = {t.name for t in (await session.list_tools()).tools}
    if names != {"ask_niyam", "search_circulars", "circular_status"}:
        raise RuntimeError(f"Unexpected tools: {names}")
    logging.info("Discovered %s", sorted(names))
    for tool, arguments in [
        ("search_circulars", {"query": "What is the new repo rate?", "limit": 1}),
        ("circular_status", {"circular_number": "RBI/DOR/2025-26/269", "as_of": "2026-12-15"}),
        ("ask_niyam", {"question": "What is the new repo rate?"}),
    ]:
        result = await session.call_tool(tool, arguments)
        if result.isError or not result.structuredContent:
            raise RuntimeError(f"{tool} failed: {result.content}")
        data = result.structuredContent
        sources = data.get("results", data.get("citations"))
        if not sources or not sources[0]["source_url"] or "draft" in data:
            raise RuntimeError(f"{tool} did not return a verified source")
        logging.info("%s returned %s", tool, sources[0]["chunk_id"])
    invalid = await session.call_tool("search_circulars", {"query": "test", "limit": 99})
    if not invalid.isError:
        raise RuntimeError("Server accepted an invalid limit")
    logging.info("Invalid limit rejected")


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--http", action="store_true")
    if parser.parse_args().http:
        async with streamable_http_client("http://127.0.0.1:8765/mcp") as (reader, writer, _):
            async with ClientSession(reader, writer) as session:
                await check(session)
    else:
        params = StdioServerParameters(command=sys.executable, args=["-m", "niyam.server"])
        async with stdio_client(params) as streams:
            async with ClientSession(*streams) as session:
                await check(session)


if __name__ == "__main__":
    asyncio.run(main())
