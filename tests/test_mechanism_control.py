"""Synthetic offline negative-control tests; no real labels or API calls."""
import copy
import hashlib
import json
from pathlib import Path
import random
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from lab import engine
from scripts import check_mechanism as cm


def sample_task():
    task = {"id": "dev-synthetic", "title": "Synthetic negative control", "split": "dev",
            "domain": "synthetic", "goal": "Visible goal", "policy": "Either A or B is permitted.",
            "tools": [], "provenance": {"kind": "public", "notes": "synthetic unit test, not empirical data"},
            "requirements": [{"id": "R1", "text": "Check R1", "condition": "when applicable",
                              "source": "Either A or B is permitted.", "allowed_paths": ["A", "B"]}],
            "trajectories": []}
    for tid, state, path in [("a", "satisfied", "A"), ("b", "satisfied", "B"),
                             ("c", "violated", "C"), ("d", "satisfied", "A")]:
        task["trajectories"].append({"id": tid, "role": "support", "model": "synthetic",
                                     "steps": [{"id": "event-" + tid, "role": "assistant", "content": "Observed " + tid}],
                                     "features": {"R1": {"state": state, "path": path, "evidence": ["event-" + tid]}}})
    return task


def assert_objective_equal(test, task):
    control = cm.ThresholdObjective(task)
    analysis = engine._analysis(task)
    config = engine._selection_config(task, None)
    for chosen in cm.subsets(control.ids):
        test.assertEqual(control.value(chosen), engine._utility(analysis, set(chosen), "relations", config))
        test.assertEqual(control.value(chosen, "coverage"), engine._utility(analysis, set(chosen), "coverage", config))


class MechanismObjectiveTests(unittest.TestCase):
    def test_every_subset_matches_and_repeated_pairs_count_once(self):
        task = sample_task()
        assert_objective_equal(self, task)
        control = cm.ThresholdObjective(task)
        self.assertEqual(control.value(control.ids), 1.0)
        self.assertEqual(control.coverage(control.ids)["contrast"]["covered"], 1)
        self.assertEqual(control.coverage(control.ids)["alternative"]["covered"], 1)
        self.assertEqual(control.value(["a", "d"]), 0.2)
        self.assertEqual(control.value(["a", "b"]), 0.6000000000000001)

    def test_control_objective_does_not_construct_or_consult_edges(self):
        task = sample_task()
        with patch.object(engine, "_analysis", side_effect=AssertionError("No engine analysis")), \
             patch.object(engine, "_coverage", side_effect=AssertionError("No engine coverage")), \
             patch.object(engine, "_selected_relations", side_effect=AssertionError("No engine relations")), \
             patch.object(cm.itertools, "combinations", side_effect=AssertionError("No pair enumeration in objective")):
            control = cm.ThresholdObjective(task)
            self.assertEqual(control.value(["a", "b", "c"]), 1.0)

    def test_missing_normative_source_or_condition_disables_both_thresholds(self):
        for key in ("source", "condition"):
            task = sample_task()
            task["requirements"][0].pop(key)
            assert_objective_equal(self, task)
            self.assertEqual(cm.ThresholdObjective(task).value(["a", "b", "c"]), 0.2)

    def test_paths_require_distinct_satisfied_allowed_categories(self):
        for allowed in ([], ["A"], ["A", "A"], "A,B", ["A", 7]):
            task = sample_task()
            task["requirements"][0]["allowed_paths"] = allowed
            assert_objective_equal(self, task)
            self.assertEqual(cm.ThresholdObjective(task).coverage(["a", "b"])["alternative"]["covered"], 0)
        task = sample_task()
        task["trajectories"][1]["features"]["R1"]["state"] = "violated"
        assert_objective_equal(self, task)
        self.assertEqual(cm.ThresholdObjective(task).coverage(["a", "b"])["alternative"]["covered"], 0)

    def test_weak_feature_gates_match_engine(self):
        mutations = [{"state": "unknown"}, {"state": "na"}, {"evidence": []},
                     {"evidence": ["event-a", "missing"]}, {"condition": "another branch"},
                     {"applicable": False}, {"applicable": 1}, {"path": "unknown"}, {"path": None},
                     {"evidence": ["event-a", "event-a"]}, {"path": " A "}]
        for change in mutations:
            with self.subTest(change=change):
                task = sample_task()
                task["trajectories"][0]["features"]["R1"].update(change)
                assert_objective_equal(self, task)
        task = sample_task()
        task["trajectories"][0]["steps"][0]["content"] = ""
        assert_objective_equal(self, task)

    def test_invalid_annotations_are_not_silently_reinterpreted(self):
        for change in ({"state": "success"}, {"evidence": "event-a"}, {"difficulty": float("nan")}):
            task = sample_task()
            task["trajectories"][0]["features"]["R1"].update(change)
            with self.assertRaises(ValueError):
                cm.ThresholdObjective(task)

    def test_threshold_is_not_the_linear_coverage_baseline(self):
        control = cm.ThresholdObjective(sample_task())
        self.assertNotEqual(control.value(["a"]), control.value(["a"], "coverage"))

    def test_seeded_synthetic_feature_pools_match_on_every_subset(self):
        rng = random.Random(79)
        for _ in range(25):
            task = sample_task()
            task["requirements"].append({**task["requirements"][0], "id": "R2"})
            for tr in task["trajectories"]:
                for rid in ("R1", "R2"):
                    tr["features"][rid] = {"state": rng.choice(sorted(cm.STATES)),
                                           "path": rng.choice(["A", "B", "C", "unknown", ""]),
                                           "evidence": [tr["steps"][0]["id"]] if rng.random() > .2 else [],
                                           "applicable": rng.random() > .15}
            assert_objective_equal(self, task)


