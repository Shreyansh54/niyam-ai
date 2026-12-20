"""Snapshot-scoped, explicit repeal links. Absence of a link never proves validity."""
from dataclasses import dataclass
from datetime import date
import re


# Reviewed commencement provisions, keyed by RBI notification ID and source block.
IMMEDIATE = {"13779": 38, "13771": 4, "13769": 10, "13762": 35,
             "13761": 29, "13760": 40, "13752": 30}


def key(number: str) -> str:
    # Retain dates on reused A.P. circular numbers. Fiscal-year references
    # with a complete departmental number can also appear without their date.
    value = re.sub(r"\s+", "", number.casefold())
    if re.search(r"/\d{4}-\d{2,4}dated", value):
        value = value.split("dated")[0]
    return value


@dataclass(frozen=True)
class Repeal:
    source: str
    evidence: str
    effective: date | None
    note: str = ""

    def active(self, as_of: date) -> bool:
        return self.effective is not None and self.effective <= as_of

    def describe(self, as_of: date) -> str:
        status = "Review required"
        if self.effective:
            status = "Superseded" if self.active(as_of) else "Scheduled repeal"
            status += f" from {self.effective}"
        return f"{status} by {self.source} [{self.evidence}] {self.note}".strip()


def rule(doc: dict, target: str) -> Repeal:
    uid = doc["id"]
    number = doc["circular_number"]
    if uid == "13785":
        return Repeal(number, "13785:4", date(2027, 4, 1))
    if uid == "13751":
        return Repeal(number, "13751:52", None,
                      "Phased commencement by PSO size. See also 13751:301–309.")
    if uid == "13761" and key(target) == key("DPSS.CO.PD.No.S-99/02.14.006/2021-22"):
        return Repeal(number, "13761:97", None, "Only paragraphs 5 and 6 are listed.")
    if uid in IMMEDIATE:
        return Repeal(number, f"{uid}:{IMMEDIATE[uid]}", date.fromisoformat(doc["date"]))
    return Repeal(number, uid, None, "Unreviewed effective date or scope.")


def references(documents: list[dict], as_of: date) -> dict[str, list[Repeal]]:
    links: dict[str, list[Repeal]] = {}
    for doc in documents:
        if date.fromisoformat(doc["date"]) > as_of:
            continue
        for target in doc["supersedes"].split(";"):
            if target.strip():
                links.setdefault(key(target), []).append(rule(doc, target))
    return links


def status(blocks: list[dict], links: list[Repeal], target: str, as_of: date) -> dict:
    """Cite both the repeal list entry and the commencement provision."""
    if not links:
        return {"answer": "No matching repeal in the snapshot. Current validity is unknown.",
                "citations": []}
    citations = {}
    lines = []
    for link in links:
        source = [b for b in blocks if b["circular_number"] == link.source]
        matches = [b for b in source if key(target) in re.sub(r"\s+", "", b["text"].casefold())]
        if not matches:
            continue
        entry = matches[-1]
        line = link.describe(as_of)
        if entry["chunk_id"] != link.evidence:
            line += f' [{entry["chunk_id"]}]'
        lines.append(line)
        for block in source:
            if block["chunk_id"] in (entry["chunk_id"], link.evidence):
                citations[block["chunk_id"]] = dict(block, quote=block["text"])
    return {"answer": "\n".join(lines) or "Unable to verify the repeal in the saved text.",
            "citations": list(citations.values())}


def eligible(blocks: list[dict], as_of: date) -> tuple[set[str], dict[str, list[Repeal]]]:
    """Resolve only exact circular numbers or departmental IDs in the header."""
    docs = {b["id"]: b for b in blocks if b["position"] == 1}
    links = references(list(docs.values()), as_of)
    keep = set()
    for uid, doc in docs.items():
        if date.fromisoformat(doc["date"]) > as_of:
            continue
        number = key(doc["circular_number"])
        header = key(doc["text"])
        aliases = {number}
        if header.startswith(number):
            aliases.add(header[len(number):])
        if not any(r.active(as_of) for a in aliases for r in links.get(a, [])):
            keep.add(uid)
    return keep, links
