"""Rebuild the dated metadata, citation text and explicit repeal ledger offline."""
import csv
import logging
import re
from collections.abc import Iterator
from datetime import date, datetime
from pathlib import Path

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

RAW = Path("data/raw")
OUT = Path("data/processed")
TEXT = OUT / "text"
META = RAW / "metadata.csv"
ISSUED = re.compile(r"(?:January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2},? \d{4}")
# These notices explicitly say the repeal is on issuance.
ON_ISSUE = {"13779", "13769", "13762", "13761", "13760", "13752"}
FIXED = {"13785": "2027-04-01", "12061": "2021-04-05"}


def compact(text: str) -> str:
    return " ".join(text.split())


def key(text: str) -> str:
    return re.sub(r"\s+", "", text.casefold())


def article(row: dict) -> Tag:
    page = BeautifulSoup(Path(row["local_file"]).read_bytes(), "html.parser", from_encoding="utf-8")
    # Some master pages have two outer layout tables, notifications only one.
    table = page.select_one("table.tablebg p").find_parent("table")
    for unwanted in table.select("script, style, noscript"):
        unwanted.decompose()
    for br in table.select("br"):
        br.replace_with("\n")
    for sup in table.select("sup"):
        if sup.select_one('a[href^="#"]') or sup.has_attr("title"):
            sup.replace_with(f"[{compact(sup.text)}]")
    return table


def marker(style: str, number: int) -> str:
    """Render the list markers specified by RBI's HTML, without global numbering."""
    if style == "i":
        # This snapshot uses Roman list markers up to xiv.
        return ("x" * (number // 10) + ("", "i", "ii", "iii", "iv", "v", "vi",
                                      "vii", "viii", "ix")[number % 10])
    if style == "a":
        return chr(ord("a") + number - 1)
    return str(number)


def cell_text(cell: Tag) -> str:
    for paragraph in cell.find_all("p"):
        paragraph.insert_after("\n")
    return "\n".join(compact(line) for line in cell.text.splitlines() if compact(line))


def blocks(node: Tag) -> Iterator[str]:
    for part in node.children:
        if isinstance(part, Comment):
            continue
        if isinstance(part, NavigableString):
            yield compact(str(part))
        elif part.name == "table":
            for tr in part.find_all("tr"):
                if tr.find_parent("table") is part:
                    cells = tr.find_all(["td", "th"], recursive=False)
                    yield " | ".join(cell_text(cell) for cell in cells).rstrip()
        elif part.name in ("ol", "ul"):
            number = int(part.get("start", 1))
            for item in part.find_all("li", recursive=False):
                number = int(item.get("value", number))
                prefix = marker(part.get("type", "1"), number) + "." if part.name == "ol" else "•"
                lines = [line for line in blocks(item) if line]
                if lines:
                    yield f"{prefix} {lines[0]}"
                    yield from lines[1:]
                number += 1
        elif part.name == "p" and not part.find(["table", "ol", "ul"]):
            for line in re.split(r"\n(?=\s*(?:\d+\.|\([a-z0-9]+\)|Annex\b))", part.text):
                yield compact(line)
        else:
            yield from blocks(part)


def clean_body(lines: list[str]) -> list[str]:
    # Strip letterhead and salutations only at the start. Annexes often follow
    # the signature, so remove the signature itself and retain subsequent text.
    start = 1 if "MUMBAI, the" in lines[0] else 2
    for index, line in enumerate(lines[:9]):
        if ISSUED.match(line):
            start = index + 1
        if re.fullmatch(r"(?:Dear )?(?:Madam\s*/\s*)?(?:Dear )?Sir,?", line, re.I):
            start = index + 1
            break
    boilerplate = re.compile(
        r"Dear Sir,|All Primary Dealers,|RESERVE BANK OF INDIA .*CENTRAL OFFICE BUILDING.*|"
        r"Notification No\. FMRD\..* dated .*|[A-Za-z ]+\(Chief General Manager\)|"
        r"Previous Versions|Yours (?:faithfully|sincerely),?|Encl\.: As above|"
        r"\([^)]{2,60}\) (?:Principal )?(?:Chief )?General Manager.*", re.I)
    return [line for line in lines[start:] if not boilerplate.fullmatch(line)]


def issue_date(header: str) -> str:
    match = ISSUED.search(header[:300])
    if match:
        return datetime.strptime(match[0].replace(",", ""), "%B %d %Y").date().isoformat()
    reverse = re.search(r"(\d{1,2})(?:st|nd|rd|th) ([A-Za-z]+), (\d{4})", header[:200])
    if reverse:
        return datetime.strptime(" ".join(reverse.groups()), "%d %B %Y").date().isoformat()
    raise ValueError(f"Check issue date in {header[:130]}")


def evidence(lines: list[str]) -> str:
    pattern = r"stands revoked:|hereby repeals |stands? repealed[.:]|and repealed\.|are repealed are listed below\.|in supersession of Section I"
    line = next(x for x in lines if re.search(pattern, x, re.I))
    return re.split(r"(?<=\.) The (?:Directions|directions|Guidelines)\b", line)[0]


def resolve(table: Tag, ref: str, uid: str) -> str:
    if uid == "13785":
        return "12998"
    for link in table.select("a[href]"):
        match = re.search(r"[?&]id=(\d+)", link["href"], re.I)
        if not match:
            continue
        anchor = key(link.text)
        target = key(ref)
        if target in anchor or (len(anchor) > 8 and anchor in target and
                                target in key(link.find_parent(["p", "li", "tr"]).text)):
            return match[1]
    return ""


def write_csv(path: Path, rows: list[dict], columns: list[str]) -> None:
    temp = path.with_suffix(".tmp")
    with temp.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(path)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    TEXT.mkdir(parents=True, exist_ok=True)
    with META.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    saved = {r["id"] for r in rows}
    missing, edges = {}, []
    for row in rows:
        uid = row["id"]
        table = article(row)
        lines = [x for x in blocks(table) if x.strip(" |")]
        issued = issue_date(compact(table.get_text(" ", strip=True)))
        listing = row["listing_date"]
        row["issue_date"] = issued
        row["date_flag"] = "missing_listing" if not listing else (
            "over_7_days" if abs((date.fromisoformat(listing) - date.fromisoformat(issued)).days) > 7 else "")
        row["date"] = listing or issued
        (TEXT / f"{uid}.txt").write_text("\n\n".join(clean_body(lines)) + "\n", encoding="utf-8")
        if not row["supersedes"]:
            continue
        sentence = evidence(lines)
        for ref in row["supersedes"].split("; "):
            old = resolve(table, ref, uid)
            partial = old in {"10495", "10805", "12094", "8228"}
            effective = issued if uid in ON_ISSUE else FIXED.get(uid, "")
            edges.append(dict(old_id=old, old_circular_number=ref, new_id=uid,
                              new_circular_number=row["circular_number"],
                              type="partial" if partial else "full",
                              effective_date=effective, evidence=sentence))
            if old not in saved:
                reason = ("Linked by RBI, not downloaded under 30-document cap" if old
                          else "No direct RBI link or verified ID in reviewed listings")
                missing[key(ref)] = dict(old_id=old, old_circular_number=ref, reason=reason)
    write_csv(OUT / "supersession.csv", edges, list(edges[0]))
    write_csv(RAW / "missing_superseded.csv", list(missing.values()),
              ["old_id", "old_circular_number", "reason"])
    write_csv(META, rows, list(rows[0]))
    logging.info("%d documents, %d links, %d missing references", len(rows), len(edges), len(missing))


if __name__ == "__main__":
    main()
