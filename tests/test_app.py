"""Service, accounting and HTTP boundary tests; all model responses are mocked.

No test loads .env.local, reads the user's ledger, or contacts a model service.
The assertions validate software behavior, not the research hypothesis.
"""

import copy
import io
import json
import os
from concurrent.futures import ThreadPoolExecutor
from email.message import Message
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.model import DEFAULT_MODEL, MAX_PROJECT_USD, ModelClient  # noqa: E402
from lab.service import Lab, visible_task  # noqa: E402
from lab.store import Store  # noqa: E402
import server as http_app  # noqa: E402


TEST_KEY = "unit-test-placeholder-never-a-real-key"


def fixture_dataset():
    return json.loads((ROOT / "data" / "fixture_refund.json").read_text(encoding="utf-8"))


class MockResponse:
    def __init__(self, answer=None, *, usage=True):
        payload = {
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(answer or {"ok": True})}}],
        }
        if usage:
            payload["usage"] = {"prompt_tokens": 120, "completion_tokens": 45}
        self.raw = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, length):
        return self.raw[:length]


class IsolatedCase(unittest.TestCase):
    def setUp(self):
        # This prevents inherited real credentials or configuration from leaking
        # into a test, including when launched from a configured developer shell.
        self.env = mock.patch.dict(os.environ, {}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.transport_guard = mock.patch("lab.model.build_opener", side_effect=AssertionError("Real model transport forbidden in tests"))
        self.blocked_transport = self.transport_guard.start()
        self.addCleanup(self.transport_guard.stop)
        self.temporary = tempfile.TemporaryDirectory(prefix="rubric-app-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        (self.root / "data").mkdir()
        self.fixture_file = self.root / "data" / "fixture.json"
        self.fixture_file.write_text(json.dumps(fixture_dataset(), ensure_ascii=False), encoding="utf-8")
        self.lab = Lab(self.root, database=self.root / "test.sqlite3")
        self.task_id = "fixture-refund-v1"

    def allow_mock_model(self, answer=None, usage=True):
        os.environ["OPENAI_API_KEY"] = TEST_KEY
        opener = mock.Mock()
        opener.open.return_value = MockResponse(answer, usage=usage)
        patcher = mock.patch("lab.model.build_opener", return_value=opener)
        patcher.start()
        self.addCleanup(patcher.stop)
        return opener

    def public_task(self, identifier="public-test-v1"):
        task = copy.deepcopy(self.lab.task(self.task_id))
        task.update(id=identifier, split="dev", provenance={"kind": "public", "source_url": "https://example.org/test-only", "revision": "unit-test"})
        self.lab.import_data({"schema_version": 1, "tasks": [task]})
        return task

    def fixture_rubric(self):
        return self.lab.rubric(self.task_id, "relations", 100000, 0, "fixture")


class ServiceWorkflowTests(IsolatedCase):
    def test_fixture_generation_evaluation_export_is_complete_and_free(self):
        rubric = self.fixture_rubric()
        self.assertTrue(rubric["frozen"])
        self.assertEqual(rubric["mode"], "fixture")
        self.assertEqual(rubric["evidence_status"], "software_demo_only")
        self.assertTrue(rubric["selection"]["selected_ids"])
        queries = [trajectory for trajectory in self.lab.task(self.task_id)["trajectories"] if trajectory["role"] == "query"]
        runs = [self.lab.evaluate(self.task_id, rubric["id"], trajectory["id"], "fixture") for trajectory in queries]
        self.assertEqual(len(runs), 2)
        for trajectory, run in zip(queries, runs):
            self.assertEqual(len(run["judgments"]), len(rubric["criteria"]))
            allowed = {step["id"] for step in trajectory["steps"]}
            for judgment in run["judgments"]:
                self.assertTrue(set(judgment["evidence"]) <= allowed)
                self.assertIn(judgment["state"], {"satisfied", "violated", "na", "unknown"})
        exported = self.lab.export(self.task_id)
        self.assertEqual(exported["task"]["id"], self.task_id)
        self.assertEqual(len(exported["rubrics"]), 1)
        self.assertEqual(len(exported["runs"]), 2)
        self.assertEqual(len(exported["selections"]), 1)
        self.assertEqual(exported["calls"], [])
        self.assertEqual(self.lab.store.spent(), 0)
        self.blocked_transport.assert_not_called()

    def test_support_trajectory_cannot_be_scored(self):
        rubric = self.fixture_rubric()
        with self.assertRaisesRegex(ValueError, "query"):
            self.lab.evaluate(self.task_id, rubric["id"], "support-A", "fixture")
        self.assertEqual(self.lab.store.list("run"), [])

    def test_cross_task_rubric_is_rejected(self):
        rubric = self.fixture_rubric()
        other = self.public_task()
        with self.assertRaisesRegex(ValueError, "本任务"):
            self.lab.evaluate(other["id"], rubric["id"], "query-Q1", "fixture")

    def test_changed_task_version_cannot_use_frozen_rubric(self):
        rubric = self.fixture_rubric()
        dataset = json.loads(self.fixture_file.read_text(encoding="utf-8"))
        dataset["tasks"][0]["policy"] += " This is a changed task version."
        self.fixture_file.write_text(json.dumps(dataset, ensure_ascii=False), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "数据已变化"):
            self.lab.evaluate(self.task_id, rubric["id"], "query-Q1", "fixture")

    def test_unfrozen_rubric_is_rejected(self):
        rubric = self.fixture_rubric()
        rubric["frozen"] = False
        self.lab.store.put("rubric", rubric, replace=True)
        with self.assertRaisesRegex(ValueError, "冻结"):
            self.lab.evaluate(self.task_id, rubric["id"], "query-Q1", "fixture")

    def test_public_data_cannot_use_fixture_mode(self):
        task = self.public_task()
        with self.assertRaisesRegex(ValueError, "模式"):
            self.lab.rubric(task["id"], "rules", 100000, 0, "fixture")
        self.assertEqual(self.lab.store.list("rubric", task["id"]), [])
        self.blocked_transport.assert_not_called()

    def test_fixture_live_and_unknown_generation_modes_are_rejected(self):
        for mode in ("live", "offline", "", "unsupported"):
            with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, "模式"):
                self.lab.rubric(self.task_id, "rules", 100000, 0, mode)
        self.blocked_transport.assert_not_called()

    def test_mismatched_evaluation_mode_is_rejected(self):
        rubric = self.fixture_rubric()
        for mode in ("live", "offline", "unsupported"):
            with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, "模式"):
                self.lab.evaluate(self.task_id, rubric["id"], "query-Q1", mode)
        self.blocked_transport.assert_not_called()

    def test_import_cannot_overwrite_existing_task(self):
        with self.assertRaisesRegex(ValueError, "相同任务编号"):
            self.lab.import_data(fixture_dataset())

    def test_import_rejects_identical_support_and_query_records(self):
        task = copy.deepcopy(self.lab.task(self.task_id))
        task["id"] = "duplicate-import"
        support = next(item for item in task["trajectories"] if item["role"] == "support")
        duplicate = copy.deepcopy(support)
        duplicate.update(id="new-query", role="query")
        for index, step in enumerate(duplicate["steps"]):
            step["id"] = f"new-query-{index}"
        task["trajectories"].append(duplicate)
        with self.assertRaisesRegex(ValueError, "完全重复"):
            self.lab.import_data({"schema_version": 1, "tasks": [task]})

    def test_hidden_task_and_trajectory_metadata_are_excluded(self):
        task = copy.deepcopy(self.lab.task(self.task_id))
        for key in ("expected_actions", "reward", "hidden_reference", "user_instructions"):
            task[key] = "PRIVATE_REFERENCE_SENTINEL"
            for trajectory in task["trajectories"]:
                trajectory[key] = "PRIVATE_REFERENCE_SENTINEL"
        self.assertNotIn("PRIVATE_REFERENCE_SENTINEL", json.dumps(visible_task(task)))

    def test_live_public_generation_uses_mocked_model_and_excludes_query(self):
        task = self.public_task()
        criteria = [{
            "id": "C1", "requirement_id": "eligibility", "text": "检查可见政策", "source": task["policy"],
            "condition": "当动作发生", "evidence_needed": "可见事件",
            "decision_rules": {state: "依据可见证据判断" for state in ("satisfied", "violated", "na", "unknown")},
        }]
        costs = {"amount_usd": 0.001, "call_id": "mock-service-call", "cached": False}
        with mock.patch.object(self.lab.model, "complete", side_effect=[({"criteria": criteria}, costs), ({"criteria": criteria}, costs)]) as complete:
            rubric = self.lab.rubric(task["id"], "rules", 100000, 0, "live")
        self.assertTrue(rubric["frozen"])
        self.assertEqual(rubric["mode"], "live")
        self.assertEqual(complete.call_count, 2)
        serialized = json.dumps([call.args[1] for call in complete.call_args_list])
        for trajectory in task["trajectories"]:
            if trajectory["role"] == "query":
                self.assertNotIn(trajectory["id"], serialized)
        self.blocked_transport.assert_not_called()


