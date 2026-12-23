import unittest
from unittest.mock import Mock, call

from niyam.agent import ABSTAIN, Claim, Draft, build_agent

HIT = {"score": 3.0, "chunk_id": "1:2", "text": "The test limit is 25 units.", "source_url": "local"}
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

    def test_each_claim_has_its_own_verified_source(self) -> None:
        other = dict(HIT, chunk_id="2:7", text="The second cap is 80 units.")
        second = Claim(sentence="The cap is 80 units.", quote=other["text"], chunk_id="2:7")
        claims = [CLAIM, second, CLAIM, CLAIM.model_copy(update={"chunk_id": "9:9"}),
                  second.model_copy(update={"sentence": "The cap is 90 units."})]
        agent = build_agent(lambda _: [HIT, other], Mock(return_value=Draft(claims=claims)))
        result = agent.invoke({"question": "Both limits?"})
        self.assertEqual(result["answer"], "The limit is 25 units. [1:2]\nThe cap is 80 units. [2:7]")
        self.assertEqual([c["quote"] for c in result["citations"]], [HIT["text"], other["text"]])

    def test_crossed_quotes_are_rejected(self) -> None:
        other = dict(HIT, chunk_id="1:3", text="The second cap is 80 units.")
        draft = Draft(claims=[CLAIM.model_copy(update={"quote": other["text"]}),
                              CLAIM.model_copy(update={"chunk_id": "1:3"})])
        result = build_agent(lambda _: [HIT, other], Mock(return_value=draft)).invoke({"question": "Both?"})
        self.assertEqual(result["answer"], ABSTAIN)

    def test_gate_refuses_before_generation(self) -> None:
        model = Mock()
        hits = [dict(HIT, score=2.75)] * 4 + [dict(HIT, score=-3.49)]
        result = build_agent(lambda _: hits, model).invoke({"question": "Unknown?"})
        model.assert_not_called()
        self.assertEqual(result["answer"], ABSTAIN)
        self.assertTrue(result["gate_blocked"])
        self.assertEqual(result["attempts"], 1)
        self.assertFalse(result["citations"])

    def test_gate_applies_on_retry(self) -> None:
        model = Mock(return_value=Draft(claims=[], retry="try again"))
        retrieve = Mock(side_effect=[[HIT], [dict(HIT, score=-8)]])
        result = build_agent(retrieve, model).invoke({"question": "Limit?"})
        self.assertEqual(model.call_count, 1)
        self.assertEqual(result["answer"], ABSTAIN)
        self.assertTrue(result["gate_blocked"])

    def test_gate_boundary_and_missing_evidence(self) -> None:
        from niyam.gate import THRESHOLD, allow_generation
        self.assertTrue(allow_generation([dict(HIT, score=THRESHOLD)] * 5))
        self.assertFalse(allow_generation([dict(HIT, score=THRESHOLD - .01)] * 5))
        self.assertFalse(allow_generation([]))
