"""Concurrent mock calls only, using a temporary shared SQLite budget ledger."""

import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import threading
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("parallel_pilot", ROOT / "scripts/run_parallel_pilot.py")
parallel = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(parallel)
pilot = parallel.pilot
from lab.store import Store


def task(tid, split):
    return {"id": tid, "title": "Mock only", "domain": "test", "split": split,
            "goal": "Visible mock request", "policy": "Mock policy", "tools": [],
            "provenance": {"kind": "public", "version_alignment": "verified"},
            "requirements": [{"id": "R1", "text": "Mock", "source": "Mock policy", "condition": "always", "evidence_needed": "event", "allowed_paths": []}],
            "trajectories": [{"id": tid + "-s", "role": "support", "model": "mock",
                "steps": [{"id": "e1", "role": "assistant", "content": "Mock support"}],
                "features": {"R1": {"state": "satisfied", "evidence": ["e1"], "path": ""}}},
                {"id": tid + "-q", "role": "query", "model": "mock", "features": {},
                 "steps": [{"id": "q1", "role": "assistant", "content": "Mock query"}]}]}


class MockModel:
    def config(self):
        return {"model": "mock-model", "base": "https://example.invalid"}


class SharedLab:
    def __init__(self, root, shared):
        self.root, self.shared = root, shared
        self.store, self.model = Store(root / "var/lab.sqlite3"), MockModel()

    def tasks(self):
        return copy.deepcopy(self.shared["tasks"])

    def task(self, tid):
        return self.tasks()[tid]

    def charge(self, tid, phase):
        if self.shared.get("before_call"):
            self.shared["before_call"]()
        cid = "mock-" + uuid.uuid4().hex
        self.store.reserve(cid, phase, tid, "mock-hash", .1, self.shared["limit"])
        self.store.settle(cid, .1, "complete", {"input_tokens": 1, "output_tokens": 1})
        with self.shared["lock"]:
            self.shared["invocations"].append((tid, phase))
        return {"call_id": cid, "amount_usd": .1}

    def annotate(self, tid):
        raise AssertionError("Already-ready mock tasks must not need annotation")

    def rubric(self, tid, method, budget, seed, mode, repeat_id=0, experiment_id=None, config=None):
        cost = self.charge(tid, "rubric_generation")
        if tid in self.shared["fail_generation"]:
            raise ValueError("Intentional mock failure after a charged call")
        value = {"id": "rubric-" + uuid.uuid4().hex, "task_id": tid, "method": method,
                 "experiment_id": experiment_id, "repeat_id": repeat_id, "cost": cost}
        return self.store.put("rubric", value)

    def evaluate(self, tid, rid, qid, mode):
        cost = self.charge(tid, "evaluation")
        rubric = self.store.get("rubric", rid)
        return self.store.put("run", {"id": "run-" + uuid.uuid4().hex, "task_id": tid,
            "trajectory_id": qid, "experiment_id": rubric["experiment_id"], "cost": cost})


class ParallelTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        for name in pilot.CODE_FILES:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("Mock frozen implementation " + name)
        self.shared = {"tasks": {"dev-1": task("dev-1", "dev"), "test-1": task("test-1", "test"), "test-2": task("test-2", "test")},
                       "limit": 10, "invocations": [], "lock": threading.Lock(), "fail_generation": set()}
        self.lab = SharedLab(self.root, self.shared)
        self.freeze = pilot.build_freeze(self.lab, self.root, methods=["rules"], budget_ratio=.6)

    def tearDown(self):
        self.temp.cleanup()

    def execute(self, **kwargs):
        return parallel.run_parallel(self.lab, self.root, freeze=self.freeze, workers=kwargs.pop("workers", 2),
            lab_factory=lambda: SharedLab(self.root, self.shared), progress=lambda _: None, **kwargs)

    def test_registration_precedes_calls_and_artifacts_use_master_group(self):
        plan = parallel.build_master_plan(self.lab, self.root, freeze=self.freeze)
        master_path = self.root / "experiments" / plan["experiment_id"] / "manifest.json"
        def check_registered():
            master = pilot.read_json(master_path)
            self.assertEqual(set(master["tasks"]), {"test-1", "test-2"})
            self.assertEqual(set(master["shards"]), {"test-1", "test-2"})
            for tid, registration in master["shards"].items():
                child = pilot.read_json(self.root / registration["child_manifest"])
                self.assertEqual(child["plan"]["task_ids"], [tid])
                self.assertEqual(child["plan"]["expected_groups"], plan["expected_groups"])
                self.assertEqual(set(child["tasks"][tid]["methods"]["rules"]["evaluations"]), {tid + "-q"})
        self.shared["before_call"] = check_registered
        result = self.execute()
        self.assertEqual(len(result["cost_report"]["per_task_method"]), 2)
        for kind in ("rubric", "run"):
            rows = self.lab.store.list(kind)
            self.assertEqual(len(rows), 2)
            self.assertTrue(all(row["experiment_id"] == plan["experiment_id"] for row in rows))
        self.assertAlmostEqual(result["cost_report"]["incremental_payment_estimate"]["known_ledger_amount_usd"], .4)

    def test_budget_is_shared_between_worker_labs(self):
        self.shared["limit"] = .25
        result = self.execute(workers=4)
        self.assertLessEqual(self.lab.store.spent(), .25)
        self.assertEqual(len(self.lab.store.calls()), 2)
        self.assertEqual(len(result["tasks"]), 2)
        self.assertTrue(any(item["methods"]["rules"]["status"] != "complete" for item in result["tasks"].values()))

    def test_resume_does_not_retry_failed_stage_or_change_plan_with_workers(self):
        self.shared["fail_generation"] = {"test-1"}
        first = self.execute(workers=2)
        calls = len(self.lab.store.calls())
        self.shared["fail_generation"].clear()
        resumed = self.execute(workers=1)
        self.assertEqual(len(self.lab.store.calls()), calls)
        self.assertEqual(first["plan"], resumed["plan"])
        self.assertEqual(resumed["tasks"]["test-1"]["methods"]["rules"]["generation"]["status"], "failed")
        self.assertEqual(resumed["tasks"]["test-1"]["methods"]["rules"]["status"], "failed_generation")
        self.assertEqual(len(resumed["execution_invocations"]), 2)

    def test_code_source_and_protocol_mismatch_block_before_calls(self):
        self.shared["tasks"]["test-2"]["policy"] += " changed"
        with self.assertRaisesRegex(ValueError, "source"):
            self.execute()
        self.assertEqual(self.lab.store.calls(), [])
        self.shared["tasks"]["test-2"]["policy"] = "Mock policy"
        (self.root / "scripts/run_parallel_pilot.py").write_text("Changed code")
        with self.assertRaisesRegex(ValueError, "implementation"):
            self.execute()
        self.assertEqual(self.lab.store.calls(), [])

    def test_reference_prefixed_calls_do_not_enter_main_stage_cost(self):
        self.lab.store.reserve("reference-cost", "silver", "reference:test-1", "mock", .07, 10)
        self.lab.store.settle("reference-cost", .07, "complete", {})
        result = self.execute()
        report = result["cost_report"]["incremental_payment_estimate"]
        self.assertNotIn("reference-cost", report["call_ids"])
        self.assertAlmostEqual(report["known_ledger_amount_usd"], .4)
        self.assertAlmostEqual(result["project_ledger_spent_usd"], .47)

    def test_tampered_shard_plan_rejected_on_resume(self):
        first = self.execute()
        entry = first["shards"]["test-1"]
        path = self.root / entry["child_manifest"]
        child = pilot.read_json(path)
        child["plan"]["budget_ratio"] = .8
        pilot.save(path, child)
        count = len(self.lab.store.calls())
        with self.assertRaisesRegex(ValueError, "immutable"):
            self.execute()
        self.assertEqual(len(self.lab.store.calls()), count)

    def test_worker_count_invalid_never_calls(self):
        for workers in (0, 5, True):
            with self.assertRaises(ValueError):
                self.execute(workers=workers)
        self.assertEqual(self.lab.store.calls(), [])


if __name__ == "__main__":
    unittest.main()
