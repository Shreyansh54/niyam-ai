"""Collect the latest 50 English RBI notifications as original HTML."""
import csv
import logging
import re
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

RAW = Path(__file__).resolve().parents[1] / "data/raw"
LIST = "https://www.rbi.org.in/Scripts/NotificationUser.aspx"
INDEX = urljoin(LIST, "BS_CircularIndexDisplay.aspx")
FIELDS = "id circular_number title date department source_url local_file supersedes".split()
session = requests.Session()
session.headers["User-Agent"] = "NiyamAI/0.1 (RBI circular research)"
last = 0.0


def fetch(url: str, data: dict | None = None) -> bytes:
    global last
    for attempt in range(3):
        time.sleep(max(0, last + 1.25 - time.monotonic()))
        logging.info("Fetching %s", url)
        try:
            response = session.request("POST" if data else "GET", url, data=data,
                                       timeout=30, allow_redirects=False)
        except (requests.ConnectionError, requests.Timeout, requests.exceptions.ChunkedEncodingError):
            if attempt == 2:
                raise
            logging.warning("Network failure, retrying")
        else:
            response.raise_for_status()
            if response.status_code != 200:
                raise ValueError(f"Unexpected status {response.status_code}")
            return response.content
        finally:
            last = time.monotonic()
    raise RuntimeError("Network attempts exhausted")


def parse(content: bytes) -> BeautifulSoup:
    page = BeautifulSoup(content, "html.parser", from_encoding="utf-8")
    if not page.select_one("table.tablebg"):
        raise ValueError("Missing RBI content table")
    return page


def archive(url: str, page: BeautifulSoup, month: date) -> BeautifulSoup:
    form = {x["name"]: x.get("value", "") for x in page.select("input[type=hidden][name], #btn")}
    form.update(hdnYear=str(month.year), hdnMonth=str(month.month))
    return parse(fetch(url, form))


def latest() -> list[dict]:
    page = parse(fetch(LIST))
    items = {}
    for _ in range(6):
        for tr in page.select("table.tablebg tr"):
            if header := tr.select_one(".tableheader"):
                day = datetime.strptime(header.get_text(strip=True), "%b %d, %Y").date()
            if link := tr.select_one("a.link2[href*='?Id=']"):
                key = link["href"].split("?Id=")[1].split("&")[0]
                if not key.isdecimal():
                    raise ValueError("Unexpected notification ID")
                items.setdefault(key, dict(id=key, title=" ".join(link.text.split()),
                                          date=day.isoformat(), source_url=urljoin(LIST, link["href"]),
                                          local_file=f"data/raw/{key}.html"))
        if len(items) >= 50:
            return sorted(items.values(), key=lambda r: r["date"], reverse=True)[:50]
        month = date.fromisoformat(list(items.values())[-1]["date"]) if len(items) else date.today()
        if _:
            month = previous.replace(day=1) - timedelta(days=1)
        previous = month
        page = archive(LIST, page, month)
    raise ValueError("Fewer than 50 notifications found")


def body(content: bytes) -> str:
    return " ".join(parse(content).select_one("table.tablebg").get_text(" ", strip=True).split())


def download(row: dict) -> str:
    path = RAW / Path(row["local_file"]).name
    if path.exists():
        logging.info("Skipping existing %s", path.name)
        return body(path.read_bytes())
    content = fetch(row["source_url"])
    text = body(content)
    if len(text) < 300:
        raise ValueError("Short notification")
    temp = path.with_suffix(".tmp")
    temp.write_bytes(content)
    temp.replace(path)
    return text


def departments(rows: list[dict]) -> dict[str, str]:
    result = {}
    page = parse(fetch(INDEX))
    for month in sorted({row["date"][:7] for row in rows}, reverse=True):
        if not any(month == d.strftime("%Y-%m") for d in index_dates(page)):
            page = archive(INDEX, page, date.fromisoformat(month + "-01"))
        for link in page.select(".tablebg a.link2[href*='?Id=']"):
            cells = link.find_parent("tr").select("td")
            result[link["href"].split("=")[-1]] = cells[2].get_text(strip=True)
    return result


def index_dates(page: BeautifulSoup) -> list[date]:
    return [datetime.strptime(cell.text.strip(), "%d.%m.%Y").date()
            for cell in page.select(".tablebg tr td:nth-of-type(2)")
            if re.fullmatch(r"\d{2}\.\d{2}\.\d{4}", cell.text.strip())]


def circular_number(text: str) -> str:
    match = re.search(r"RBI/(?:[A-Z]+/)?\d{4}-\d{2,4}/\d+|FEMA[. ][\d()R/]+-RB", text[:500])
    if not match:
        raise ValueError(f"Unrecognized circular header: {text[:200]}")
    return match[0]


def supersedes(text: str, path: Path) -> str:
    # Only direct repeals. Older supersessions in historical appendices are excluded.
    refs = re.findall(r"hereby repeals? [^.]{0,240}?\(([A-Z][^() ]*/[^() ]+)\)", text, re.I)
    if path.stem in {"13779", "13769"}:
        lists = parse(path.read_bytes()).select(".tablebg ol")
        annex = lists[-1 if path.stem == "13779" else -2]
        refs.extend(" ".join(li.get_text(" ", strip=True).split()) for li in annex.select("li"))
    if re.search(r"stand(?:s)? repealed|repealed are listed|and repealed", text, re.I):
        for table in parse(path.read_bytes()).select(".tablebg table"):
            rows = table.select("tr")
            if not table.find("table") and rows and re.search(r"Circular (No|number)", rows[0].get_text(" ", strip=True), re.I):
                for tr in rows[1:]:
                    cells = tr.select("td")
                    if len(cells) == 4:
                        refs.append(" ".join(cells[1].get_text(" ", strip=True).split()))
    return "; ".join(dict.fromkeys(refs))


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    RAW.mkdir(parents=True, exist_ok=True)
    rows = latest()
    names = departments(rows)
    collected = []
    for row in rows:
        try:
            text = download(row)
            row["circular_number"] = circular_number(text)
            row["department"] = names.get(row["id"]) or infer_department(text)
            row["supersedes"] = supersedes(text, RAW / Path(row["local_file"]).name)
            collected.append(row)
        except (OSError, ValueError, IndexError) as exc:
            logging.error("%s: %s", row["id"], exc)
    temp = RAW / "metadata.tmp"
    with temp.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(collected)
    temp.replace(RAW / "metadata.csv")
    logging.info("%d collected, %d failed", len(collected), len(rows) - len(collected))
    return int(len(collected) != len(rows))


def infer_department(text: str) -> str:
    for code, name in {
        "FMRD": "Financial Markets Regulation Department",
        "DPSS": "Department of Payment and Settlement Systems",
        "DOR": "Department of Regulation",
        "FED": "Foreign Exchange Department",
    }.items():
        if f"RBI/{code}/" in text[:400] or name.upper() in text[:400].upper():
            return name
    logging.warning("Department missing for %s", text[:120])
    return ""


if __name__ == "__main__":
    raise SystemExit(main())
