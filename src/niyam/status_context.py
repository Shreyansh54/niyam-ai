"""Connect the agent to the same dated repeal lookup used by circular_status."""
import re
from collections import defaultdict
from datetime import datetime

from niyam.chunks import OUT, read_csv
from niyam.search import Search
from niyam.supersession import key

INTENT = re.compile(
    r"\b(?:replac\w*|repeal\w*|supersed\w*|withdraw\w*|rescinded|subsumed|"
    r"still|in force|remain\w*|operative|status|survive\w*|what happened to|validity of (?:the )?circular)\b", re.I)


def dates(text: str) -> set[str]:
    result = set()
    for value in re.findall(r"[A-Za-z]{3,9} \d{1,2},? \d{4}", text):
        for fmt in ("%B %d %Y", "%b %d %Y"):
            try:
                result.add(datetime.strptime(value.replace(",", ""), fmt).date().isoformat())
            except ValueError:
                continue
    return result


def mentions(question: str, number: str, entry: dict) -> bool:
    if key(number) in key(question):
        return True
    if not dates(question) & dates(entry["text"]):
        return False
    # Require subject terms in addition to the issue date.
    def words(text: str) -> set[str]:
        return set(re.findall(r"[a-z]{4,}", text.lower())) - {
            "circular", "directions", "under", "review", "guidelines", "india", "with"}
    return len(words(question) & words(entry["text"])) >= 3


class StatusContext:
    def __init__(self, search: Search) -> None:
        self.search = search
        docs = defaultdict(list)
        self.entries = {}
        self.replaced = defaultdict(list)
        for block in search.blocks:
            if block["date"] <= search.as_of.isoformat():
                docs[block["id"]].append(block)
        for edge in read_csv(OUT / "supersession.csv"):
            source = docs.get(edge["new_id"], [])
            number = edge["old_circular_number"]
            if not source or not number or not edge["evidence"]:
                continue
            statement = next((b for b in source if edge["evidence"] in b["text"]), None)
            entries = [b for b in source if key(number) in re.sub(r"\s+", "", b["text"].lower())]
            if not statement or not entries:
                continue
            entry = entries[-1]
            self.entries[entry["chunk_id"]] = (edge, entry, statement)
            if edge["old_id"] and edge["type"] == "full":
                self.replaced[edge["old_id"]].append(number)
        self.docs = docs

    def active(self, number: str, source: str) -> bool:
        return any(link.source == source and link.active(self.search.as_of)
                   for link in self.search.links.get(key(number), []))

    def enrich(self, hits: list[dict]) -> None:
        for hit in hits:
            record = self.entries.get(hit["chunk_id"])
            if record and record[2]["chunk_id"] != hit["chunk_id"]:
                hit["context"] = record[2]["text"] + "\n" + hit["context"]

    def lookup(self, question: str, hits: list[dict]) -> dict | None:
        if not INTENT.search(question):
            return None
        # Prefer the retrieved source when several lists mention one circular.
        order = dict.fromkeys([h["chunk_id"] for h in hits] + list(self.entries))
        for uid in order:
            if uid not in self.entries:
                continue
            edge, entry, statement = self.entries[uid]
            number = edge["old_circular_number"]
            if not mentions(question, number, entry):
                continue
            result = self.search.status(number)
            if edge["type"] != "full" or not self.active(number, entry["circular_number"]):
                return result if result["citations"] else None
            if uid not in {b["chunk_id"] for b in result["citations"]}:
                continue
            evidence = {b["chunk_id"]: b for b in (statement, entry)}
            answer = (f"{number} was superseded under {entry['title']} "
                      f"({entry['circular_number']}).")
            if statement == entry:
                answer = statement["text"]
            else:
                answer += " " + edge["evidence"]
            answer += "".join(f" [{k}]" for k in evidence)
            if re.search(r"initiated|prior action|already taken|until when|deemed in force", question, re.I):
                for block in self.docs[entry["id"]]:
                    if block["position"] <= statement["position"]:
                        continue
                    pattern = "deemed to have been in force" if re.search(
                        "until when|deemed in force", question, re.I) else "action taken"
                    if pattern in block["text"].lower():
                        evidence[block["chunk_id"]] = block
                        answer += f"\n{block['text']} [{block['chunk_id']}]"
                        break
            return dict(answer=answer, citations=[dict(b, quote=b["text"]) for b in evidence.values()])
        return None

    def check_citations(self, result: dict) -> dict:
        for cited in result["citations"]:
            for number in self.replaced.get(cited["id"], []):
                status = self.search.status(number)
                if any(self.active(number, c["circular_number"]) for c in status["citations"]):
                    names = dict.fromkeys(c["title"] for c in status["citations"])
                    status["answer"] += "\nReplacing publication: " + " / ".join(names)
                    return status
        return result
