import unittest

import numpy as np

from niyam.chunks import corpus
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
        search = Search()
        source = corpus()
        by_id = {c["chunk_id"]: c for c in source}
        self.assertEqual(len(source), len(by_id))
        self.assertEqual(len({c["id"] for c in search.chunks}), 50)
        np.testing.assert_allclose(np.linalg.norm(search.vectors, axis=1), 1, atol=1e-5)
        self.assertEqual(search.query(" "), [])
        cases = {
            "How many free ATM transactions are allowed in metro cities?": "13761:38",
            "FCNR (B) swap facility death of depositor": "13786:7",
            "What is the new repo rate?": "13775:6",
            "Who can be a Business Correspondent for rural co-operative banks?": "13793:11",
        }
        for query, expected in cases.items():
            with self.subTest(query=query):
                hits = search.query(query, 3)
                self.assertIn(expected, [hit["chunk_id"] for hit in hits])
                for hit in hits:
                    hit.pop("score")
                    self.assertEqual(hit, by_id[hit["chunk_id"]])
