# Niyam AI

Build an agentic RAG assistant that answers questions about Reserve Bank of
India regulations with paragraph-level citations.

## Plan

1. Collect original RBI documents.
2. Chunk documents and build hybrid search with BM25 and vectors.
3. Build a LangGraph agent with citations.
4. Build an evaluation set and measure accuracy with RAGAS.
5. Add reranking and handle superseded circulars.
6. Add an MCP server, Langfuse tracking, and deployment (current step).

Keep implementation limited to steps 1 through 6.

## Coding rules

- Write small, readable functions.
- Use type hints.
- Never put secrets in code.
- Log what scripts do, including failures.
