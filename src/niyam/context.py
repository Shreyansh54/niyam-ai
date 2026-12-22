"""Resolve source context for the generator without extending citation spans."""
import re


def parent_context(blocks: list[dict]) -> dict[str, str]:
    result = {}
    previous = parent = nested = intro = heading = columns = ""
    for block in blocks:
        text, label = block["text"], block["label"]
        if previous != block["id"]:
            previous = block["id"]
            parent = nested = intro = heading = columns = ""
        if block["kind"] == "row":
            if not columns and not text[0].isdigit():
                columns = text
            parts = [heading, parent, intro, columns]
        else:
            columns = ""
            if re.match(r"^(?:Chapter\b|Annex(?:ure)?\b|[A-Z]\. )", text):
                heading = text
                parent = nested = ""
            if label[:1].isdigit():
                parent, nested = text, ""
                if len(text) < 140 and not text.endswith((".", ";")):
                    heading = text
            elif re.fullmatch(r"\(\d+\)", label) or (
                    re.fullmatch(r"\([ivx]+\)", label) and not text.endswith((".", ";", ","))):
                nested = text
            parts = [parent, nested]
            intro = text
        result[block["chunk_id"]] = "\n".join(dict.fromkeys(
            part[:500] for part in parts if part and part != text))
    return result
