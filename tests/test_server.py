import os
from datetime import date
import unittest
from unittest.mock import Mock, patch

from niyam import tracing
from niyam.server import execute, server


class ServerTests(unittest.IsolatedAsyncioTestCase):
    async def test_tools_are_structured(self) -> None:
        tools = await server.list_tools()
        self.assertEqual({t.name for t in tools},
                         {"search_circulars", "ask_niyam", "circular_status"})
        for tool in tools:
            self.assertEqual(tool.outputSchema["type"], "object")

    @patch("niyam.server.snapshot")
    @patch("niyam.server.build_agent")
    @patch("niyam.tracing.client", return_value=None)
    async def test_ask_projects_public_fields(self, _client, build, snapshot) -> None:
        snapshot.return_value.as_of = date(2026, 1, 1)
        snapshot.return_value.blocks = [{"id": "1", "chunk_id": "1:2", "date": "2026-01-01"}]
        build.return_value.invoke.return_value = {
            "draft": "private", "answer": "answer", "citations": [], "hits": ["private"]
        }
        result = execute("ask", "question", None)
        self.assertEqual(result["answer"], "answer")
        self.assertNotIn("draft", result)
        self.assertNotIn("hits", result)


class TracingTests(unittest.TestCase):
    @patch.dict(os.environ, {}, clear=True)
    def test_disabled_without_opt_in(self) -> None:
        tracing.client.cache_clear()
        self.addCleanup(tracing.client.cache_clear)
        self.assertIsNone(tracing.client())

    @patch("niyam.tracing.client")
    def test_only_metadata_is_sent(self, client) -> None:
        result = {"answer": "private", "citations": [{"chunk_id": "1:2", "quote": "private"}]}
        self.assertIs(tracing.observe("ask", lambda: result), result)
        calls = str(client.mock_calls)
        self.assertIn("1:2", calls)
        self.assertNotIn("private", calls)

    @patch("niyam.tracing.client")
    def test_tracker_failure_does_not_repeat_work(self, client) -> None:
        client.return_value.start_observation.return_value.end.side_effect = RuntimeError()
        run = Mock(return_value={"hits": []})
        with self.assertLogs(level="WARNING"):
            self.assertEqual(tracing.observe("search", run), {"hits": []})
        run.assert_called_once()

    @patch("niyam.tracing.client")
    def test_errors_do_not_expose_input(self, client) -> None:
        with self.assertRaises(ValueError):
            tracing.observe("ask", Mock(side_effect=ValueError("private")))
        self.assertNotIn("private", str(client.mock_calls))
        client.return_value.start_observation.return_value.end.assert_called_once()
