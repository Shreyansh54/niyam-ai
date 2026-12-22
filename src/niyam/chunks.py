"""Index verbatim, blank-line-delimited blocks from the cleaned RBI snapshot."""
import csv
import re
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

RAW = Path("data/raw")
OUT = Path("data/processed")
TEXT = OUT / "text"
LABEL = re.compile(
    r'^[“"‘\[]?(?:\[\d+\])?('
    r'Annex(?:ure)?(?:\s*[-–:]?\s*(?:[IVXLCDM]+|\d+|[A-Z]))?'
    r'|\d+[A-Z]?(?:\.\d+)*(?:\([a-zA-Z0-9]+\))+[.]?'
    r'|\d+[A-Z]*(?:\.\d+[A-Z]*)+\.?|\d+(?: ?[A-Z]+)?[.)]|[a-zA-Z][.)]|[ivxlcdm]+[.)]'
    r'|(?:\([a-zA-Z0-9]+\))+)(?=\s|$|[:–])'
)


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def paragraphs(meta: dict, gaps: set[int]) -> Iterator[dict]:
    path = TEXT / f"{meta['id']}.txt"
    lines = path.read_text(encoding="utf-8").splitlines()
    start = position = 0
    section = ""
    for end, line in enumerate([*lines, ""]):
        if line.strip():
            continue
        if start < end:
            text = "\n".join(lines[start:end])
            position += 1
            while position in gaps:
                position += 1
            match = LABEL.match(text)
            label = match[1] if match else ""
            row = "|" in text
            if not row and (label.startswith("Annex") or text.startswith("Chapter ")):
                section = ""
            if not row and label[:1].isdigit():
                section = label
            yield dict(meta, chunk_id=f"{meta['id']}:{position}", position=position,
                       text_file=str(path), line_start=start + 1, line_end=end,
                       kind="row" if row else "p",
                       label=label, text=text,
                       preceding_number=section if section != label else "")
        start = end + 1
    if not position:
        raise ValueError(f"Empty document: {path}")


def corpus() -> list[dict]:
    rows = read_csv(RAW / "metadata.csv")
    ids = {r["id"] for r in rows}
    files = {p.stem for p in TEXT.glob("*.txt")}
    if not ids or len(ids) != len(rows) or ids != files:
        raise ValueError(f"Duplicate IDs or inconsistent text snapshot: {ids ^ files}")
    gaps = {r["id"]: set(map(int, r["removed_positions"].split()))
            for r in read_csv(Path("data/citation_gaps.csv"))}
    replacements = defaultdict(list)
    for edge in read_csv(OUT / "supersession.csv"):
        if edge["old_id"] in ids:
            replacements[edge["old_id"]].append({
                k: edge[k] for k in ("new_id", "new_circular_number", "effective_date", "type")
            })
    chunks = []
    for row in rows:
        row["superseded_by"] = replacements[row["id"]]
        chunks.extend(paragraphs(row, gaps.get(row["id"], set())))
    return chunks


def contextual_headers(blocks: list[dict]) -> dict[str, str]:
    """Follow document structure in source order. Never modify citation text."""
    headers = {}
    chapter = section = parent = sub = previous = ""
    for block in blocks:
        text, label = block["text"], block["label"]
        if block["id"] != previous:
            chapter = section = parent = sub = ""
            previous = block["id"]
        heading = len(text) <= 160 and not text.endswith((".", ";", ","))
        if block["kind"] != "row":
            if re.match(r"^(Chapter\b|Annex(?:ure)?\b)", text, re.I) and heading:
                chapter, section, parent, sub = text, "", "", ""
            elif re.fullmatch(r"[A-Z]\.", label) and heading:
                section, parent, sub = text, "", ""
            elif label[:1].isdigit():
                parent, sub = (text if heading else label), ""
            elif re.fullmatch(r"\((?:\d+|[ivx]+)\)", label):
                sub = text if heading else ""
        parts = [block["title"], chapter, section, parent, sub]
        headers[block["chunk_id"]] = " — ".join(dict.fromkeys(
            part for part in parts if part and part != text))
    return headers
