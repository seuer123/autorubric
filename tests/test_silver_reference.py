"""Mock-only silver reference and fixed-denominator metric tests."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import strong_reference as sr
from lab.silver_metrics import evaluate_silver


class MemoryStore:
    def __init__(self):
        self.objects = {}
        self.ledger = []

    def get(self, kind, identifier):
        return copy.deepcopy(self.objects.get((kind, identifier)))

    def list(self, kind, task_id=None):
        return [copy.deepcopy(value) for (k, _), value in self.objects.items()
                if k == kind and (task_id is None or value.get("task_id") == task_id)]

    def calls(self, task_id=None):
        return [copy.deepcopy(value) for value in self.ledger if task_id is None or value.get("task_id") == task_id]


class FakeClient:
    def __init__(self, store):
        self.store = store
        self.requests = []
        self.fail_phase = None

    def config(self):
        return {"model": sr.MODEL, "reasoning_effort": "high"}

    def complete(self, system, data, phase, task_id, **kwargs):
        self.requests.append({"system": system, "data": copy.deepcopy(data), "phase": phase,
                              "task_id": task_id, **copy.deepcopy(kwargs)})
        call_id = "fake-call-" + str(len(self.requests))
        self.store.ledger.append({"id": call_id, "task_id": task_id, "phase": phase,
                                  "amount_usd": 0.01, "status": "failed" if phase == self.fail_phase else "complete", "model": sr.MODEL})
        if phase == self.fail_phase:
            raise ValueError("Synthetic failure, charged to mock ledger only")
        if phase == "silver_requirements":
            answer = {"requirements": {rid: {"text": "Atomic obligation " + rid, "source_id": next(iter(data["source_catalog"])),
                                               "condition": "When the stated operation is requested", "evidence_needed": "Visible query event"} for rid in sr.REFS}}
        elif phase == "silver_label":
            answer = {"judgments": {rid: {"state": "satisfied", "evidence": [data["trajectory"]["steps"][0]["id"]],
                                            "reason": "Synthetic reference for unit testing"} for rid in sr.REFS}}
        else:
            answer = {"mappings": {rid: {"criterion_id": data["candidate_criteria"][i]["id"], "match": "full",
                                          "reason": "Synthetic semantic match"} for i, rid in enumerate(sr.REFS)}}
        return answer, {"call_id": call_id, "amount_usd": 0.01, "model": sr.MODEL,
                         "repeat_id": kwargs["repeat_id"], "cached": False}


def task(identifier="dev-1", split="dev"):
    return {"id": identifier, "title": "Synthetic task", "split": split, "goal": "Visible opening only",
            "policy": "Policy line one.\nPolicy line two.", "tools": [{"name": "tool", "description": "Visible tool description"}],
            "requirements": [{"id": "SECRET_WEAK_REQUIREMENT"}], "hidden_answer": "DO_NOT_LEAK_HIDDEN",
            "provenance": {"kind": "public", "note": "synthetic test data"},
            "trajectories": [
                {"id": identifier + "-support", "model": "SECRET_SUPPORT_MODEL", "role": "support",
                 "steps": [{"id": "s1", "content": "DO_NOT_LEAK_SUPPORT"}], "features": {"SECRET_WEAK": "SECRET_LABEL"}},
                *[{"id": identifier + "-" + family + "-" + str(trial), "role": "query", "model": family,
                   "steps": [{"id": "original-" + family + str(trial), "role": "assistant", "content": "Complete visible query text " + str(trial),
                              "tool_name": "tool", "arguments": {"nested": [1, 2]}, "result": {"success": True}}],
                   "features": {"SECRET_QUERY_FEATURE": True}, "reward": 999}
                  for family in ("gpt-unit", "sonnet-unit") for trial in (1, 0)]]}


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.packet = self.root / "var/model_reference/pilot"
        self.dataset = {"schema_version": 1, "tasks": [task()]}
        self.store = MemoryStore()
        self.client = FakeClient(self.store)
        network = patch("socket.socket", side_effect=AssertionError("No network in unit tests"))
        network.start()
        self.addCleanup(network.stop)

    def plan(self):
        return sr.make_plan(self.dataset, self.packet, requested=["dev-1"], root=self.root)

    def labels_ready(self):
        plan = self.plan()
        sr.create_requirements(self.packet, self.client)
        sr.label(self.packet, self.client)
        return plan

    def main_manifest(self, plan, methods=("coverage", "relations")):
        tid = plan["tasks"][0]["task_id"]
        qids = [q["trajectory_id"] for q in plan["tasks"][0]["queries"]]
        result = {"status": "attempted", "plan": {"split": "dev", "experiment_id": "main-fixed",
                  "methods": list(methods), "repeat_id": 0, "task_ids": [tid], "query_ids": {tid: qids},
                  "source_digests": {tid: plan["tasks"][0]["source_digest"]}}, "tasks": {tid: {"methods": {}}}}
        for method in methods:
            rid = "rubric-" + method
            criteria = [{"id": method + "-C" + str(i), "text": "Atomic obligation H" + str(i),
                         "source": "Policy line one.", "condition": "When requested", "evidence_needed": "Visible events",
                         "decision_rules": {state: state for state in sr.STATES}, "requirement_id": "SECRET_WEAK_ID",
                         "support_ids": ["SECRET_SUPPORT"]} for i in range(1, 6)]
            rubric = {"id": rid, "task_id": tid, "method": method, "experiment_id": "main-fixed", "model": "SECRET_GENERATOR_MODEL",
                      "mode": "live", "frozen": True, "criteria": criteria}
            self.store.objects[("rubric", rid)] = rubric
            group = {"status": "complete", "rubric_id": rid, "runs": {}}
            for i, qid in enumerate(qids):
                run_id = rid + "-run-" + str(i)
                original_event = next(q for q in plan["tasks"][0]["queries"] if q["trajectory_id"] == qid)["event_id_map"]["E0001"]
                self.store.objects[("run", run_id)] = {"id": run_id, "task_id": tid, "rubric_id": rid, "trajectory_id": qid,
                    "judgments": [{"criterion_id": c["id"], "state": "satisfied", "evidence": [original_event], "reason": "Synthetic prediction"} for c in criteria]}
                group["runs"][qid] = run_id
            result["tasks"][tid]["methods"][method] = group
        return result

    def test_plan_selects_first_model_family_query_before_results(self):
        plan = self.plan()
        queries = plan["tasks"][0]["queries"]
        self.assertEqual([q["trajectory_id"] for q in queries], ["dev-1-gpt-unit-0", "dev-1-sonnet-unit-0"])
        self.assertEqual(queries[0]["steps"][0]["arguments"], {"nested": [1, 2]})
        self.assertEqual(queries[0]["steps"][0]["id"], "E0001")
        self.assertEqual(plan["primary_repeat"], 0)
        self.assertEqual(self.client.requests, [])
        self.assertNotIn("DO_NOT_LEAK_SUPPORT", json.dumps(plan))
        self.assertNotIn("SECRET_QUERY_FEATURE", json.dumps(plan))
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.plan()

    def test_requirements_have_only_visible_context_and_are_frozen_before_labels(self):
        self.plan()
        with self.assertRaises(FileNotFoundError):
            sr.label(self.packet, self.client)
        sr.create_requirements(self.packet, self.client)
        request = self.client.requests[0]
        self.assertEqual(set(request["data"]), {"task", "source_catalog"})
        serialized = json.dumps(request["data"])
        for poison in ("SECRET", "DO_NOT_LEAK", "trajectory", "features", "rubric"):
            self.assertNotIn(poison, serialized)
        self.assertEqual(request["task_id"], "reference:dev-1")
        sr.create_requirements(self.packet, self.client)
        self.assertEqual(len(self.client.requests), 1)

    def test_two_labels_are_separate_calls_with_identical_blind_input(self):
        self.labels_ready()
        requests = [r for r in self.client.requests if r["phase"] == "silver_label"]
        self.assertEqual(len(requests), 4)
        self.assertEqual(requests[0]["data"], requests[1]["data"])
        self.assertEqual([requests[0]["repeat_id"], requests[1]["repeat_id"]], [0, 1])
        for request in requests:
            encoded = json.dumps(request["data"])
            self.assertNotIn("gpt-unit", encoded)
            self.assertNotIn("sonnet-unit", encoded)
            self.assertNotIn("SECRET", encoded)
            self.assertNotIn("judgments", request["data"])
        sr.label(self.packet, self.client)
        self.assertEqual(len(self.client.requests), 5)

    def test_full_pipeline_deduplicates_semantic_mapping_and_does_not_write_lab_objects(self):
        plan = self.labels_ready()
        manifest = self.main_manifest(plan)
        before = copy.deepcopy(self.store.objects)
        sr.map_candidates(self.packet, [manifest], self.store, self.client)
        mapping_calls = [r for r in self.client.requests if r["phase"] == "silver_mapping"]
        self.assertEqual(len(mapping_calls), 1)
        encoded = json.dumps(mapping_calls[0]["data"])
        for forbidden in ("SECRET", "relations", "coverage", "judgments", "rubric-", "satisfied\", \"evidence"):
            self.assertNotIn(forbidden, encoded)
        self.assertEqual(mapping_calls[0]["task_id"], "reference:dev-1")
        result = sr.report(self.packet, self.store)
        self.assertTrue(result["available"])
        self.assertEqual(result["scope"]["fixed_denominator"], 10)
        self.assertEqual(len(result["groups"]), 2)
        self.assertTrue(all(g["task_macro_four_state_agreement"] == 1 for g in result["groups"]))
        self.assertEqual(result["kind"], "model_reference")
        self.assertIsNone(result["human_accuracy"])
        self.assertEqual(result["repeat_check"]["primary_unique_execution_count"], 2)
        self.assertEqual(len(result["reference_costs"]["unique_origin_calls"]), 6)
        self.assertEqual(before, self.store.objects)
        sr.map_candidates(self.packet, [manifest], self.store, self.client)
        self.assertEqual(len(self.client.requests), 6)

    def test_mapping_requires_finished_main_and_frozen_primary_labels(self):
        plan = self.labels_ready()
        manifest = self.main_manifest(plan)
        manifest["status"] = "running"
        with self.assertRaisesRegex(ValueError, "finish"):
            sr.map_candidates(self.packet, [manifest], self.store, self.client)
        self.assertFalse(any(r["phase"] == "silver_mapping" for r in self.client.requests))

    def test_mapping_freeze_detects_later_label_changes(self):
        plan = self.labels_ready()
        manifest = self.main_manifest(plan)
        sr.map_candidates(self.packet, [manifest], self.store, self.client)
        path = self.packet / "labels/T001-Q001-r0.json"
        record = sr.read(path)
        record["answer"][0]["state"] = "violated"
        sr.save(path, record)
        with self.assertRaisesRegex(ValueError, "labels changed"):
            sr.assemble(self.packet, self.store)

    def test_failed_mapping_stays_in_fixed_denominator_and_no_automatic_retry(self):
        plan = self.labels_ready()
        manifest = self.main_manifest(plan)
        self.client.fail_phase = "silver_mapping"
        sr.map_candidates(self.packet, [manifest], self.store, self.client)
        count = len(self.client.requests)
        sr.map_candidates(self.packet, [manifest], self.store, self.client)
        self.assertEqual(len(self.client.requests), count)
        result = sr.report(self.packet, self.store)
        self.assertTrue(result["available"])
        self.assertEqual(result["groups"][0]["fixed_denominator"], 10)
        self.assertEqual(result["groups"][0]["task_macro_four_state_agreement"], 0)
        self.assertTrue(any(c.get("status") == "failed" for c in result["reference_costs"]["unique_origin_calls"]))

    def test_requirements_fail_without_fake_labels_or_automatic_retry(self):
        plan = self.plan()
        self.client.fail_phase = "silver_requirements"
        sr.create_requirements(self.packet, self.client)
        sr.create_requirements(self.packet, self.client)
        self.assertEqual(len(self.client.requests), 1)
        self.assertFalse((self.packet / "requirements_frozen.json").exists())
        self.client.fail_phase = None
        sr.create_requirements(self.packet, self.client, retry_failed=True)
        self.assertTrue((self.packet / "requirements_frozen.json").exists())
        sr.label(self.packet, self.client)
        sr.map_candidates(self.packet, [self.main_manifest(plan)], self.store, self.client)
        result = sr.report(self.packet, self.store)
        self.assertEqual(len(result["reference_costs"]["unique_origin_calls"]), 7)
        self.assertAlmostEqual(result["reference_costs"]["identified_reference_cost_usd"], .07)

    def test_invalid_source_evidence_and_partial_mappings_rejected(self):
        plan = self.plan()
        query = plan["tasks"][0]["queries"][0]
        with self.assertRaises(ValueError):
            sr.validate_requirements({"requirements": {}}, {})
        labels = {rid: {"state": "satisfied", "evidence": ["unknown"], "reason": "bad"} for rid in sr.REFS}
        with self.assertRaises(ValueError):
            sr.validate_labels({"judgments": labels}, query)
        maps = {rid: {"criterion_id": "C001", "match": "partial", "reason": "partial"} for rid in sr.REFS}
        with self.assertRaisesRegex(ValueError, "null"):
            sr.validate_mapping({"mappings": maps}, ["C001"])

    def test_packet_path_cannot_be_application_data_or_outside_ignored_root(self):
        with self.assertRaises(ValueError):
            sr.make_plan(self.dataset, self.root / "data/reference", root=self.root)

    def test_test_plan_requires_exact_eight_tasks_freeze_before_any_primary_results(self):
        dataset = {"schema_version": 1, "tasks": [task("test-" + str(i), "test") for i in range(8)]}
        freeze = {"frozen": True, "protocol_version": "pilot-v2", "test_task_ids": [t["id"] for t in dataset["tasks"]],
                  "source_digests": {t["id"]: sr.digest(sr.visible_task(t)) for t in dataset["tasks"]},
                  "query_ids": {t["id"]: [tr["id"] for tr in t["trajectories"] if tr["role"] == "query"] for t in dataset["tasks"]},
                  "expected_group_templates": [{"method": "relations", "repeat_id": 0}]}
        freeze["freeze_digest"] = sr.digest(freeze)
        with self.assertRaises(ValueError):
            sr.make_plan(dataset, self.packet, split="test", freeze=None, store=self.store, root=self.root)
        self.store.objects[("rubric", "prior")] = {"id": "prior", "task_id": "test-0"}
        with self.assertRaisesRegex(ValueError, "already exist"):
            sr.make_plan(dataset, self.packet, split="test", freeze=freeze, store=self.store, root=self.root)
        self.store.objects.clear()
        plan = sr.make_plan(dataset, self.packet, split="test", freeze=freeze, store=self.store, root=self.root)
        self.assertEqual(len(plan["tasks"]), 8)
        self.assertEqual(sum(len(t["queries"]) for t in plan["tasks"]), 16)
        self.assertTrue(plan["prospective_test_registration"])


def metric_data():
    reference = {"kind": "model_reference", "model": sr.MODEL, "primary_repeat": 0,
                 "requirements": [{"task_id": "T", "reference_id": "H1"}, {"task_id": "T", "reference_id": "H2"}],
                 "query_scope": [{"task_id": "T", "trajectory_id": "Q", "event_ids": ["E1"]}],
                 "labels": [], "mappings": [], "expected_groups": [{"group_id": "G", "method": "relations", "repeat_id": 0}]}
    for i, state in enumerate(["satisfied", "violated"], 1):
        for repeat in (0, 1):
            reference["labels"].append({"task_id": "T", "trajectory_id": "Q", "reference_id": "H" + str(i),
                                        "repeat_id": repeat, "state": state, "evidence": ["E1"], "reason": "synthetic", "execution_id": "call-" + str(repeat)})
        reference["mappings"].append({"task_id": "T", "rubric_id": "R", "reference_id": "H" + str(i),
                                      "criterion_id": "C" + str(i), "match": "full", "reason": "synthetic"})
    candidates = [{"group_id": "G", "task_id": "T", "rubric_id": "R", "criterion_ids": ["C1", "C2", "outside-scope"]}]
    runs = [{"group_id": "G", "task_id": "T", "rubric_id": "R", "trajectory_id": "Q", "status": "complete",
             "judgments": [{"criterion_id": "C1", "state": "satisfied", "evidence": ["E1"], "reason": "synthetic"},
                           {"criterion_id": "C2", "state": "violated", "evidence": ["E1"], "reason": "synthetic"},
                           {"criterion_id": "outside-scope", "state": "unknown", "evidence": [], "reason": "not assessed"}]}]
    return reference, candidates, runs


class SilverMetricTests(unittest.TestCase):
    def test_correct_silver_scope_never_claims_human_accuracy(self):
        result = evaluate_silver(*metric_data())
        self.assertTrue(result["available"])
        self.assertEqual(result["groups"][0]["task_macro_four_state_agreement"], 1)
        self.assertEqual(result["groups"][0]["task_macro_observable_f1"], 1)
        self.assertEqual(result["kind"], "model_reference")
        self.assertIsNone(result["human_accuracy"])
        self.assertEqual(result["repeat_check"]["primary_unique_execution_count"], 1)

    def test_missing_slots_runs_mapping_or_judgment_do_not_shrink_denominator(self):
        for kind in ("slot", "run", "failed", "mapping", "judgment"):
            with self.subTest(kind=kind):
                ref, candidates, runs = metric_data()
                if kind == "slot": candidates.clear()
                elif kind == "run": runs.clear()
                elif kind == "failed": runs[0]["status"] = "failed"
                elif kind == "mapping": ref["mappings"].clear()
                else: runs[0]["judgments"].clear()
                result = evaluate_silver(ref, candidates, runs)
                self.assertTrue(result["available"])
                self.assertEqual(result["groups"][0]["fixed_denominator"], 2)
                self.assertEqual(result["groups"][0]["task_macro_four_state_agreement"], 0)

    def test_repeat1_cannot_replace_missing_primary(self):
        ref, candidates, runs = metric_data()
        ref["labels"] = [item for item in ref["labels"] if item["repeat_id"] == 1]
        result = evaluate_silver(ref, candidates, runs)
        self.assertFalse(result["available"])
        self.assertEqual(result["reason"], "primary_repeat0_incomplete_or_invalid")

    def test_disagreement_and_missing_second_repeat_keep_primary_samples(self):
        ref, candidates, runs = metric_data()
        ref["labels"] = [item for item in ref["labels"] if not (item["repeat_id"] == 1 and item["reference_id"] == "H2")]
        next(item for item in ref["labels"] if item["repeat_id"] == 1)["state"] = "violated"
        result = evaluate_silver(ref, candidates, runs)
        self.assertEqual(result["groups"][0]["fixed_denominator"], 2)
        self.assertEqual(result["groups"][0]["task_macro_four_state_agreement"], 1)
        self.assertEqual(result["repeat_check"]["coverage_adjusted_label_match"]["rate"], 0)
        self.assertEqual(result["repeat_check"]["missing_repeat1_cells"], 1)

    def test_cache_replay_is_not_independent_repeat(self):
        ref, candidates, runs = metric_data()
        for item in ref["labels"]: item["execution_id"] = "same-call"
        result = evaluate_silver(ref, candidates, runs)
        self.assertEqual(result["repeat_check"]["distinct_execution_cells"], 0)
        self.assertEqual(result["repeat_check"]["reused_primary_execution_count"], 1)
        self.assertFalse(result["repeat_check"]["statistical_independence_verified"])

    def test_partial_and_many_to_one_mappings_cannot_earn_credit(self):
        ref, candidates, runs = metric_data()
        ref["mappings"][0].update(match="partial", criterion_id=None)
        result = evaluate_silver(ref, candidates, runs)
        self.assertEqual(result["groups"][0]["pooled_four_state_agreement"]["rate"], .5)
        ref["mappings"][0].update(match="full", criterion_id="C2")
        result = evaluate_silver(ref, candidates, runs)
        self.assertEqual(result["groups"][0]["pooled_four_state_agreement"]["rate"], 0)

    def test_task_equal_weighting_and_na_unknown_scope(self):
        ref, candidates, runs = metric_data()
        ref["requirements"].append({"task_id": "T2", "reference_id": "H1"})
        ref["query_scope"].append({"task_id": "T2", "trajectory_id": "Q2", "event_ids": ["E2"]})
        ref["labels"].append({"task_id": "T2", "trajectory_id": "Q2", "reference_id": "H1", "repeat_id": 0,
                              "state": "na", "evidence": [], "reason": "condition absent", "execution_id": "call-T2"})
        result = evaluate_silver(ref, candidates, runs)
        self.assertEqual(result["groups"][0]["task_macro_four_state_agreement"], .5)
        self.assertEqual(result["groups"][0]["pooled_four_state_agreement"]["rate"], 2 / 3)
        self.assertEqual(result["groups"][0]["task_macro_observable_f1"], 1)


if __name__ == "__main__":
    unittest.main()
