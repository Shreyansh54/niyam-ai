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
