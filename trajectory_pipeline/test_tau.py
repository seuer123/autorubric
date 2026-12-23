"""Offline checks with a scripted customer and the pinned τ-bench database."""

import json
import unittest

from trajectory_pipeline import tau


class CustomerTests(unittest.TestCase):
    def test_nullable_and_optional_fields(self):
        schema = {"type": "object", "required": ["item"], "properties": {
            "item": {"type": ["string", "null"]}, "note": {"type": "string", "nullable": True}}}
        tau._check_value({"item": None}, schema)
        tau._check_value({"item": "x", "note": None}, schema)
        with self.assertRaises(ValueError):
            tau._check_value({"item": 1}, schema)

    def test_scenario_is_private_and_tools_are_separate(self):
        calls = []

        def customer(messages):
            calls.append(messages)
            return "Hello" if len(calls) == 1 else "###STOP###"

        task = tau._manifest("airline", 0, "Policy", {})
        env = tau.TauEnvironment(task, {}, "Private goal", {}, customer)
        self.assertEqual(env.start(), "Customer: Hello")
        self.assertNotIn("Private goal", env.prompt)
        self.assertIn("Private goal", calls[0][0]["content"])
        for action in [{"name": "respond"}, {"name": "respond", "arguments": {}},
                       {"name": "unknown", "arguments": {}}]:
            with self.assertRaises(ValueError):
                env.act(action)
        self.assertEqual(len(calls), 1)
        self.assertEqual(env.act({"name": "respond", "arguments": {"content": "Bye"}}),
                         ("Customer: ###STOP###", True))
        self.assertEqual(calls[1][-1], {"role": "user", "content": "Bye"})


@unittest.skipUnless(tau._source({}).is_dir(), "Set TAU_BENCH_DIR to the pinned checkout.")
class TauSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tasks = list(tau.prepare({}))

    def test_full_split_and_source_lock(self):
        ids = [task["id"] for task in self.tasks]
        expected = [f"tau-airline-{n}" for n in range(50)] + [f"tau-retail-{n}" for n in range(115)]
        self.assertEqual(ids, expected)
        for task in self.tasks:
            fields = set(task["payload"])
            self.assertEqual(fields, {"domain", "index", "revision"})
            self.assertNotIn('"instruction":', json.dumps(task))
        for change in [{"id": ids[1]}, {"policy": "changed"}, {"tools": []}]:
            with self.assertRaises(RuntimeError):
                with tau.open_env({**self.tasks[0], **change}, {}, lambda _: "Hi", 1):
                    self.fail("Accepted a mismatched manifest.")

    def test_retail_mutation_is_local_to_one_run(self):
        task = self.tasks[50]
        lookup = {"name": "get_user_details", "arguments": {"user_id": "yusuf_rossi_9620"}}
        update = {"name": "modify_user_address", "arguments": {
            "user_id": "yusuf_rossi_9620", "address1": "1 Test St", "address2": "",
            "city": "Test City", "state": "CA", "country": "USA", "zip": "12345",
        }}
        with tau.open_env(task, {}, lambda _: "Hi", 1) as env:
            env.start()
            initial = env.act(lookup)
            self.assertTrue(initial[0].startswith("Tool: {"))
            baseline = env.artifacts()
            self.assertEqual(set(baseline), {"database_sha256"})
            self.assertRegex(baseline["database_sha256"], r"^[0-9a-f]{64}$")
            invalid = {**update, "arguments": {**update["arguments"], "address1": []}}
            with self.assertRaises(ValueError):
                env.act(invalid)
            self.assertEqual(env.act(lookup), initial)
            receipt, _ = env.act(update)
            self.assertIn("1 Test St", env.act(lookup)[0])
            changed = env.artifacts()
            self.assertNotEqual(baseline, changed)
            self.assertEqual(len(env.conversation), 3)
        with tau.open_env(task, {}, lambda _: "Hi", 2) as env:
            env.start()
            self.assertEqual(env.act(lookup), initial)
            self.assertEqual(baseline, env.artifacts())
            env.act(update)
            self.assertEqual(changed, env.artifacts())
        record = {"job": {"task_id": task["id"]}, "artifacts": changed, "steps": [
            {"role": "user", "content": "Hello"},
            {"role": "assistant", "content": json.dumps(update),
             "tool_name": update["name"], "arguments": update["arguments"]},
            {"role": "tool", "content": receipt, "tool_name": update["name"]},
        ]}
        self.assertEqual(tau.verify_tool_replay(task, record, {}), 1)
        record["artifacts"] = baseline
        with self.assertRaisesRegex(ValueError, "database mismatch"):
            tau.verify_tool_replay(task, record, {})
        record["steps"][-1]["content"] = "Tool: wrong receipt"
        with self.assertRaisesRegex(ValueError, "replay mismatch"):
            tau.verify_tool_replay(task, record, {})

    def test_malformed_actions_cannot_write_data_or_end_session(self):
        with tau.open_env(self.tasks[0], {}, lambda _: "Hi", 1) as env:
            env.start()
            reservation_id = next(iter(env.data["reservations"]))
            user_id = next(iter(env.data["users"]))
            initial = env.artifacts()
            for name, args in [
                ("transfer_to_human_agents", {"summary": None}),
                ("send_certificate", {"user_id": user_id, "amount": True}),
                ("send_certificate", {"user_id": user_id, "amount": "55"}),
                ("update_reservation_passengers", {"reservation_id": reservation_id,
                                                   "passengers": [{"first_name": "Missing fields"}]}),
                ("update_reservation_flights", {"reservation_id": reservation_id,
                                                "flights": [], "cabin": "other", "payment_id": "a"}),
            ]:
                with self.subTest(name=name), self.assertRaises(ValueError):
                    env.act({"name": name, "arguments": args})
            self.assertEqual(env.artifacts(), initial)
            self.assertEqual(env.act({"name": "get_user_details", "arguments": {"user_id": "missing"}}),
                             ("Tool: Error: user not found", False))

    def test_airline_tool_and_transfer(self):
        with tau.open_env(self.tasks[0], {}, lambda _: "Hi", 1) as env:
            env.start()
            with self.assertRaises(ValueError):
                env.act({"name": "get_user_details", "arguments": {}})
            reply, done = env.act({"name": "list_all_airports", "arguments": {}})
            self.assertFalse(done)
            self.assertIn("JFK", reply)
            transfer = {"name": "transfer_to_human_agents", "arguments": {"summary": "Test"}}
            self.assertEqual(env.act(transfer), ("Tool: Transfer successful", True))
