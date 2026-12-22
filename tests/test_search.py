import unittest
from datetime import date
from pathlib import Path

import numpy as np

from niyam.chunks import LABEL, corpus
from niyam.search import INDEX, Search, fuse


class RetrievalTests(unittest.TestCase):
    def test_fusion(self) -> None:
        lexical = np.array([8, 6, 0])
        semantic = np.array([0, .7, .8])
        scores = fuse(lexical, semantic)
        self.assertEqual(max(scores, key=scores.get), 1)
        self.assertEqual(fuse(np.zeros(3), semantic), {2: 1/61, 1: 1/62})

    @unittest.skipUnless(INDEX.exists(), "Build the local index first")
    def test_snapshot(self) -> None:
        search = Search(rerank=False)
        source = corpus()
        by_id = {c["chunk_id"]: c for c in source}
        self.assertEqual(len(source), len(by_id))
        self.assertEqual(search.blocks, source)
        self.assertEqual(len({c["id"] for c in search.chunks}), 53)
        self.assertEqual({c["status"] for c in search.chunks}, {"current"})
        files = {p.stem: p.read_text().splitlines() for p in Path("data/processed/text").glob("*.txt")}
        self.assertEqual(len(files), 83)
        for c in source:
            lines = files[c["id"]][c["line_start"] - 1:c["line_end"]]
            self.assertEqual(c["text"], "\n".join(lines))
        np.testing.assert_allclose(np.linalg.norm(search.vectors, axis=1), 1, atol=1e-5)
        self.assertEqual(search.query(" "), [])
        cases = {
            "How often is periodic KYC updation required for high-risk customers?": "13141:428",
            "What is the minimum cooling-off period for a digital loan?": "13156:275",
            "Can small PPIs be used for cash withdrawal or funds transfer?": "12156:118",
            "How many free ATM transactions are allowed in metro cities?": "13761:38",
            "FCNR (B) swap facility death of depositor": "13786:7",
            "What is the new repo rate?": "13775:6",
        }
        for query, expected in cases.items():
            with self.subTest(query=query):
                hits = search.query(query, 3)
                self.assertIn(expected, [hit["chunk_id"] for hit in hits])
                for hit in hits:
                    hit.pop("score")
                    self.assertEqual(hit, by_id[hit["chunk_id"]])

    @unittest.skipUnless(INDEX.exists(), "Build the local index first")
    def test_business_correspondent_eligibility(self) -> None:
        query = "Who can be a Business Correspondent for rural co-operative banks?"
        search = Search(rerank=False)
        # The definition belongs in the candidate pool. Paragraph 42B is the
        # operative eligibility rule and leads into the list of exclusions.
        self.assertIn("13793:11", [hit["chunk_id"] for hit in search.query(query, 20)])
        search.rerank = True
        ranked = search.query(query, 3)
        self.assertIn("13793:30", [hit["chunk_id"] for hit in ranked])
        rule = next(hit for hit in ranked if hit["chunk_id"] == "13793:30")
        self.assertIn("a natural person, other than its own employees", rule["text"])
        self.assertIn("or a juridical person", rule["text"])

    def test_original_labels(self) -> None:
        for label in ["2.", "3(a)", "9.1", "(iv)", "a)", "219ZA.", "7A.4.1", "Annex I"]:
            self.assertEqual(LABEL.match(f"{label} Sample")[1], label)
        self.assertIsNone(LABEL.match("Unnumbered text"))

    @unittest.skipUnless(INDEX.exists(), "Build the local index first")
    def test_superseded_history(self) -> None:
        search = Search(rerank=False, include_superseded=True)
        self.assertEqual(len({c["id"] for c in search.chunks}), 83)
        hit = search.query("Domestic Money Transfer Relaxations monthly cap per remitter", 1)[0]
        self.assertEqual(hit["status"], "superseded")
        self.assertEqual(hit["id"], "6750")
        self.assertEqual(hit["superseded_by"][0]["new_id"], "13752")
        before = Search(date(2026, 11, 10), rerank=False)
        after = Search(date(2026, 11, 11), rerank=False)
        self.assertIn("6750", {c["id"] for c in before.chunks})
        self.assertNotIn("6750", {c["id"] for c in after.chunks})


class HeaderTests(unittest.TestCase):
    def test_nested_headings_remain_separate_from_evidence(self) -> None:
        from niyam.chunks import contextual_headers
        blocks = [
            dict(id="a", chunk_id=str(i), title="Rules", text=text, label=label, kind="p")
            for i, (label, text) in enumerate([
                ("", "Chapter III - Instruments"), ("9.1", "9.1 Small instruments"),
                ("(i)", "(i) With cash loading"), ("a.", "a. First rule."),
                ("(ii)", "(ii) Without cash loading"), ("a.", "a. Second rule."),
            ])
        ]
        headers = contextual_headers(blocks)
        self.assertIn("With cash loading", headers["3"])
        self.assertNotIn("With cash loading", headers["5"])
        self.assertIn("Without cash loading", headers["5"])
        self.assertEqual(blocks[5]["text"], "a. Second rule.")
