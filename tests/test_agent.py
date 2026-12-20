import unittest
from unittest.mock import Mock, call

from niyam.agent import ABSTAIN, Claim, Draft, build_agent

HIT = {"chunk_id": "1:2", "text": "The test limit is 25 units.", "source_url": "local"}
CLAIM = Claim(sentence="The limit is 25 units.", chunk_id="1:2", quote=HIT["text"])


class AgentTests(unittest.TestCase):
    def test_citation_is_from_retrieval(self) -> None:
        model = Mock(return_value=Draft(claims=[CLAIM]))
        result = build_agent(lambda _: [HIT], model).invoke({"question": "Limit?"})
        self.assertEqual(result["answer"], "The limit is 25 units. [1:2]")
        self.assertEqual(result["citations"][0]["source_url"], "local")

    def test_rejects_unverified_claims(self) -> None:
        for change in ({"chunk_id": "1:3"}, {"quote": "A made up quotation."},
                       {"sentence": "The limit is 50 units."}):
            with self.subTest(change=change):
                draft = Draft(claims=[CLAIM.model_copy(update=change)])
                agent = build_agent(lambda _: [HIT], Mock(return_value=draft))
                result = agent.invoke({"question": "Limit?"})
                self.assertEqual(result["answer"], ABSTAIN)
                self.assertFalse(result["citations"])

    def test_no_results(self) -> None:
        model = Mock()
        result = build_agent(lambda _: [], model).invoke({"question": "Unknown?"})
        model.assert_not_called()
        self.assertEqual(result["answer"], ABSTAIN)

    def test_retry_is_bounded(self) -> None:
        retrieve = Mock(return_value=[HIT])
        model = Mock(return_value=Draft(claims=[], retry="another query"))
        result = build_agent(retrieve, model).invoke({"question": "Unknown?"})
        self.assertEqual(retrieve.call_args_list, [call("Unknown?"), call("another query")])
        self.assertEqual(result["answer"], ABSTAIN)

    def test_rate_names_cannot_be_swapped(self) -> None:
        hit = dict(HIT, text="The Bank Rate is 6.25 percent.")
        claim = Claim(sentence="The repo rate is 6.25 percent.", chunk_id="1:2",
                      quote=hit["text"])
        agent = build_agent(lambda _: [hit], Mock(return_value=Draft(claims=[claim])))
        self.assertEqual(agent.invoke({"question": "Repo rate?"})["answer"], ABSTAIN)

    def test_preserves_negation_and_competing_limits(self) -> None:
        for text in ("The swap would not be cancelled.",
                     "Three free in metro centres and five elsewhere."):
            with self.subTest(text=text):
                hit = dict(HIT, text=text)
                model = Mock(return_value=Draft(claims=[CLAIM]))
                result = build_agent(lambda _: [hit], model).invoke({"question": "Limit?"})
                self.assertEqual(result["answer"], f"{text} [1:2]")
                self.assertEqual(result["citations"][0]["quote"], text)