class ModelSafetyAndCacheTests(IsolatedCase):
    def test_configured_budget_cannot_exceed_forty_dollars(self):
        os.environ["OPENAI_API_KEY"] = TEST_KEY
        for value in ("40", "40.1", "400", "1000000"):
            with self.subTest(value=value), mock.patch.dict(os.environ, {"RUBRIC_BUDGET_USD": value}):
                self.assertEqual(self.lab.model.config()["limit"], 40.0)
        self.assertEqual(MAX_PROJECT_USD, 40.0)
        with mock.patch.dict(os.environ, {"RUBRIC_BUDGET_USD": "7.5"}):
            self.assertEqual(self.lab.model.config()["limit"], 7.5)

    def test_invalid_budget_disables_model(self):
        os.environ["OPENAI_API_KEY"] = TEST_KEY
        for value in ("0", "-3", "nan", "inf", "not-a-number"):
            with self.subTest(value=value), mock.patch.dict(os.environ, {"RUBRIC_BUDGET_USD": value}):
                self.assertFalse(self.lab.model.config()["ready"])

    def test_missing_key_never_attempts_transport_or_reservation(self):
        self.assertFalse(self.lab.model.status()["live_configured"])
        with self.assertRaises(ValueError):
            self.lab.model.complete("test", {"safe": True}, "test", "task")
        self.blocked_transport.assert_not_called()
        self.assertEqual(self.lab.store.calls(), [])

    def test_unknown_model_is_rejected_without_transport(self):
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": TEST_KEY, "RUBRIC_MODEL": "unverified-expensive-model"}):
            self.assertFalse(self.lab.model.config()["ready"])
            with self.assertRaises(ValueError):
                self.lab.model.complete("test", {}, "test", "task")
        self.blocked_transport.assert_not_called()

    def test_arbitrary_or_confusing_endpoint_is_rejected(self):
        endpoints = [
            "https://example.org/v1", "http://api.openai.com/v1", "https://api.openai.com.evil.test/v1",
            "https://api.openai.com@evil.test/v1", "https://api.openai.com/v1?forward=1", "https://api.openai.com/v1#other",
        ]
        for endpoint in endpoints:
            with self.subTest(endpoint=endpoint), mock.patch.dict(os.environ, {"OPENAI_API_KEY": TEST_KEY, "RUBRIC_API_BASE": endpoint}):
                self.assertFalse(self.lab.model.config()["ready"])
                with self.assertRaises(ValueError):
                    self.lab.model.complete("test", {}, "test", "task")
        self.blocked_transport.assert_not_called()

    def test_verified_rates_cannot_be_overridden_by_environment(self):
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": TEST_KEY, "RUBRIC_INPUT_USD_PER_MILLION": "0.000001", "RUBRIC_OUTPUT_USD_PER_MILLION": "0.000001"}):
            config = self.lab.model.config()
        self.assertEqual(config["model"], DEFAULT_MODEL)
        self.assertEqual((config["input_rate"], config["output_rate"]), (0.75, 4.50))

    def test_cache_hit_does_not_call_transport_or_charge_again(self):
        opener = self.allow_mock_model({"answer": "mock response"})
        first, first_cost = self.lab.model.complete("test prompt", {"a": 1}, "test", "task")
        spent = self.lab.store.spent()
        second, second_cost = self.lab.model.complete("test prompt", {"a": 1}, "test", "task")
        self.assertEqual(first, second)
        self.assertEqual(opener.open.call_count, 1)
        self.assertGreater(first_cost["amount_usd"], 0)
        self.assertTrue(second_cost["cached"])
        self.assertEqual(second_cost["amount_usd"], 0)
        self.assertEqual(second_cost["original_amount_usd"], first_cost["amount_usd"])
        self.assertEqual(self.lab.store.spent(), spent)
        self.assertEqual(len(self.lab.store.calls()), 1)

    def test_repeat_id_makes_an_explicit_new_model_call(self):
        opener = self.allow_mock_model()
        self.lab.model.complete("test", {}, "phase", "task", repeat_id=0)
        self.lab.model.complete("test", {}, "phase", "task", repeat_id=1)
        self.assertEqual(opener.open.call_count, 2)
        self.assertEqual(len(self.lab.store.calls()), 2)

    def test_cache_is_scoped_to_task_and_phase(self):
        opener = self.allow_mock_model()
        for task, phase in (("task-a", "test-generation"), ("task-b", "test-generation"), ("task-a", "test-evaluation")):
            self.lab.model.complete("same prompt", {}, phase, task)
        self.assertEqual(opener.open.call_count, 3)

    def test_evaluation_transport_uses_strict_shape_and_preserves_raw(self):
        self.allow_mock_model({'judgments':{'C1':{'state':'satisfied','evidence':['e1'],'reason':'visible evidence'}}})
        answer,cost=self.lab.model.complete('evaluate',{'criteria':[{'id':'C1'}],'trajectory':{'steps':[{'id':'e1'}]}},'evaluation','test-task')
        request=self.lab.store.get('request',cost['call_id'])['request']
        self.assertEqual(request['response_format']['type'],'json_schema')
        self.assertTrue(request['response_format']['json_schema']['strict'])
        self.assertEqual(answer['judgments'][0]['criterion_id'],'C1')
        response=self.lab.store.get('response',cost['call_id'])['response']
        self.assertIsInstance(json.loads(response['choices'][0]['message']['content'])['judgments'],dict)

    def test_status_and_persisted_request_do_not_include_key(self):
        self.allow_mock_model()
        self.lab.model.complete("test", {}, "phase", "task")
        objects = {kind: self.lab.store.list(kind) for kind in ("request", "response", "completion")}
        text = json.dumps({"status": self.lab.model.status(), "calls": self.lab.store.calls(), "objects": objects})
        self.assertNotIn(TEST_KEY, text)
        self.assertNotIn("Authorization", text)

    def test_no_usage_response_keeps_conservative_reserved_charge(self):
        self.allow_mock_model(usage=False)
        _, cost = self.lab.model.complete("test", {}, "phase", "task")
        self.assertFalse(cost["usage_reported"])
        self.assertEqual(cost["billing_basis"], "conservative_reservation")
        self.assertGreater(cost["amount_usd"], 0)
        self.assertEqual(self.lab.store.spent(), cost["amount_usd"])

    def test_budget_rejection_happens_before_transport(self):
        opener = self.allow_mock_model()
        # The model client additionally retains a $1 margin below the $40 cap.
        self.lab.store.reserve("existing", "prior", "task", "prior-hash", 39, 40)
        with self.assertRaisesRegex(ValueError, "预算"):
            self.lab.model.complete("test", {}, "phase", "task")
        opener.open.assert_not_called()
        self.assertEqual(self.lab.store.spent(), 39)

    def test_bad_output_limit_does_not_reserve_budget(self):
        os.environ["OPENAI_API_KEY"] = TEST_KEY
        for value in (0, -1, 16001, True, "100"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.lab.model.complete("test", {}, "phase", "task", max_output=value)
        self.assertEqual(self.lab.store.calls(), [])
        self.blocked_transport.assert_not_called()


class StoreConcurrencyTests(IsolatedCase):
    def test_parallel_reservations_cannot_exceed_shared_limit(self):
        barrier = threading.Barrier(8)

        def reserve(index):
            barrier.wait(timeout=5)
            try:
                self.lab.store.reserve(f"parallel-{index}", "test", "task", f"hash-{index}", 10, 40)
                return True
            except ValueError:
                return False

        with ThreadPoolExecutor(max_workers=8) as workers:
            results = list(workers.map(reserve, range(8)))
        self.assertEqual(sum(results), 4)
        self.assertEqual(self.lab.store.spent(), 40)
        self.assertEqual(len(self.lab.store.calls()), 4)

    def test_new_store_instance_observes_existing_reservations(self):
        self.lab.store.reserve("one", "test", "task", "hash", 30, 40)
        other = Store(self.root / "test.sqlite3")
        with self.assertRaises(ValueError):
            other.reserve("two", "test", "task", "hash2", 11, 40)
        self.assertEqual(other.spent(), 30)


class HttpBoundaryTests(IsolatedCase):
    def handler(self, path, body=None, headers=None):
        # Exercise handler routing without binding a port or opening a socket.
        handler = http_app.Handler.__new__(http_app.Handler)
        handler.server = mock.Mock(server_address=("127.0.0.1", 8765), lab=self.lab)
        handler.path = path
        handler.headers = Message()
        values = {"Host": "127.0.0.1:8765"}
        raw = json.dumps(body).encode("utf-8") if body is not None else b""
        if body is not None:
            values.update({"Content-Type": "application/json", "Content-Length": str(len(raw))})
        values.update(headers or {})
        for key, value in values.items():
            handler.headers[key] = value
        handler.rfile = io.BytesIO(raw)
        handler.respond = mock.Mock()
        return handler

    def test_status_without_key_has_no_secret_or_network_call(self):
        handler = self.handler("/api/status")
        handler.do_GET()
        payload = handler.respond.call_args.args[0]
        self.assertFalse(payload["live_configured"])
        self.assertEqual(payload["budget_usd"], 40)
        self.assertNotIn("key", payload)
        self.blocked_transport.assert_not_called()

    def test_nonlocal_host_rejected(self):
        handler = self.handler("/api/tasks", headers={"Host": "example.org:8765"})
        handler.do_GET()
        self.assertEqual(handler.respond.call_args.args[1], 403)

    def test_cross_origin_post_rejected_before_import(self):
        handler = self.handler("/api/import", fixture_dataset(), {"Origin": "https://evil.test"})
        with mock.patch.object(self.lab, "import_data") as imported:
            handler.do_POST()
        self.assertEqual(handler.respond.call_args.args[1], 403)
        imported.assert_not_called()

    def test_non_json_post_rejected(self):
        handler = self.handler("/api/import", {}, {"Content-Type": "text/plain"})
        handler.do_POST()
        self.assertEqual(handler.respond.call_args.args[1], 415)

    def test_invalid_mode_returns_actionable_json_error(self):
        handler = self.handler("/api/rubrics", {"task_id": self.task_id, "method": "rules", "budget": 100000, "mode": "offline"})
        handler.do_POST()
        payload, status = handler.respond.call_args.args[:2]
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"], "invalid_request")
        self.assertTrue(payload["message"])
        self.blocked_transport.assert_not_called()

    def test_static_entry_references_valid_routes(self):
        # Read public frontend assets only; never local credential files.
        html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
        self.assertIn('src="/app.js"', html)
        self.assertIn('href="/style.css"', html)
        for path in ("/", "/app.js", "/style.css"):
            with self.subTest(path=path):
                handler = self.handler(path)
                handler.do_GET()
                payload = handler.respond.call_args.args[0]
                self.assertIsInstance(payload, bytes)
                self.assertTrue(payload)


if __name__ == "__main__":
    unittest.main()
