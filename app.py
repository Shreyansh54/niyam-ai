"""Local Streamlit client for the frozen Niyam AI agent."""
import re
from html import escape
from urllib.parse import urlparse

import requests
import streamlit as st

from niyam.agent import ABSTAIN, build_agent, retrieve_with_context
from niyam.search import INDEX, Search

EXAMPLES = {
    "KYC": "Should commercial banks seek introductions when opening accounts?",
    "Supersession": "Are the August 29, 2019 instructions on cash withdrawal at Points-of-Sale devices still operative under the new ATM directions?",
    "Unsupported": "What will the RBI repo rate be in December 2035?",
}
CITATIONS = re.compile(r"((?:\s*\[\d+:\d+\])+)")


@st.cache_resource
def load_agent():
    search = Search()
    retrieve = retrieve_with_context(search)
    return build_agent(retrieve), retrieve.status_context, search.as_of


def source_link(hit: dict) -> str:
    """Show printed labels where available, distinguishing table rows."""
    url = hit["source_url"]
    parent, label = hit["preceding_number"], hit["label"]
    if hit["kind"] == "row":
        label = f"{parent} · table row {label or hit['position']}"
    else:
        label = f"{parent} {label}".strip() or f"unnumbered, line {hit['line_start']}"
    title = escape(f"{hit['circular_number']} · ¶ {label}")
    if urlparse(url).hostname != "www.rbi.org.in" or urlparse(url).scheme != "https":
        return title
    return (f'<a class="source" href="{escape(url)}" target="_blank" '
            f'rel="noopener noreferrer">{title} ↗</a>')


def warnings_for(citations: list[dict], status) -> list[str]:
    notices = set()
    for hit in citations:
        record = status.entries.get(hit["chunk_id"])
        if record:
            edge, entry, _ = record
            old, new = edge["old_circular_number"], entry["circular_number"]
            if edge["type"] == "full" and status.active(old, new):
                notices.add(f"{old} was superseded by {new}.")
        for old in status.replaced.get(hit["id"], []):
            for replacement in status.search.status(old)["citations"]:
                new = replacement["circular_number"]
                if status.active(old, new):
                    notices.add(f"{old} was superseded by {new}.")
    return sorted(notices)


def render_answer(message: dict) -> None:
    if message["answer"] == ABSTAIN:
        st.info(ABSTAIN)
        return
    for notice in message["warnings"]:
        st.warning("**Superseded rule**  \n" + notice, icon="⚠️")
    sources = {hit["chunk_id"]: hit for hit in message["citations"]}
    for part in CITATIONS.split(message["answer"]):
        if not part.strip():
            continue
        if CITATIONS.fullmatch(part):
            links = [source_link(sources[k]) for k in re.findall(r"\d+:\d+", part) if k in sources]
            if links:
                st.html('<div class="links">' + "".join(links) + "</div>")
        else:
            st.html('<div class="claim">' + escape(part.strip()) + '</div>')
    if sources:
        with st.expander("View supporting passages"):
            for hit in message["citations"]:
                st.html(source_link(hit))
                st.text(hit["quote"])


def main() -> None:
    st.set_page_config(page_title="Niyam AI · RBI research", page_icon="📖", layout="wide")
    st.html("""<style>
    .stMainBlockContainer {max-width: 930px; padding-top: 3.8rem;}
    [data-testid="stSidebar"] h2 {font-family: Georgia,serif; font-size: 2.1rem;}
    .overline {font-size: .75rem; letter-spacing: .13em; color:#047769; font-weight:700;}
    .title {font: 500 2.5rem/1.15 Georgia,serif; letter-spacing:-.03em; margin:.55rem 0;}
    .claim {white-space:pre-wrap;line-height:1.65;overflow-wrap:anywhere;}
    .links {display:flex;flex-wrap:wrap;gap:.45rem;}
    a.source {display:inline-block; color:#00685b; background:#e6f3ed; padding:.38rem .64rem;
      border:1px solid #bfdfd3;border-radius:.45rem;text-decoration:none;font-size:.84rem;font-weight:600;}
    a.source:hover {text-decoration:underline;}
    [data-testid="stChatMessage"] {padding:1rem;border-radius:.8rem;}
    </style>""")
    if not INDEX.exists():
        st.error("Build the index first with uv run python -m niyam.search --build")
        st.stop()
    agent, status, snapshot = load_agent()
    messages = st.session_state.setdefault("messages", [])
    example = None
    with st.sidebar:
        st.header("Niyam AI")
        st.caption(f"v1.0  ·  RBI snapshot {snapshot:%d %b %Y}")
        st.divider()
        st.subheader("How it works")
        st.write("1. Find relevant RBI paragraphs.\n2. Check relevance and repeals.\n3. Cite evidence or decline.")
        st.divider()
        st.caption("TRY A QUESTION")
        for name, question in EXAMPLES.items():
            if st.button(name, width="stretch"):
                example = question
        if st.button("Clear chat", width="stretch"):
            messages.clear()
    st.html('<div class="overline">REGULATORY RESEARCH</div><div class="title">Ask about RBI rules</div>')
    st.caption("Check the linked RBI sources before relying on an answer. This snapshot may be out of date.")
    for message in messages:
        with st.chat_message(message["role"]):
            if message["role"] == "user":
                st.text(message["text"])
            else:
                render_answer(message)
    question = st.chat_input("Ask a question about an RBI circular or direction") or example or st.session_state.pop("pending", None)
    if not messages and not question:
        st.subheader("Explore the collection")
        for prompt in EXAMPLES.values():
            if st.button(prompt, width="stretch"):
                question = prompt
        if question:
            st.session_state["pending"] = question
            st.rerun()
    if question:
        messages.append({"role": "user", "text": question})
        with st.chat_message("user"):
            st.text(question)
        with st.chat_message("assistant"):
            try:
                with st.spinner("Checking the RBI snapshot…"):
                    result = agent.invoke({"question": question})
            except requests.RequestException:
                st.error("Ollama could not answer. Check that it is running and the model is installed.")
                return
            citations = result["citations"]
            reply = dict(role="assistant", answer=result["answer"], citations=citations,
                         warnings=warnings_for(citations, status))
            messages.append(reply)
            render_answer(reply)


if __name__ == "__main__":
    main()
