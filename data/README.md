# RBI source snapshot

The original 50 notifications retain their source IDs and are classified as
circulars. Three additional rulebooks were taken from the RBI
[Master Directions index](https://www.rbi.org.in/Scripts/BS_ViewMasterDirections.aspx).

| Topic | RBI ID | Scope and revision on the saved page |
|---|---|---|
| KYC | 13141 | Commercial Banks, updated 27 November 2026 |
| Digital lending | 13156 | Commercial Banks – Credit Facilities, Chapter III, updated 1 October 2026 |
| PPIs | 12156 | Master Directions on Prepaid Payment Instruments, updated 30 September 2026 |

RBI separates KYC rules by institution. The commercial-bank rules cannot
be assumed to cover every regulated entity. The standalone Digital Lending
Directions of May 2025 appear in RBI's [repeal list](https://www.rbi.org.in/scripts/BS_ViewCircularstobeRepealed.aspx).
The entire consolidated Credit Facilities document is retained for context.

## Historical documents

The download budget was 30 older files. I matched each supersedes entry
against RBI links in the source HTML, then selected from the ends of the
lists in rounds across notices, prioritising full, effective repeals.
I checked departmental references against the downloaded headers.
Status is relative to explicit repeals in this dataset. "current" does
not certify continuing legal force. Historical HTML may reflect later
updates to the original circular. The historical set includes three
earlier rulebooks (12061, 12765 and 13203).

The missing file is one row per uncollected reference, with an RBI ID
where known. A cap-limited link was located but the destination was not
verified. A blank ID means the reviewed sources did not resolve it.
No IDs were inferred from the order of the listing.

## Repeal ledger

`processed/supersession.csv` records one relationship per explicit reference.
The historical documents add four references to the original 154. A single
document can appear under multiple references, including punctuation variants.
The evidence is the issuing document's sentence with HTML whitespace normalized.
For repeal lists, the sentence introduces the table or annex that names each
individual target. The old number retains that list's spelling and date.
IDs point to RBI records even when the file was outside the download limit.

Scope is full when a document is listed without an explicit limitation.
Partial cases are paragraphs 5 and 6 of 12094, Section I of 10495 and the
retail cash sourcing permission in 10805. Effective dates use stated dates or
the document issue date for explicit "with the issue" wording. A blank date
indicates no single explicit date, including phased commencement in 13751
(on publication for large and medium non-bank PSOs, 1 April 2028 for small
ones). The future repeal in 13785 is dated 1 April 2027.

## Dates

`issue_date` comes from the document heading, before revision dates.
`listing_date` retains the date displayed by RBI. `listing_source` distinguishes
Notifications, Master Directions and the Circular Index (which labels its
date as Date of Issue). The index dates do not independently prove posting
dates. Two older documents, 13203 and 12765, had no verified listing date.
`date_flag` records missing listings or a difference over seven days.
The legacy `date` field uses the listing date, falling back to the issue date
when necessary.

## Citation text

Run `uv run --locked python scripts/prepare_dataset.py` from the repository
root to regenerate the derived files offline from the enriched metadata and
saved HTML. The original one-off fetch script writes the old CSV schema, so
running it against this snapshot would overwrite the enriched metadata.

Each UTF-8 file in `processed/text/` follows document order, retaining
section headings, original labels and annexes. Whitespace is normalized.
Ordered lists render the HTML marker style and restart where the source
restarts. Bracketed superscripts distinguish notes from numerical limits.
Table cells are separated by pipes. Layout, menus, letterhead and sign-offs
are removed. During text review I also found a partial revocation of the
Shahdara lead-bank assignment (8228) in 13746. This brings the ledger to
159 links including four partial revocations. The ledger covers identified
repeals and withdrawals, not all amendments or references.
