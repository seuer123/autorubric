"""Offline integration checks for the server handoff, using scripted model responses."""

from contextlib import contextmanager, redirect_stdout, redirect_stderr
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import BytesIO, StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import Mock, patch

from trajectory_pipeline import audit, protocol, tau
from trajectory_pipeline.__main__ import main
from trajectory_pipeline.client import Budget, Chat, RequestError
from trajectory_pipeline.merge import execution_signature, trajectory
from trajectory_pipeline.protocol import digest, read, write


class ScriptedServer(BaseHTTPRequestHandler):
    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append((self.path, request))
        if self.server.fail:
            self.send_error(503)
            return
        model = request["model"]
        if model == "customer":
            reply = "Can you help?" if len(request["messages"]) == 2 else "###STOP###"
        else:
            reply = json.dumps({"name": "respond", "arguments": {
                "content": f"Script for {model} run {request.get('seed')}"}})
        payload = dict(model=model, choices=[{"finish_reason": "stop", "message": {"content": reply}}])
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(payload).encode())

    def log_message(self, *args):
        pass


@contextmanager
def scripted_env(task, options, simulator, seed):
    yield tau.TauEnvironment(task, {}, "private test scenario", {}, simulator)


class PipelineTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        http = HTTPServer(("127.0.0.1", 0), ScriptedServer)
        http.requests = []
        http.fail = False
        self.http = http
        thread = Thread(target=http.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        self.plan = {
            "seed": 518, "limits": {"tau": {"max_steps": 3, "context_chars": 8000, "max_tokens": 256}},
            "simulator": {"model": "customer", "temperature": 0},
            "models": {
                "first": {"model": "actor1", "temperature": 0.6, "send_seed": True,
                          "role": "support", "repeats": 2},
                "second": {"model": "actor2", "temperature": 0.6, "role": "support"},
                "held": {"model": "actor3", "temperature": 0.6, "role": "query"},
            },
        }
        self.endpoint = dict(base_url=f"http://127.0.0.1:{http.server_port}/v1")
        self.worker = self.root / "worker.json"
        write(self.worker, dict(connections=dict(local=self.endpoint, simulator=self.endpoint)))
        write(self.root / "plan.json", self.plan)
        tasks = [tau._manifest("airline", i, "policy", {}) for i in range(2)]
        write(self.root / "tau.json", dict(domain="tau", tasks=tasks, sha256=digest(tasks)))
        self.common = ["--domain", "tau", "--data", str(self.root), "--plan", str(self.root / "plan.json")]
        for mock in [patch.dict(protocol.COUNTS, {"tau": 2}), patch.object(tau, "open_env", scripted_env),
                     redirect_stdout(StringIO()), redirect_stderr(StringIO())]:
            mock.__enter__()
            self.addCleanup(mock.__exit__, None, None, None)

    def collect(self, model, *extra):
        return main(["run", *self.common, "--worker", str(self.worker), "--out", str(self.root / model),
                     "--model", model, "--shard", "0/2", *extra])

    def merge(self, out, *extra):
        args = ["merge", *self.common, "--out", str(self.root / out), *extra]
        return main(args + [str(self.root / m) for m in ("first", "second", "held")])

    def test_handoff_resume_and_panels(self):
        self.assertEqual(self.collect("first", "--repeat", "1"), 0)
        self.assertEqual(len(self.http.requests), 3)
        for model in ("first", "second", "held"):
            self.assertEqual(self.collect(model), 0)
        self.assertEqual(self.collect("first"), 0)
        self.assertEqual(len(self.http.requests), 12)
        for path, payload in self.http.requests:
            self.assertEqual(path, "/v1/chat/completions")
            self.assertEqual("private test scenario" in json.dumps(payload), payload["model"] == "customer")
        for panel, models in [("multi", ["actor1", "actor2"]), ("first", ["actor1", "actor1"])]:
            out = f"export-{panel}"
            self.assertEqual(self.merge(out, "--panel", panel), 0)
            summary = read(self.root / out / "summary.json")
            self.assertEqual((summary["records"], summary["missing"], summary["exported"]), (4, 4, 1))
            data = read(self.root / out / "visible" / "tau-0000.json")
            self.assertNotIn("private test scenario", json.dumps(data))
            traces = data["tasks"][0]["trajectories"]
            self.assertEqual([t["model"] for t in traces], models + ["actor3"])
            self.assertEqual([t["role"] for t in traces], ["support", "support", "query"])
        result = next((self.root / "first" / "records").glob("*.json"))
        changed = read(result)
        changed["status"] = "step_limit"
        write(result, changed)
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.collect("first")

    def test_readonly_audit_replays_without_a_model(self):
        self.assertEqual(self.collect("second"), 0)
        source = self.root / "second"
        self.http.fail = True
        report = audit.check_worker(source, self.plan, self.root, {})
        self.assertEqual(report["checked"]["finished"], 1)
        self.assertEqual(report["alerts"], {})
        self.assertEqual(len(self.http.requests), 3)
        path = next((source / "records").glob("*.json"))
        item = read(path)
        item.pop("sha256")
        item["artifacts"]["database_sha256"] = "different state"
        write(path, dict(item, sha256=digest(item)))
        with self.assertRaisesRegex(ValueError, "Replay mismatch"):
            audit.check_worker(source, self.plan, self.root, {})

    def test_audit_tracks_unresolved_jobs_and_incomplete_customer(self):
        source = self.root / "first"
        self.assertEqual(self.collect("first", "--repeat", "1"), 0)
        self.http.fail = True
        self.assertEqual(self.collect("first"), 1)
        report = audit.check_worker(source, self.plan, self.root, {})
        self.assertEqual(report["unresolved_failures"], ["tau-0000-first-2"])
        self.http.fail = False
        self.assertEqual(self.collect("first"), 0)
        self.assertEqual(audit.check_worker(source, self.plan, self.root, {})["unresolved_failures"], [])
        path = next((source / "records").glob("*.json"))
        item = read(path)
        item.pop("sha256")
        item["simulator_calls"][0].update(incomplete=True, finish="length")
        write(path, dict(item, sha256=digest(item)))
        with self.assertRaisesRegex(ValueError, "incomplete customer"):
            audit.check_worker(source, self.plan, self.root, {})

    def test_audit_catches_loop_and_bad_exit_receipt(self):
        event = dict(role="assistant", content='{"action":"bash","command":"ls"}',
                     tool_name="bash", arguments={"command": "ls"})
        receipt = dict(role="tool", tool_name="bash", content="Exit code: 0\nfile")
        item = dict(steps=[{}, event, receipt, event, receipt], calls=[{}, {}],
                    invalid_actions=0, status="step_limit", dropped_pairs=[0, 0],
                    artifacts=dict(model_patch=""))
        self.assertEqual(audit.inspect_episode(item, "coding"),
                         ["empty_patch", "repeated_action_and_observation", "step_limit"])
        receipt["content"] = "file"
        with self.assertRaisesRegex(ValueError, "exit code"):
            audit.inspect_episode(item, "coding")

    def test_failed_call_is_rerunnable(self):
        self.http.fail = True
        self.assertEqual(self.collect("held"), 1)
        self.assertFalse((self.root / "held" / "records").exists())
        self.http.fail = False
        self.assertEqual(self.collect("held"), 0)
        self.assertEqual(len(self.http.requests), 4)

    def test_duplicates_are_quarantined(self):
        self.plan["models"]["first"]["send_seed"] = False
        write(self.root / "plan.json", self.plan)
        for model in ("first", "second", "held"):
            self.collect(model)
        self.merge("dups", "--panel", "first")
        summary = read(self.root / "dups" / "summary.json")
        self.assertIn("tau-airline-0", summary["duplicates"])
        self.assertEqual(summary["exported"], 0)

    def test_action_formatting_does_not_create_diversity(self):
        a = [{"role": "assistant", "content": '{"name":"lookup","arguments":{"id":1}}'}]
        b = [{"role": "assistant", "content": '```json\n{"arguments": {"id": 1}, "name": "lookup"}\n```'}]
        self.assertEqual(execution_signature(a), execution_signature(b))
        with self.assertRaises(ValueError):
            protocol.action_json('{"name":"lookup","arguments":{"id":1,"id":2}}')

    def test_incomplete_replies_and_wrong_models(self):
        spec = self.plan["models"]["held"]
        chat = Chat("held", spec, self.endpoint, Budget(self.root, 0), 256)

        def response(content, finish="stop", model="actor3"):
            choice = {"message": {"content": content}, "finish_reason": finish}
            buf = BytesIO(json.dumps({"model": model, "choices": [choice]}).encode())
            chat.opener.open = Mock(return_value=buf)
            return chat.complete([], "trial", 0)

        for model in ("wrong", None):
            with self.assertRaises(RequestError):
                response("{}", model=model)
        for text in ("<think>private", "<think>private</think>", '{"action":"stop"}'):
            visible = response(text, "length")
            self.assertNotIn("private", visible)
            self.assertTrue(chat.calls[-1]["incomplete"])
            with self.assertRaises(ValueError):
                protocol.action_json(visible)
        self.assertEqual(response("<think>private</think> {}"), "{}")
        chat.name = "simulator"
        with self.assertRaises(RequestError):
            response("###STOP###", "length")

    def assert_review(self, expected):
        for model in ("first", "second"):
            self.assertEqual(self.collect(model), 0)
        self.assertEqual(self.merge("review"), 0)
        summary = read(self.root / "review" / "summary.json")
        self.assertEqual(list(summary["review"].values()), [expected])
        self.assertEqual(summary["exported"], 0)
        self.assertTrue(list((self.root / "held" / "records").glob("*.json")))

    def test_all_invalid_stays_for_review(self):
        with patch.object(protocol, "action_json", side_effect=ValueError):
            self.assertEqual(self.collect("held"), 0)
        self.assert_review("no_valid_action")

    def test_overlong_receipt_preserved_for_review(self):
        with patch.object(tau.TauEnvironment, "act", return_value=("X" * 9000, False)):
            self.assertEqual(self.collect("held"), 0)
        self.assert_review("context_limit")
        item = read(next((self.root / "held" / "records").glob("*.json")))
        self.assertEqual(item["steps"][-1]["content"], "X" * 9000)

    def test_qwen_endpoint_thinking_switch(self):
        local = dict(model="Qwen/Qwen4-35B-A3B", temperature=0.6, enable_thinking=False)
        cloud = dict(model="test-cloud", temperature=0.6, api="dashscope", enable_thinking=False)
        for spec in (local, cloud):
            chat = Chat("actor", spec, self.endpoint, Budget(self.root, 0), 256)
            chat.complete([], "trial", 101)
            _, payload = self.http.requests[-1]
            if spec is cloud:
                self.assertIs(payload["enable_thinking"], False)
                self.assertNotIn("chat_template_kwargs", payload)
                self.assertNotIn("seed", payload)
            else:
                self.assertEqual(payload["chat_template_kwargs"], {"enable_thinking": False})
                self.assertNotIn("enable_thinking", payload)

    def test_budget_is_cumulative(self):
        connection = dict(self.endpoint, reserve_usd=0.1)
        spec = self.plan["models"]["held"]
        for i in range(2):
            chat = Chat("held", spec, connection, Budget(self.root, 0.1), 256)
            if i == 0:
                chat.complete([], "job", 0)
            else:
                with self.assertRaises(RequestError):
                    chat.complete([], "job", 0)
        self.assertEqual(len(self.http.requests), 1)
        with self.assertRaises(ValueError):
            Chat("api", spec, {"base_url": "https://example.com/v1"}, Budget(self.root, 0), 256)

    def test_shared_plans_and_context(self):
        self.plan["models"]["held"]["model"] = "actor1"
        with self.assertRaises(ValueError):
            protocol.Study("tau", self.plan, read(self.root / "tau.json"))
        messages = [{"content": str(i)} for i in range(8)]
        window, dropped = protocol.transcript(messages, 4)
        self.assertEqual(window, messages[:2] + messages[-2:])
        self.assertEqual(dropped, 2)

    def test_patch_is_visible(self):
        item = dict(job=dict(id="id", model="m", role="query", alias="held", repeat=1, seed=1, study="s"),
                    steps=[], status="finished", prompt_sha256="hash", artifacts={"model_patch": "diff"})
        self.assertEqual(trajectory(item)["steps"][-1]["content"], "diff")
