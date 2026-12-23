"""Offline research routes must neither call models nor touch the live ledger."""
import io
import json
from email.message import Message
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server


class ResearchRoutes(unittest.TestCase):
    def handler(self, path, body=None, origin=None):
        handler = server.Handler.__new__(server.Handler)
        handler.server = mock.Mock(server_address=("127.0.0.1", 8765), lab=mock.Mock())
        handler.path = path
        handler.headers = Message()
        handler.headers["Host"] = "127.0.0.1:8765"
        raw = b"" if body is None else json.dumps(body).encode()
        if body is not None:
            handler.headers["Content-Type"] = "application/json"
            handler.headers["Content-Length"] = str(len(raw))
        if origin:
            handler.headers["Origin"] = origin
        handler.rfile = io.BytesIO(raw)
        handler.respond = mock.Mock()
        return handler

    def test_web_pilot_loads_compact_frozen_evidence_without_models(self):
        handler = self.handler("/api/web-pilot")
        handler.do_GET()
        result, = handler.respond.call_args.args
        self.assertEqual(handler.server.lab.mock_calls, [])
        self.assertEqual([task["id"] for task in result["tasks"]], ["webarena.24", "webarena.40"])
        self.assertEqual(set(result["by_method"]), {"strong", "scoped"})
        for task in result["tasks"]:
            self.assertEqual([row["id"] for row in task["roles"]], ["S1", "S2", "Q1", "Q2"])
            self.assertEqual([row["id"] for row in task["queries"]], ["Q1", "Q2"])
            for row in task["queries"]:
                self.assertEqual({j["method"] for j in row["judgments"]}, {"strong", "scoped"})
                self.assertIn("事件 0", row["excerpt"])
                self.assertGreater(row["reference_count"], 0)
        self.assertLess(len(json.dumps(result, ensure_ascii=False).encode()), 40_000)

    def test_overview_contains_fixture_and_no_query_reference_labels(self):
        handler = self.handler("/api/research")
        with mock.patch("lab.model.ModelClient.complete", side_effect=AssertionError("model forbidden")):
            handler.do_GET()
        result = handler.respond.call_args.args[0]
        self.assertEqual(result["thesis_title"], "基于执行轨迹的智能体评测准则生成方法设计与实现")
        self.assertIn("人工", result["prototype"]["notice"])
        self.assertTrue(result["prototype"]["supports"])
        self.assertTrue(all("expected" not in row for row in result["prototype"]["queries"]))
        self.assertEqual(handler.server.lab.mock_calls, [])

    def test_probe_can_show_ambiguity_without_live_calls_or_database(self):
        handler = self.handler("/api/research/probe", {"selection_budget": 0})
        with mock.patch("lab.model.ModelClient.complete", side_effect=AssertionError("model forbidden")):
            handler.do_POST()
        result = handler.respond.call_args.args[0]
        self.assertEqual(result["mode"], "fixture")
        self.assertTrue(result["generation"]["ambiguity"])
        self.assertEqual(result["api_calls"], 0)
        self.assertEqual(result["cost_usd"], 0)
        self.assertEqual(handler.server.lab.mock_calls, [])

    def test_probe_rejects_query_ids_and_invalid_budgets(self):
        for body in ({"support_ids": ["Q1"]}, {"selection_budget": -1}, {"selection_budget": True}):
            with self.subTest(body=body):
                handler = self.handler("/api/research/probe", body)
                handler.do_POST()
                self.assertEqual(handler.respond.call_args.args[1], 400)
                self.assertEqual(handler.server.lab.mock_calls, [])

    def test_probe_retains_local_origin_boundary(self):
        handler = self.handler("/api/research/probe", {}, "https://example.com")
        with mock.patch("lab.boundary.run_boundary_probe") as probe:
            handler.do_POST()
        self.assertEqual(handler.respond.call_args.args[1], 403)
        probe.assert_not_called()


if __name__ == "__main__":
    unittest.main()
