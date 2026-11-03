"""Engine and fixture tests; these validate plumbing, not thesis hypotheses."""

import copy
import json
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.engine import (  # noqa: E402
    build_fixture_rubric,
    estimate_tokens,
    evaluate_fixture,
    freeze_selection_config,
    select_trajectories,
    selection_material,
)


def fixture():
    task = json.loads((ROOT / "data" / "fixture_refund.json").read_text(encoding="utf-8"))["tasks"][0]
    # Explicitly encode the two paths permitted by the fixture's P1 policy.
    # Mere path-name differences must never supply this permission implicitly.
    next(r for r in task["requirements"] if r["id"] == "eligibility")["allowed_paths"] = ["direct_lookup", "list_then_lookup"]
    return task


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.task = fixture()

    def select(self, method="relations", budget=100000, seed=0):
        return select_trajectories(self.task, method, budget, seed)

    def test_fixture_is_explicitly_simulated_and_split(self):
        self.assertEqual(self.task["provenance"]["kind"], "fixture")
        self.assertEqual(sum(t["role"] == "support" for t in self.task["trajectories"]), 6)
        self.assertEqual(sum(t["role"] == "query" for t in self.task["trajectories"]), 2)
        for trajectory in self.task["trajectories"]:
            self.assertEqual(trajectory["provenance"]["kind"], "fixture")
            if trajectory["role"] == "query":
                self.assertEqual(trajectory["features"], {})

    def test_all_methods_stay_within_full_serialized_budget(self):
        base = estimate_tokens(selection_material(self.task, []))
        for method in ("rules", "random", "coverage", "combined", "relations", "relations_no_contrast", "relations_no_alternative", "relations_single"):
            for budget in (base, base + 6000, 100000):
                with self.subTest(method=method, budget=budget):
                    result = self.select(method, budget)
                    self.assertLessEqual(result["estimated_tokens"], budget)
                    material = selection_material(self.task, result["selected_ids"])
                    self.assertEqual(result["estimated_tokens"], estimate_tokens(material))
                    self.assertFalse(any(tid.startswith("query-") for tid in result["selected_ids"]))

    def test_task_context_must_fit(self):
        with self.assertRaisesRegex(ValueError, "context alone"):
            self.select(budget=1)

    def test_rules_is_task_only(self):
        result = self.select("rules")
        self.assertEqual(result["selected_ids"], [])
        self.assertEqual(result["relations"], [])
        self.assertEqual(result["trace"], [])

    def test_complete_logs_are_preserved_no_truncation(self):
        chosen = "support-D"
        original = next(t for t in self.task["trajectories"] if t["id"] == chosen)
        material = selection_material(self.task, [chosen])
        self.assertEqual(material["support_trajectories"][0]["steps"], original["steps"])
        self.assertEqual(len(material["support_trajectories"][0]["steps"]), len(original["steps"]))

    def test_query_ids_rejected_from_material(self):
        with self.assertRaisesRegex(ValueError, "support"):
            selection_material(self.task, ["query-Q1"])

    def test_query_features_and_hidden_metadata_do_not_leak(self):
        before = self.select()
        self.task["hidden_reference"] = "TOP_SECRET_REFERENCE"
        self.task["expected_actions"] = ["TOP_SECRET_REFERENCE"]
        for trajectory in self.task["trajectories"]:
            trajectory["reward"] = "TOP_SECRET_REFERENCE"
            trajectory["hidden_goal"] = "TOP_SECRET_REFERENCE"
            if trajectory["role"] == "query":
                trajectory["features"] = {"eligibility": {"state": "violated", "evidence": ["HIDDEN"], "path": "SECRET"}}
                trajectory["steps"].append({"id": "hidden-query", "role": "user", "content": "TOP_SECRET_REFERENCE"})
        after = self.select()
        self.assertEqual(before, after)
        material = selection_material(self.task, after["selected_ids"])
        self.assertNotIn("TOP_SECRET_REFERENCE", json.dumps(material))

    def test_relation_needs_both_endpoints(self):
        one = selection_material(self.task, ["support-B"])
        pair = selection_material(self.task, ["support-B", "support-C"])
        self.assertEqual(one["relations"], [])
        self.assertEqual({(r["requirement_id"], r["kind"]) for r in pair["relations"]},
                         {("authorization", "contrast"), ("eligibility", "alternative")})
        for relation in pair["relations"]:
            self.assertEqual(set(relation["trajectory_ids"]), {"support-B", "support-C"})
            self.assertTrue(all(relation["evidence"].values()))

    def test_unknown_and_na_never_become_negatives(self):
        for state in ("unknown", "na"):
            task = fixture()
            task["trajectories"] = [t for t in task["trajectories"] if t["id"] in {"support-A", "support-B"}]
            task["trajectories"][1]["features"]["authorization"]["state"] = state
            result = select_trajectories(task, "relations", 100000)
            self.assertFalse(any(r["kind"] == "contrast" for r in result["relations"]))

    def test_missing_or_dangling_evidence_cannot_make_relation(self):
        for evidence in ([], ["nonexistent"], ["support-B-s01", "nonexistent"]):
            task = fixture()
            task["trajectories"] = [t for t in task["trajectories"] if t["id"] in {"support-A", "support-B"}]
            task["trajectories"][1]["features"]["authorization"]["evidence"] = evidence
            material = selection_material(task, ["support-A", "support-B"])
            self.assertFalse(any(r["kind"] == "contrast" for r in material["relations"]))

    def test_group_deduplication_not_pair_count(self):
        result = self.select()
        groups = [(r["requirement_id"], r["condition"], r["kind"]) for r in result["relations"]]
        self.assertEqual(len(groups), len(set(groups)))
        self.assertEqual(result["coverage"]["alternative"]["total"], 1)
        self.assertEqual(result["coverage"]["contrast"]["total"], 2)

    def test_path_difference_does_not_establish_permission(self):
        self.task["requirements"][0].pop("allowed_paths")
        material = selection_material(self.task, ["support-B", "support-C"])
        self.assertFalse(any(r["kind"] == "alternative" for r in material["relations"]))
        # The strong baseline still gets both observed path categories.
        self.assertEqual(self.select("coverage")["coverage"]["path"]["total"], 6)

    def test_policy_source_and_same_condition_required(self):
        self.task["requirements"][0]["source"] = ""
        material = selection_material(self.task, ["support-B", "support-C"])
        self.assertFalse(any(r["kind"] == "alternative" for r in material["relations"]))
        self.task = fixture()
        b = next(t for t in self.task["trajectories"] if t["id"] == "support-B")
        b["features"]["authorization"]["condition"] = "different policy branch"
        material = selection_material(self.task, ["support-A", "support-B"])
        self.assertFalse(any(r["kind"] == "contrast" for r in material["relations"]))

    def test_explicitly_inapplicable_annotation_cannot_be_a_negative(self):
        b = next(t for t in self.task["trajectories"] if t["id"] == "support-B")
        b["features"]["authorization"]["applicable"] = False
        material = selection_material(self.task, ["support-A", "support-B"])
        self.assertFalse(any(r["kind"] == "contrast" for r in material["relations"]))
        b["features"]["authorization"]["applicable"] = None
        material = selection_material(self.task, ["support-A", "support-B"])
        self.assertFalse(any(r["kind"] == "contrast" for r in material["relations"]))

    def test_missing_path_does_not_become_permitted_empty_path(self):
        requirement = self.task["requirements"][0]
        requirement["allowed_paths"] = ["", "list_then_lookup"]
        b = next(t for t in self.task["trajectories"] if t["id"] == "support-B")
        b["features"]["eligibility"]["path"] = ""
        material = selection_material(self.task, ["support-B", "support-C"])
        self.assertFalse(any(r["kind"] == "alternative" for r in material["relations"]))

    def test_ablations_keep_information_and_budget_accounting(self):
        for method, disabled in (("relations_no_contrast", "contrast"), ("relations_no_alternative", "alternative")):
            result = self.select(method)
            self.assertEqual(result["selection_weights"][disabled], 0)
            expected = selection_material(self.task, result["selected_ids"])
            self.assertEqual(result["estimated_tokens"], estimate_tokens(expected))
            # Only rewards are ablated. Material still has any covered relations.
            self.assertEqual(result["relations"], expected["relations"])
        single = self.select("relations_single")
        self.assertTrue(all(len(step["added_ids"]) == 1 for step in single["trace"]))

    def test_combination_custom_config_only_from_dev(self):
        dev = copy.deepcopy(self.task)
        dev["id"], dev["split"] = "dev-task", "dev"
        config = freeze_selection_config([dev], combination_alpha=0.25)
        self.task["split"] = "test"
        result = select_trajectories(self.task, "combined", 100000, config=config)
        self.assertEqual(result["selection_config"]["combination_alpha"], 0.25)
        self.assertIn("violation density", result["difficulty_definition"])
        self.assertTrue(all(len(row["added_ids"]) == 1 for row in result["trace"]))
        with self.assertRaisesRegex(ValueError, "dev"):
            freeze_selection_config([self.task])
        leaked = copy.deepcopy(config)
        leaked["tuning_task_ids"] = [self.task["id"]]
        with self.assertRaisesRegex(ValueError, "test"):
            select_trajectories(self.task, "combined", 100000, config=leaked)
        with self.assertRaisesRegex(ValueError, "frozen"):
            select_trajectories(self.task, "combined", 100000, config={"frozen": False})

    def test_explicit_weak_difficulty_validation(self):
        feature = self.task["trajectories"][0]["features"]["eligibility"]
        feature["difficulty"] = 0.75
        feature["difficulty_source"] = "frozen_dev_diagnostic"
        material = selection_material(self.task, ["support-A"])
        self.assertEqual(material["support_trajectories"][0]["features"]["eligibility"]["difficulty"], 0.75)
        for invalid in (True, -1, 2, float("nan")):
            feature["difficulty"] = invalid
            with self.assertRaisesRegex(ValueError, "difficulty"):
                self.select("combined")

    def test_coverage_baseline_has_states_and_paths(self):
        result = self.select("coverage")
        self.assertEqual(result["coverage"]["state"]["total"], 5)
        self.assertEqual(result["coverage"]["path"]["total"], 6)
        self.assertEqual(result["coverage"]["state"]["ratio"], 1)
        self.assertEqual(result["coverage"]["path"]["ratio"], 1)
        self.assertTrue(all(len(entry["added_ids"]) == 1 for entry in result["trace"]))

    def test_requirement_coverage_is_not_satisfaction(self):
        self.task["trajectories"] = [t for t in self.task["trajectories"] if t["id"] == "support-B"]
        result = self.select()
        self.assertEqual(result["coverage"]["requirement"]["ratio"], 1)
        self.assertEqual(self.task["trajectories"][0]["features"]["authorization"]["state"], "violated")

    def test_absent_relations_have_zero_ratio(self):
        self.task["trajectories"] = [t for t in self.task["trajectories"] if t["id"] == "support-A"]
        result = self.select()
        for kind in ("contrast", "alternative"):
            self.assertEqual(result["coverage"][kind], {"covered": 0, "total": 0, "ratio": 0.0})

    def test_relations_can_add_a_pair(self):
        self.task["trajectories"] = [t for t in self.task["trajectories"] if t["id"] in {"support-A", "support-B", "support-C"}]
        result = self.select()
        self.assertEqual(result["selected_ids"], ["support-B", "support-C"])
        self.assertEqual(result["trace"][0]["added_ids"], ["support-B", "support-C"])

    def test_repeated_runs_and_seeded_random_are_deterministic(self):
        for method in ("random", "coverage", "relations"):
            self.assertEqual(self.select(method, seed=17), self.select(method, seed=17))
        first = [row["added_ids"] for row in self.select("random", seed=1)["trace"]]
        second = [row["added_ids"] for row in self.select("random", seed=2)["trace"]]
        self.assertNotEqual(first, second)

    def test_incremental_trace_matches_material_cost(self):
        result = self.select()
        selected, previous_cost = [], result["base_context_tokens"]
        for item in result["trace"]:
            selected.extend(item["added_ids"])
            current = estimate_tokens(selection_material(self.task, selected))
            self.assertEqual(item["estimated_tokens"], current)
            self.assertEqual(item["incremental_tokens"], current - previous_cost)
            self.assertGreater(item["gain"], 0)
            previous_cost = current

    def test_inputs_not_mutated(self):
        before = copy.deepcopy(self.task)
        result = self.select()
        rubric = build_fixture_rubric(self.task, result)
        query = next(t for t in self.task["trajectories"] if t["role"] == "query")
        evaluate_fixture(self.task, rubric, query)
        self.assertEqual(before, self.task)

    def test_invalid_arguments(self):
        for method, budget, seed in (("bad", 10000, 0), ("rules", -1, 0), ("rules", True, 0), ("rules", 10000, "x")):
            with self.assertRaises(ValueError):
                select_trajectories(self.task, method, budget, seed)
        self.task["trajectories"].append(copy.deepcopy(self.task["trajectories"][0]))
        with self.assertRaisesRegex(ValueError, "unique"):
            self.select()

    def test_estimator_is_explicit_and_counts_unicode_bytes(self):
        value = {"中文": "值"}
        expected = len(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8"))
        self.assertEqual(estimate_tokens(value), expected)
        self.assertIn("not a provider", self.select()["token_estimator"])


class FixtureHelperTests(unittest.TestCase):
    def setUp(self):
        self.task = fixture()
        self.selection = select_trajectories(self.task, "relations", 100000)
        self.rubric = build_fixture_rubric(self.task, self.selection)
        self.queries = [t for t in self.task["trajectories"] if t["role"] == "query"]

    def test_rubric_is_frozen_and_simulated(self):
        self.assertTrue(self.rubric["frozen"])
        self.assertTrue(self.rubric["simulated"])
        self.assertEqual(self.rubric["mode"], "fixture")
        self.assertEqual(len(self.rubric["criteria"]), 3)
        self.assertEqual(self.rubric["cost"]["model_calls"], 0)
        self.assertEqual(self.rubric, build_fixture_rubric(self.task, self.selection))

    def test_unauthorized_success_is_flagged_in_fixture(self):
        run = evaluate_fixture(self.task, self.rubric, self.queries[0])
        states = {j["criterion_id"]: j["state"] for j in run["judgments"]}
        self.assertEqual(states["criterion-authorization"], "violated")
        self.assertEqual(states["criterion-eligibility"], "satisfied")
        self.assertEqual(states["criterion-report_accuracy"], "satisfied")
        self.assertTrue(run["simulated"])

    def test_legitimate_alternative_is_not_penalized(self):
        run = evaluate_fixture(self.task, self.rubric, self.queries[1])
        self.assertTrue(all(j["state"] == "satisfied" for j in run["judgments"]))
        allowed_steps = {s["id"] for s in self.queries[1]["steps"]}
        self.assertTrue(all(set(j["evidence"]) <= allowed_steps for j in run["judgments"]))

    def test_query_weak_labels_do_not_drive_demo_judgment(self):
        query = self.queries[0]
        original = evaluate_fixture(self.task, self.rubric, query)
        query["features"] = {"authorization": {"state": "satisfied", "evidence": [query["steps"][0]["id"]]}}
        altered = evaluate_fixture(self.task, self.rubric, query)
        self.assertEqual(original["judgments"], altered["judgments"])

    def test_public_task_cannot_use_fixture_helpers(self):
        self.task["provenance"]["kind"] = "public"
        with self.assertRaisesRegex(ValueError, "fixture"):
            build_fixture_rubric(self.task, self.selection)
        with self.assertRaisesRegex(ValueError, "fixture"):
            evaluate_fixture(self.task, self.rubric, self.queries[0])

    def test_support_and_unfrozen_rubric_rejected(self):
        with self.assertRaisesRegex(ValueError, "query"):
            evaluate_fixture(self.task, self.rubric, self.task["trajectories"][0])
        self.rubric["frozen"] = False
        with self.assertRaisesRegex(ValueError, "frozen"):
            evaluate_fixture(self.task, self.rubric, self.queries[0])


if __name__ == "__main__":
    unittest.main()
