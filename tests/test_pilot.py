"""Prospective-freeze and cost tests using memory-only fake model operations."""

import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_pilot as pilot  # noqa: E402


def synthetic_task(tid, split):
    return {
        "id": tid, "title": "Unit-test data", "domain": "test", "split": split,
        "goal": "Unit-test goal", "policy": "Unit-test rule", "tools": [],
        "provenance": {"kind": "public", "version_alignment": "verified"},
        "requirements": [{"id": "R1", "text": "Unit-test rule", "source": "Unit-test rule",
                          "condition": "always", "evidence_needed": "visible event"}],
        "trajectories": [
            {"id": tid + "-s", "role": "support", "model": "synthetic",
             "steps": [{"id": "s1", "role": "assistant", "content": "synthetic event"}],
             "features": {"R1": {"state": "satisfied", "evidence": ["s1"], "path": "one"}}},
            {"id": tid + "-q", "role": "query", "model": "synthetic",
             "steps": [{"id": "q1", "role": "assistant", "content": "synthetic query"}], "features": {}},
        ],
    }


class MemoryStore:
    def __init__(self):
        self.records, self.objects = [], {}

    def calls(self):
        return copy.deepcopy(self.records)

    def get(self, kind, identifier):
        return copy.deepcopy(self.objects.get((kind, identifier)))

    def spent(self):
        return sum(c["amount_usd"] for c in self.records)


class FakeModel:
    name = "unit-test-model"

    def config(self):
        return {"model": self.name, "base": "https://not-a-real-call.invalid"}


class FakeLab:
    def __init__(self):
        self.inventory = {"dev-1": synthetic_task("dev-1", "dev"), "test-1": synthetic_task("test-1", "test")}
        self.store, self.model = MemoryStore(), FakeModel()
        self.fail_methods, self.fail_queries, self.annotations_fail = set(), set(), False
        self.invocations, self.received_configs = [], []
        self.use_cache = False
        self.cache = {}
        self.counter = 0
        pre = self.charge("dev-1", "support_annotation", 0.2)
        self.store.objects[("annotation", "dev-1")] = {"id": "dev-1", "cost": [pre]}

    def charge(self, tid, phase, amount):
        self.counter += 1
        cid = "call-" + str(self.counter)
        self.store.records.append(dict(id=cid, task_id=tid, phase=phase, amount_usd=amount,
                                       status="complete", input_tokens=10, output_tokens=2))
        return dict(call_id=cid, amount_usd=amount, cached=False)

    def cached_charge(self, tid, phase, amount, key):
        if self.use_cache and key in self.cache:
            original = self.cache[key]
            return dict(original, amount_usd=0, cached=True, cached_from=original["call_id"])
        cost = self.charge(tid, phase, amount)
        self.cache[key] = cost
        return cost

    def tasks(self):
        return copy.deepcopy(self.inventory)

    def task(self, tid):
        return copy.deepcopy(self.inventory[tid])

    def annotate(self, tid):
        self.invocations.append(("annotate", tid))
        cost = self.charge(tid, "support_annotation", 0.2)
        if self.annotations_fail:
            raise ValueError("synthetic preprocessing failure")
        task = synthetic_task(tid, self.inventory[tid]["split"])
        self.inventory[tid]["requirements"] = task["requirements"]
        self.inventory[tid]["trajectories"][0]["features"] = task["trajectories"][0]["features"]
        return {"task": self.task(tid), "cost": [cost]}

    def rubric(self, tid, method, budget, seed, mode, **kwargs):
        self.invocations.append(("rubric", method))
        self.received_configs.append(kwargs.get("config"))
        cost = self.cached_charge(tid, "rubric_generation", 1.0, (tid, "generation"))
        if method in self.fail_methods:
            raise ValueError("synthetic rubric failure")
        checked = self.cached_charge(tid, "rubric_check", 0.5, (tid, "check"))
        rid = "rubric-" + tid + "-" + method
        obj = dict(id=rid, task_id=tid, method=method, frozen=True,
                   cost={"calls": [cost, checked]}, execution_id=cost["call_id"])
        if method == "prompt":
            selected = self.charge(tid, "prompt_selection", 0.3)
            obj["selection"] = {"cost": {"calls": [selected], "amount_usd": 0.3}}
        self.store.objects[("rubric", rid)] = obj
        return copy.deepcopy(obj)

    def evaluate(self, tid, rid, qid, mode):
        self.invocations.append(("evaluate", rid, qid))
        cost = self.cached_charge(tid, "evaluation", 0.1, (tid, qid))
        if qid in self.fail_queries:
            raise ValueError("synthetic evaluation failure")
        obj = {"id": "run-" + rid + qid, "task_id": tid, "cost": cost, "execution_id": cost["call_id"]}
        self.store.objects[("run", obj["id"])] = obj
        return obj


class PilotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        for name in pilot.CODE_FILES:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("unit-test implementation " + name)
        self.lab = FakeLab()
        self.methods = ["rules", "relations"]

    def tearDown(self):
        self.temp.cleanup()

    def freeze(self, **kwargs):
        return pilot.build_freeze(self.lab, self.root, methods=self.methods, budget_ratio=0.6, **kwargs)

    def plan(self, split="dev", **kwargs):
        return pilot.build_plan(self.lab, self.root, split=split, methods=self.methods, budget_ratio=0.6, **kwargs)

    def execute(self, plan):
        return pilot.run_plan(self.lab, self.root, plan, progress=lambda _: None)

    def test_freeze_and_plan_helpers_never_call_model(self):
        freeze = self.freeze()
        plan = self.plan("test", freeze=freeze)
        self.assertEqual(plan["query_ids"], {"test-1": ["test-1-q"]})
        self.assertEqual(len(plan["expected_groups"]), 2)
        self.assertEqual(self.lab.invocations, [])

    def test_missing_freeze_is_rejected_even_for_exploration(self):
        with self.assertRaisesRegex(ValueError, "freeze"):
            self.plan("test", allow_unverified=True)

    def test_test_config_is_actually_passed_to_rubric(self):
        config = pilot.freeze_selection_config([self.lab.inventory["dev-1"]], combination_alpha=0.25)
        freeze = self.freeze(selection_config=config)
        plan = self.plan("test", freeze=freeze)
        self.execute(plan)
        self.assertTrue(self.lab.received_configs)
        self.assertTrue(all(c["combination_alpha"] == 0.25 for c in self.lab.received_configs))

    def test_config_cannot_tune_on_test_tasks(self):
        config = dict(frozen=True, tuned_on_split="dev", tuning_task_ids=["test-1"], combination_alpha=0.5)
        with self.assertRaisesRegex(ValueError, "development"):
            self.freeze(selection_config=config)

    def test_task_source_change_invalidates_freeze(self):
        freeze = self.freeze()
        self.lab.inventory["dev-1"]["policy"] += " changed"
        with self.assertRaisesRegex(ValueError, "source"):
            self.plan("test", freeze=freeze)

    def test_code_or_prompt_change_invalidates_freeze(self):
        freeze = self.freeze()
        (self.root / "lab/service.py").write_text("changed prompt")
        with self.assertRaisesRegex(ValueError, "implementation"):
            self.plan("test", freeze=freeze)

    def test_frozen_model_must_match(self):
        freeze = self.freeze()
        self.lab.model.name = "another-model"
        with self.assertRaisesRegex(ValueError, "model"):
            self.plan("test", freeze=freeze)

    def test_methods_budget_seed_and_repeat_are_frozen(self):
        freeze = self.freeze()
        for overrides in ({"methods": ["rules"]}, {"budget_ratio": 0.8}, {"seed": 19}, {"repeat_id": 1}):
            options = dict(split="test", methods=self.methods, budget_ratio=0.6, freeze=freeze)
            options.update(overrides)
            with self.assertRaises(ValueError):
                pilot.build_plan(self.lab, self.root, **options)

    def test_query_manifest_tampering_rejected(self):
        freeze = self.freeze()
        freeze["query_ids"]["test-1"] = ["not-a-query"]
        freeze["freeze_digest"] = pilot.digest({k: v for k, v in freeze.items() if k != "freeze_digest"})
        with self.assertRaisesRegex(ValueError, "query"):
            self.plan("test", freeze=freeze)

    def test_exploratory_holdout_allowed_only_with_matching_freeze(self):
        self.lab.inventory["test-1"]["provenance"]["version_alignment"] = "unverified"
        freeze = self.freeze(allow_unverified=True)
        plan = self.plan("test", freeze=freeze, allow_unverified=True)
        self.assertTrue(plan["exploratory"])
        self.assertFalse(plan["formal"])
        self.assertEqual(plan["evidence_status"], "exploratory_not_efficacy_evidence")
        self.execute(plan)
        with self.assertRaisesRegex(ValueError, "exploratory"):
            self.plan("test", freeze=freeze)

    def test_prospective_freeze_rejects_previously_called_test_tasks(self):
        self.lab.charge("test-1", "evaluation", 0.1)
        with self.assertRaisesRegex(ValueError, "already"):
            self.freeze()

    def test_all_expected_slots_exist_before_failure_and_stay_on_resume(self):
        self.lab.fail_methods = set(self.methods)
        plan = self.plan()
        manifest = self.execute(plan)
        self.assertEqual(len(manifest["plan"]["expected_groups"]), 2)
        for group in manifest["tasks"]["dev-1"]["methods"].values():
            self.assertEqual(list(group["evaluations"]), ["dev-1-q"])
            self.assertEqual(group["status"], "failed_generation")
        count = len(self.lab.invocations)
        self.execute(plan)
        self.assertEqual(len(self.lab.invocations), count)

    def test_failed_evaluation_does_not_retry_on_resume(self):
        self.lab.fail_queries.add("dev-1-q")
        plan = self.plan()
        result = self.execute(plan)
        count = len(self.lab.invocations)
        self.execute(plan)
        self.assertEqual(count, len(self.lab.invocations))
        self.assertEqual(result["tasks"]["dev-1"]["methods"]["rules"]["status"], "attempted_with_failures")

    def test_preprocessing_failure_preserves_method_and_query_slots(self):
        self.lab.inventory["dev-1"]["requirements"] = []
        self.lab.annotations_fail = True
        result = self.execute(self.plan())
        self.assertEqual(len(result["plan"]["expected_groups"]), 2)
        self.assertTrue(all(g["status"] == "blocked_preprocessing" for g in result["tasks"]["dev-1"]["methods"].values()))
        self.assertEqual(result["cost_report"]["incremental_payment_estimate"]["complete_amount_usd"], 0.2)

    def test_cache_cost_is_reconstructed_without_fake_new_payment(self):
        self.lab.use_cache = True
        result = self.execute(self.plan())
        costs = result["cost_report"]["per_task_method"]
        self.assertAlmostEqual(costs[0]["incremental_payment_estimate"]["complete_amount_usd"], 1.6)
        self.assertEqual(costs[1]["incremental_payment_estimate"]["complete_amount_usd"], 0)
        self.assertAlmostEqual(costs[1]["original_execution_cost"]["complete_amount_usd"], 1.6)
        self.assertAlmostEqual(costs[1]["standalone_with_full_shared_preprocessing_usd"], 1.8)
        self.assertAlmostEqual(result["cost_report"]["incremental_payment_estimate"]["complete_amount_usd"], 1.6)

    def test_prompt_nested_selection_cost_is_included(self):
        self.methods = ["prompt"]
        result = self.execute(self.plan())
        own = result["cost_report"]["per_task_method"][0]["original_execution_cost"]
        self.assertAlmostEqual(own["complete_amount_usd"], 1.9)
        self.assertIn("prompt_selection", own["by_phase"])

    def test_unrelated_project_calls_not_in_experiment_cost(self):
        self.lab.charge("unrelated-task", "evaluation", 999)
        result = self.execute(self.plan())
        cost = result["cost_report"]["incremental_payment_estimate"]["complete_amount_usd"]
        self.assertLess(cost, 10)
        self.assertGreater(result["project_ledger_spent_usd"], 999)

    def test_missing_historical_preprocessing_cost_is_not_zero(self):
        self.lab.store.objects.pop(("annotation", "dev-1"))
        result = self.execute(self.plan())
        own = result["cost_report"]["per_task_method"][0]
        self.assertIsNone(own["shared_preprocessing_cost_usd"])
        self.assertIsNone(own["standalone_with_full_shared_preprocessing_usd"])

    def test_interrupted_stage_does_not_repeat_or_claim_zero_complete_cost(self):
        plan = self.plan()
        manifest = pilot.initial_manifest(plan)
        manifest["tasks"]["dev-1"]["methods"]["rules"]["generation"]["status"] = "started"
        pilot.save(self.root / "experiments" / plan["experiment_id"] / "manifest.json", manifest)
        result = self.execute(plan)
        self.assertNotIn(("rubric", "rules"), self.lab.invocations)
        cost = next(c for c in result["cost_report"]["per_task_method"] if c["method"] == "rules")
        self.assertIsNone(cost["original_execution_cost"]["complete_amount_usd"])

    def test_unknown_origin_keeps_complete_cost_null(self):
        report = pilot.summarize_cost(["missing-original"], self.lab.store.calls())
        self.assertIsNone(report["complete_amount_usd"])
        self.assertEqual(report["missing_call_ids"], ["missing-original"])

    def test_failed_stage_keeps_known_payment_without_inventing_full_cost(self):
        self.lab.fail_methods.add("rules")
        result = self.execute(self.plan())
        cost = next(c for c in result["cost_report"]["per_task_method"] if c["method"] == "rules")
        self.assertEqual(cost["incremental_payment_estimate"]["complete_amount_usd"], 1.0)
        self.assertEqual(cost["original_execution_cost"]["known_ledger_amount_usd"], 1.0)
        self.assertIsNone(cost["original_execution_cost"]["complete_amount_usd"])

    def test_interruption_makes_complete_experiment_payment_unknown(self):
        plan = self.plan()
        manifest = pilot.initial_manifest(plan)
        manifest["tasks"]["dev-1"]["methods"]["rules"]["generation"]["status"] = "started"
        pilot.save(self.root / "experiments" / plan["experiment_id"] / "manifest.json", manifest)
        result = self.execute(plan)
        self.assertIsNone(result["cost_report"]["incremental_payment_estimate"]["complete_amount_usd"])

    def test_material_proxy_is_not_labeled_provider_input_budget(self):
        plan = self.plan()
        self.assertIn("not provider", plan["budget_unit"])
        self.assertIn("overhead excluded", plan["budget_scope"])


if __name__ == "__main__":
    unittest.main()