class MechanismOptimizerTests(unittest.TestCase):
    def test_exhaustive_optimum_and_matching_candidates_at_all_budget_thresholds(self):
        report = cm.inspect_task(sample_task())
        self.assertEqual(report["subset_count"], 16)
        self.assertEqual(report["max_absolute_difference"], 0)
        self.assertTrue(report["same_candidate_greedy_equal_at_all_budgets"])
        self.assertTrue(report["single_greedy_equal_at_all_budgets"])
        self.assertTrue(report["coverage_greedy_equal_at_all_budgets"])
        for row in report["budget_checks"]:
            self.assertEqual(row["optima"]["engine_relations_utility"], row["optima"]["threshold_utility"])
            best = row["optima"]["threshold_utility"]["utility"]
            for result in list(row["engine"].values()) + list(row["controls"].values()):
                self.assertLessEqual(result["material_bytes"], row["budget_bytes"])
                self.assertLessEqual(result["threshold_utility"], best + cm.TOLERANCE)

    def test_all_pair_lookahead_can_change_selection_without_new_relation_information(self):
        task = sample_task()
        task["requirements"] = [{"id": "R1"}, {"id": "R2"}]
        task["trajectories"] = task["trajectories"][:3]
        for tr, rids in zip(task["trajectories"], [["R1"], ["R2"], ["R1", "R2"]]):
            tr["features"] = {rid: {"state": "satisfied", "path": "A", "evidence": [tr["steps"][0]["id"]]} for rid in rids}
        control = cm.ThresholdObjective(task, {"requirement": 1, "contrast": 0, "alternative": 0})
        costs = {frozenset(): 0, frozenset("a"): 4, frozenset("b"): 4, frozenset("c"): 7,
                 frozenset("ab"): 6, frozenset("ac"): 10, frozenset("bc"): 10, frozenset("abc"): 11}
        restricted = cm.greedy(control, costs, 7, lookahead="threshold_pairs")
        all_pairs = cm.greedy(control, costs, 7, lookahead="all_pairs")
        self.assertEqual(restricted["selected_ids"], ["c"])
        self.assertEqual(all_pairs["selected_ids"], ["a", "b"])
        self.assertEqual(restricted["utility"], all_pairs["utility"])

    def test_query_is_discarded_before_analysis_and_test_tasks_are_rejected(self):
        task = sample_task()
        expected = cm.inspect_task(task)
        task["trajectories"].append({"id": "query-poison", "role": "query", "steps": "never inspect", "features": "never inspect"})
        self.assertEqual(cm.inspect_task(task), expected)
        task["split"] = "test"
        with patch.object(engine, "_analysis", side_effect=AssertionError("Test content must not be analyzed")):
            with self.assertRaisesRegex(ValueError, "public dev"):
                cm.inspect_task(task)

    def test_enumeration_size_guard(self):
        with self.assertRaisesRegex(ValueError, "limit"):
            cm.inspect_task(sample_task(), max_support=3)

    def test_objective_mismatch_is_reported_not_hidden(self):
        original = engine._utility
        def changed(analysis, ids, method, config):
            return original(analysis, ids, method, config) + (0.01 if method == "relations" else 0)
        with patch.object(engine, "_utility", side_effect=changed):
            report = cm.inspect_task(sample_task())
        self.assertFalse(report["objective_equal_on_all_subsets"])
        self.assertGreater(report["max_absolute_difference"], 0.009)


class MechanismLoaderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.dataset = self.root / "data.json"
        self.database = self.root / "readonly.sqlite3"
        self.task = sample_task()
        self.test_poison = {"id": "test-do-not-read", "split": "test", "trajectories": "not a task", "provenance": {"kind": "public"}}
        self.write_dataset()
        self.network_guard = patch("socket.socket", side_effect=AssertionError("No network allowed"))
        self.network_guard.start()
        self.addCleanup(self.network_guard.stop)

    def write_dataset(self):
        self.dataset.write_text(json.dumps({"schema_version": 1, "tasks": [self.task, self.test_poison]}))

    def create_annotations(self, digest=None):
        annotated = copy.deepcopy(self.task)
        self.task["requirements"] = []
        for tr in self.task["trajectories"]:
            tr["features"] = {}
        self.write_dataset()
        source_digest = hashlib.sha256(json.dumps(self.task, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        annotation = {"source_digest": source_digest if digest is None else digest,
                      "requirements": annotated["requirements"],
                      "features": {tr["id"]: tr["features"] for tr in annotated["trajectories"]}}
        with sqlite3.connect(self.database) as connection:
            connection.execute("CREATE TABLE objects (kind TEXT, id TEXT, payload TEXT)")
            connection.execute("INSERT INTO objects VALUES (?,?,?)", ("annotation", self.task["id"], json.dumps(annotation)))
            connection.execute("INSERT INTO objects VALUES (?,?,?)", ("annotation", "test-do-not-read", "INVALID JSON MUST NOT BE READ"))

    def test_missing_database_is_not_created_and_nondev_content_is_not_used(self):
        tasks, skipped = cm.load_dev_tasks(self.dataset, self.database)
        self.assertEqual([t["id"] for t in tasks], [self.task["id"]])
        self.assertEqual(skipped, [])
        self.assertFalse(self.database.exists())
        with self.assertRaisesRegex(ValueError, "public dev"):
            cm.load_dev_tasks(self.dataset, self.database, ["test-do-not-read"])

    def test_only_existing_dev_annotations_loaded_without_writing_database(self):
        self.create_annotations()
        before = self.database.read_bytes()
        tasks, skipped = cm.load_dev_tasks(self.dataset, self.database)
        self.assertEqual(len(tasks), 1)
        self.assertEqual(skipped, [])
        self.assertEqual(len(tasks[0]["requirements"]), 1)
        self.assertEqual(self.database.read_bytes(), before)
        self.assertTrue(all(tr["role"] == "support" for tr in tasks[0]["trajectories"]))

    def test_stale_annotation_is_excluded(self):
        self.create_annotations(digest="wrong-version")
        tasks, skipped = cm.load_dev_tasks(self.dataset, self.database)
        self.assertEqual(tasks, [])
        self.assertEqual(skipped[0]["reason"], "stale_annotation_source_digest")

    def test_no_annotations_produces_no_equivalence_claim(self):
        self.task["requirements"] = []
        self.write_dataset()
        report = cm.run_check(self.dataset, self.database)
        self.assertEqual(report["task_count"], 0)
        self.assertFalse(report["objective_equal_on_all_examined_subsets"])
        self.assertIsNone(report["max_absolute_difference"])

    def test_reproducible_report_and_explicit_diagnostic_scope(self):
        first = cm.run_check(self.dataset, self.database)
        self.assertEqual(first, cm.run_check(self.dataset, self.database))
        self.assertTrue(first["objective_equal_on_all_examined_subsets"])
        self.assertTrue(first["matching_candidate_greedy_replayed"])
        self.assertEqual(first["scope"]["model_calls"], 0)
        self.assertFalse(first["scope"]["reference_labels_used"])
        self.assertFalse(first["scope"]["objective_control_builds_pair_edges"])
        self.assertTrue(first["scope"]["cost_oracle_uses_engine_relation_notes"])
        self.assertTrue(first["not_accuracy_or_effectiveness"])


if __name__ == "__main__":
    unittest.main()
