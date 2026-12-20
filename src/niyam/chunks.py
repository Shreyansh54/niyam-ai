"""Paragraphs in reading order, with table rows kept intact."""
import csv
import re
from collections.abc import Iterator
from pathlib import Path

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

RAW = Path("data/raw")
OUT = Path("data/processed")


def blocks(node: Tag) -> Iterator[tuple[str, str]]:
    for child in node.children:
        if isinstance(child, Comment):
            continue
        if isinstance(child, NavigableString):
            if child.strip():
                yield "text", str(child)
        elif child.name == "table":
            for row in child.find_all("tr"):
                if row.find_parent("table") is child:
                    yield "row", " | ".join(
                        cell.get_text(" ", strip=True)
                        for cell in row.find_all(["td", "th"], recursive=False)
                    )
        elif child.name == "p" or (child.name == "li" and not child.find(["p", "ol", "ul"])):
            yield child.name, child.get_text(" ", strip=True)
        else:
            yield from blocks(child)


def paragraphs(meta: dict[str, str]) -> Iterator[dict]:
    page = BeautifulSoup(Path(meta["local_file"]).read_bytes(), "html.parser", from_encoding="utf-8")
    article = page.select_one("table.tablebg table")
    if not article:
        raise ValueError(f"Missing notification body: {meta['id']}")
    position = 0
    for kind, raw in blocks(article):
        text = " ".join(raw.split())
        if not text.strip(" |"):
            continue
        position += 1
        label = re.match(r'^[“"]?(\d+(?:\.\d+)*[.)]|[a-z]\)|\([a-zA-Z0-9]+\))(?=\s)', text)
        yield dict(meta, chunk_id=f"{meta['id']}:{position}", position=position,
                   kind=kind, label=label[1] if label and kind != "row" else "", text=text)
    if not position:
        raise ValueError(f"Empty notification: {meta['id']}")


def corpus() -> list[dict]:
    with (RAW / "metadata.csv").open(encoding="utf-8", newline="") as stream:
        return [chunk for meta in csv.DictReader(stream) for chunk in paragraphs(meta)]
