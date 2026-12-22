from datetime import date
import unittest

from niyam.search import INDEX, Search
from niyam.supersession import eligible, key


def doc(uid: str, number: str, issued: str, replaces: str = "") -> dict:
    return dict(id=uid, circular_number=number, position=1, date=issued,
                text=number, supersedes=replaces)


class RepealTests(unittest.TestCase):
    def test_before_and_after_delayed_repeal(self) -> None:
        old = doc("old", "RBI/2025-26/1", "2025-11-28")
        old["text"] += " DOR.CRE.REC.225/07-03-006/2025-26"
        new = doc("13785", "RBI/2026-27/330", "2026-12-10", "dor.cre.rec.225 /07-03-006/2025-26")
        blocks = [old, new]
        self.assertEqual(eligible(blocks, date(2026, 12, 9)), ({"old"}, {}))
        self.assertEqual(eligible(blocks, date(2027, 3, 31))[0], {"old", "13785"})
        self.assertEqual(eligible(blocks, date(2027, 4, 1))[0], {"13785"})

    def test_no_resurrection_when_replacement_is_repealed(self) -> None:
        docs = [doc("first", "A", "2020-01-01"),
                doc("13752", "B", "2026-11-11", "A"),
                doc("13771", "C", "2026-11-30", "B")]
        self.assertEqual(eligible(docs, date(2026, 11, 30))[0], {"13771"})

    def test_partial_phased_and_unknown_do_not_hide_entire_documents(self) -> None:
        for uid, target in [("13761", "DPSS.CO.PD.No.S-99/02.14.006/2021-22"),
                            ("13751", "OLD"), ("unknown", "OLD")]:
            docs = [doc("old", target, "2020-01-01"), doc(uid, "NEW", "2026-12-01", target)]
            self.assertIn("old", eligible(docs, date(2026, 12, 15))[0])

    def test_reused_numbers_stay_distinct(self) -> None:
        ref = "A.P. (DIR Series) Circular No. 12 dated May 01, "
        self.assertNotEqual(key(ref + "2025"), key(ref + "2026"))

    @unittest.skipUnless(INDEX.exists(), "Build the local index first")
    def test_snapshot_evidence(self) -> None:
        search = Search()
        self.assertEqual(len(search.links), 157)
        for target, rules in search.links.items():
            result = search.status(target)
            cited = {b["circular_number"] for b in result["citations"]}
            self.assertEqual(cited, {r.source for r in rules})
        self.assertIn("Scheduled", search.status("DOR.CRE.REC.225/07-03-006/2025-26")["answer"])
        self.assertIn("unknown", search.status("no match")["answer"])
        self.assertEqual(Search(date(2000, 1, 1)).query("bank"), [])


@unittest.skipUnless(INDEX.exists(), "Build the local index first")
class AgentStatusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from niyam.status_context import StatusContext
        cls.search = Search()
        cls.context = StatusContext(cls.search)

    def test_repeal_links_to_statement_and_entry(self) -> None:
        from unittest.mock import patch
        number = "DPSS.CO.PD.No.501/02.14.003/2019-20"
        with patch.object(self.search, "status", wraps=self.search.status) as lookup:
            result = self.context.lookup(f"Is {number} still in force?", [])
            lookup.assert_called_once_with(number)
        self.assertIn("superseded", result["answer"])
        self.assertEqual([c["chunk_id"] for c in result["citations"]], ["13761:81", "13761:94"])
        for citation in result["citations"]:
            self.assertEqual(citation["quote"], citation["text"])

    def test_historical_citation_is_replaced(self) -> None:
        result = self.context.check_citations({"answer": "old", "citations": [{"id": "11672"}]})
        self.assertIn("Superseded", result["answer"])
        self.assertIn("Cash Withdrawal Transactions", result["answer"])
        self.assertTrue(all(c["id"] == "13761" for c in result["citations"]))

    def test_unidentified_status_is_not_inferred_from_hits(self) -> None:
        hits = [dict(b, context="") for b in self.search.blocks if b["chunk_id"] == "13761:94"]
        self.context.enrich(hits)
        self.assertIn("stand repealed", hits[0]["context"])
        self.assertNotIn("stand repealed", hits[0]["text"])
        self.assertIsNone(self.context.lookup("Is circular ABC-UNKNOWN still valid?", hits))
