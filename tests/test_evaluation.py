import unittest
from importlib.util import find_spec
from unittest.mock import Mock

from niyam.agent import ABSTAIN


@unittest.skipUnless(find_spec("ragas"), "Install the eval dependency group")
class EvaluationTests(unittest.TestCase):
    def setUp(self) -> None:
        from scripts.evaluate import score

        self.score = score
        self.case = dict(id="01", question="Q", reference="A", reference_ids="1:2")
        self.row = dict(id="01", question="Q", answer=ABSTAIN, citations=[], hits=["1:1", "1:2"])
        self.metric = Mock()

    def test_missed_answer_with_good_retrieval(self) -> None:
        scores = self.score(self.case, self.row, self.metric)
        self.assertFalse(scores["hit_at_1"])
        self.assertTrue(scores["hit_at_5"])
        self.assertEqual(scores["ragas_id_recall"], 1)
        self.assertEqual(scores["ragas_id_precision"], 0.5)
        self.assertFalse(scores["gold_citation"])
        self.assertNotIn("ragas_similarity_answered", scores)

    def test_unsupported_question(self) -> None:
        self.case.update(reference="", reference_ids="")
        self.assertEqual(self.score(self.case, self.row, self.metric), {"correct_abstention": True})
        self.row.update(answer="Unfounded")
        self.assertFalse(self.score(self.case, self.row, self.metric)["correct_abstention"])

    def test_wrong_citation_and_replay_mismatch(self) -> None:
        self.row.update(answer="A [1:1]", citations=["1:1"])
        self.assertFalse(self.score(self.case, self.row, self.metric)["gold_citation"])
        self.metric.score.assert_called_once_with(reference="A", response="A")
        self.row.update(question="Changed")
        with self.assertRaises(ValueError):
            self.score(self.case, self.row, self.metric)

    def test_id_precision_ignores_order_but_hit_at_one_changes(self) -> None:
        first = self.score(self.case, self.row, self.metric)
        self.row["hits"].reverse()
        second = self.score(self.case, self.row, self.metric)
        self.assertTrue(second["hit_at_1"])
        self.assertEqual(first["ragas_id_precision"], second["ragas_id_precision"])

    def test_partial_recall_and_last_attempt(self) -> None:
        self.case["reference_ids"] = "1:2 1:3"
        self.row["retrieval"] = [{"hits": ["1:2", "1:3"]}, {"hits": self.row["hits"]}]
        scores = self.score(self.case, self.row, self.metric)
        self.assertEqual(scores["ragas_id_recall"], 0.5)
        self.row["hits"] = self.row["retrieval"][0]["hits"]
        with self.assertRaisesRegex(ValueError, "final agent retrieval"):
            self.score(self.case, self.row, self.metric)

    def test_snapshot_questions_and_exact_evidence(self) -> None:
        from collections import Counter
        from pathlib import Path
        from types import SimpleNamespace

        from scripts.evaluate import questions, validate_sources

        # The local index is generated, so only run the snapshot check if available.
        if not Path("data/processed/index.npz").exists():
            self.skipTest("Requires the 83-document snapshot")
        import json
        import numpy as np

        with np.load("data/processed/index.npz") as data:
            blocks = json.loads(data["chunks"].item())
        cases = questions(SimpleNamespace(blocks=blocks, chunks=blocks))
        self.assertEqual(Counter(c["category"] for c in cases), {
            "kyc": 20, "digital_lending": 20, "ppi": 20, "current": 15,
            "supersession": 10, "unsupported": 10, "multi": 5,
        })
        self.assertEqual(len({case["question"] for case in cases}), 100)
        for case in cases:
            if case["category"] == "multi":
                self.assertGreaterEqual(len(set(case["reference_ids"].split())), 2)
            if case["category"] == "unsupported":
                self.assertEqual(case["reference"], ABSTAIN)
                self.assertFalse(case["reference_ids"])
        with self.assertRaisesRegex(ValueError, "Evidence mismatch"):
            validate_sources(dict(cases[0], evidence="altered"), {c["chunk_id"]: c for c in blocks})
