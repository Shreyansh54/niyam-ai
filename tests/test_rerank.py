import unittest
from unittest.mock import Mock

from niyam.search import INDEX, Search


@unittest.skipUnless(INDEX.exists(), "Build the local index first")
class RerankTests(unittest.TestCase):
    def test_reranks_before_cutoff_and_preserves_metadata(self) -> None:
        search = Search(rerank=False)
        q = "Lead bank for North East Delhi"
        candidates = search.query(q, 20)
        search.rerank = True
        search.scorer = Mock()
        search.scorer.scores.return_value = list(range(20))
        hit = search.query(q, 1)[0]
        self.assertEqual(hit, dict(candidates[-1], score=19))
        passages = search.scorer.scores.call_args.args[1]
        self.assertTrue(any("Newly Assigned Lead Bank" in p and "366" in p for p in passages))
