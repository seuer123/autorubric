"""Fixed-denominator evaluation tests; all test labels are artificial fixtures."""

import copy
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.metrics import evaluate_against_reference  # noqa: E402


def study(spec=None):
    """Synthetic inputs with public-shaped metadata solely for unit testing."""
    spec = spec or {"task-1": ["violated", "satisfied"]}
    tasks, rubrics, runs, requirements, items, mappings = [], [], [], [], [], []
    for tid, states in spec.items():
        trajectories = []
        rubric_id, criterion_id = "rubric-" + tid, "criterion-" + tid
        rid = "independent-requirement-" + tid
        requirements.append({"task_id": tid, "reference_id": rid,
                             "text": "Artificial independently defined requirement for a unit test."})
        mappings.append({"task_id": tid, "rubric_id": rubric_id, "criterion_id": criterion_id, "reference_id": rid})
        for index, state in enumerate(states):
            qid, sid = f"{tid}-q{index}", f"{tid}-q{index}-s0"
            trajectories.append({"id": qid, "role": "query", "steps": [{"id": sid, "role": "assistant", "content": "Synthetic event"}], "features": {}})
            items.append({"task_id": tid, "trajectory_id": qid, "reference_id": rid, "state": state, "evidence": [sid]})
            runs.append({"id": f"run-{qid}", "rubric_id": rubric_id, "task_id": tid, "trajectory_id": qid,
                         "mode": "offline", "execution_id": f"execution-{qid}", "cache_hit": False,
                         "judgments": [{"criterion_id": criterion_id, "state": state, "evidence": [sid]}]})
        tasks.append({"id": tid, "split": "test", "provenance": {"kind": "public"}, "trajectories": trajectories})
        rubrics.append({"id": rubric_id, "task_id": tid, "method": "relations", "repeat_id": 0,
                        "frozen": True, "mode": "offline", "criteria": [{"id": criterion_id, "text": "Generated criterion"}]})
    reference = {"schema_version": 1,
                 "provenance": {"kind": "human_reference", "independent": True, "annotator_ids": ["unit-test-human"]},
                 "mapping_provenance": {"kind": "human_reviewed", "independent": True, "annotator_ids": ["unit-test-mapper"]},
                 "requirements": requirements, "items": items, "criterion_mappings": mappings}
    return tasks, rubrics, runs, reference


class MetricsTests(unittest.TestCase):
    def setUp(self):
        self.tasks, self.rubrics, self.runs, self.reference = study()

    def evaluate(self, **kwargs):
        return evaluate_against_reference(self.tasks, self.rubrics, self.runs, self.reference, **kwargs)

    def group(self, **kwargs):
        result = self.evaluate(**kwargs)
        self.assertTrue(result["available"], result)
        return result["per_group"][0]

    def test_perfect_predictions_have_explicit_denominators(self):
        group = self.group()
        self.assertEqual(group["task_macro_f1"], 1)
        self.assertEqual(group["reference_items"], 2)
        self.assertEqual(group["primary_items"], 2)
        self.assertEqual(group["violation_miss"]["denominator"], 1)
        self.assertEqual(group["legal_false_penalty"]["denominator"], 1)

    def test_no_reference_returns_no_metrics(self):
        self.reference = None
        result = self.evaluate()
        self.assertFalse(result["available"])
        self.assertEqual(result["per_group"], [])

    def test_weak_or_model_provenance_is_not_reference(self):
        self.reference["provenance"]["kind"] = "model"
        self.assertFalse(self.evaluate()["available"])
        self.reference["provenance"]["kind"] = "human_reference"
        self.reference["items"][0]["label_source"] = "model"
        self.assertFalse(self.evaluate()["available"])

    def test_independent_reference_and_mapping_declarations_required(self):
        self.reference["provenance"]["independent"] = False
        self.assertFalse(self.evaluate()["available"])
        self.reference["provenance"]["independent"] = True
        self.reference["mapping_provenance"]["kind"] = "model"
        self.assertFalse(self.evaluate()["available"])

    def test_missing_reference_annotation_is_not_na_or_discarded(self):
        self.reference["items"].pop()
        result = self.evaluate()
        self.assertFalse(result["available"])
        self.assertIn("Missing 1 human labels", " ".join(result["errors"]))

    def test_reference_requirement_manifest_is_mandatory(self):
        self.reference.pop("requirements")
        self.assertFalse(self.evaluate()["available"])

    def test_extra_requirement_requires_explicit_label_for_each_query(self):
        self.reference["requirements"].append({"task_id": "task-1", "reference_id": "second", "text": "Another independently required item"})
        result = self.evaluate()
        self.assertFalse(result["available"])
        self.assertIn("Missing 2 human labels", " ".join(result["errors"]))

    def test_explicit_predeclared_query_subset_is_supported(self):
        first = self.reference["items"][0]
        self.reference["query_trajectories"] = [{"task_id": first["task_id"], "trajectory_id": first["trajectory_id"]}]
        self.reference["items"] = [first]
        self.assertEqual(self.group()["reference_items"], 1)

    def test_missing_judgment_stays_in_denominator(self):
        self.runs[0]["judgments"] = []
        group = self.group()
        self.assertEqual(group["primary_items"], 2)
        self.assertEqual(group["task_macro_f1"], 0.5)
        self.assertEqual(group["violation_miss"]["rate"], 1)
        self.assertEqual(group["per_task"][0]["error_reasons"]["missing_criterion_judgment"], 1)

    def test_missing_run_stays_in_denominator(self):
        self.runs.pop(0)
        group = self.group()
        self.assertEqual(group["primary_items"], 2)
        self.assertEqual(group["task_macro_f1"], 0.5)

    def test_failed_run_stays_in_denominator(self):
        self.runs[0]["status"] = "failed"
        self.runs[0]["error"] = "transport_failure"
        group = self.group()
        self.assertEqual(group["primary_items"], 2)
        self.assertEqual(group["task_macro_f1"], 0.5)

    def test_invalid_state_counts_as_error(self):
        self.runs[0]["judgments"][0]["state"] = "perfect"
        group = self.group()
        self.assertEqual(group["primary_items"], 2)
        self.assertEqual(group["task_macro_f1"], 0.5)

    def test_structurally_invalid_state_is_an_error_not_a_crash(self):
        self.runs[0]["judgments"][0]["state"] = {"invalid": "shape"}
        self.assertEqual(self.group()["task_macro_f1"], 0.5)

    def test_unroutable_run_does_not_remove_expected_reference_cells(self):
        self.runs[0]["rubric_id"] = ["not-an-id"]
        result = self.evaluate()
        self.assertTrue(result["available"])
        self.assertEqual(result["per_group"][0]["task_macro_f1"], 0.5)
        self.assertEqual(result["cache_audit"]["unroutable_run_records"], 1)

    def test_na_and_unknown_predictions_are_errors_for_observable_reference(self):
        for state in ("na", "unknown"):
            self.runs[0]["judgments"][0]["state"] = state
            self.runs[0]["judgments"][0]["evidence"] = []
            group = self.group()
            self.assertEqual(group["task_macro_f1"], 0.5)
            self.assertEqual(group["violation_miss"]["numerator"], 1)

    def test_false_pass_and_false_penalty_are_distinguished(self):
        self.runs[0]["judgments"][0]["state"] = "satisfied"
        self.runs[1]["judgments"][0]["state"] = "violated"
        group = self.group()
        self.assertEqual(group["task_macro_f1"], 0)
        self.assertEqual(group["violation_false_pass"]["rate"], 1)
        self.assertEqual(group["legal_false_penalty"]["rate"], 1)

    def test_unknown_is_not_false_penalty_but_is_an_evaluation_error(self):
        self.runs[1]["judgments"][0]["state"] = "unknown"
        group = self.group()
        self.assertEqual(group["legal_false_penalty"]["numerator"], 0)
        self.assertEqual(group["satisfied_item_error"]["numerator"], 1)

    def test_task_macro_f1_gives_small_and_large_tasks_equal_weight(self):
        self.tasks, self.rubrics, self.runs, self.reference = study({"large": ["satisfied"] * 10, "small": ["satisfied"]})
        self.runs[-1]["judgments"][0]["state"] = "violated"
        group = self.group()
        self.assertEqual(group["task_macro_f1"], 0.5)
        self.assertEqual(group["primary_items"], 11)
        self.assertAlmostEqual(group["four_state_accuracy"]["rate"], 10 / 11)

    def test_only_na_or_unknown_reference_has_no_primary_f1(self):
        self.tasks, self.rubrics, self.runs, self.reference = study({"task-1": ["na", "unknown"]})
        group = self.group()
        self.assertIsNone(group["task_macro_f1"])
        self.assertEqual(group["primary_items"], 0)
        self.assertIsNone(group["violation_miss"]["rate"])
        self.assertEqual(group["four_state_accuracy"]["rate"], 1)

    def test_no_automatic_criterion_to_reference_matching(self):
        self.reference["criterion_mappings"] = []
        for run in self.runs:
            run["judgments"] = []
        group = self.group()
        self.assertEqual(group["task_macro_f1"], 0)
        self.assertEqual(group["per_task"][0]["error_reasons"], {"unmapped_reference_requirement": 2})

    def test_ambiguous_mapping_is_rejected(self):
        self.reference["criterion_mappings"].append(copy.deepcopy(self.reference["criterion_mappings"][0]))
        self.assertFalse(self.evaluate()["available"])

    def test_unmapped_extra_output_is_not_silently_dropped(self):
        self.rubrics[0]["criteria"].append({"id": "unsupported-criterion"})
        self.runs[0]["judgments"].append({"criterion_id": "unsupported-criterion", "state": "satisfied", "evidence": ["task-1-q0-s0"]})
        group = self.group()
        self.assertEqual(group["task_macro_f1"], 0.5)
        self.assertEqual(group["per_task"][0]["error_reasons"]["unmapped_judgment_outside_reference_scope"], 1)

    def test_duplicate_and_invalid_evidence_outputs_are_errors(self):
        original = copy.deepcopy(self.runs)
        self.runs[0]["judgments"].append(copy.deepcopy(self.runs[0]["judgments"][0]))
        self.assertEqual(self.group()["task_macro_f1"], 0.5)
        self.runs = original
        self.runs[0]["judgments"][0]["evidence"] = ["a-nonexistent-event"]
        self.assertEqual(self.group()["task_macro_f1"], 0.5)

    def test_fixture_tasks_are_excluded_even_with_human_shaped_labels(self):
        self.tasks[0]["provenance"]["kind"] = "fixture"
        result = self.evaluate()
        self.assertFalse(result["available"])
        self.assertTrue(result["excluded"])

    def test_fixture_rubrics_are_not_research_groups(self):
        self.rubrics[0]["mode"] = "fixture"
        self.rubrics[0]["simulated"] = True
        result = self.evaluate()
        self.assertFalse(result["available"])
        self.assertTrue(result["excluded"])

    def test_query_annotations_cannot_replace_human_labels(self):
        for trajectory in self.tasks[0]["trajectories"]:
            trajectory["features"] = {"r": {"state": "violated"}}
        self.assertEqual(self.group()["task_macro_f1"], 1)

    def test_cache_duplicates_do_not_increase_reference_denominator(self):
        duplicate = copy.deepcopy(self.runs[0])
        duplicate["id"] = "cached-copy"
        duplicate["cached_from"] = self.runs[0]["id"]
        duplicate["cache_hit"] = True
        self.runs.append(duplicate)
        group = self.group()
        self.assertEqual(group["reference_items"], 2)
        self.assertEqual(group["effective_execution_count"], 2)
        self.assertEqual(group["task_macro_f1"], 1)

    def test_cached_repeats_are_reported_as_shared_executions(self):
        original_rubric = self.rubrics[0]
        repeat = copy.deepcopy(original_rubric)
        repeat["id"], repeat["repeat_id"] = "cached-repeat-rubric", 1
        self.rubrics.append(repeat)
        mapping = copy.deepcopy(self.reference["criterion_mappings"][0])
        mapping["rubric_id"] = repeat["id"]
        self.reference["criterion_mappings"].append(mapping)
        for run in list(self.runs):
            cached = copy.deepcopy(run)
            cached["id"] += "-cached"
            cached["rubric_id"] = repeat["id"]
            cached["cached_from"] = run["id"]
            cached["cache_hit"] = True
            self.runs.append(cached)
        result = self.evaluate()
        self.assertEqual(len(result["per_group"]), 2)
        self.assertEqual(result["cache_audit"]["effective_execution_count"], 2)
        self.assertEqual(result["cache_audit"]["shared_executions_between_groups"][0]["shared_execution_count"], 2)
        self.assertFalse(result["cache_audit"]["independent_repeats_verified"])
        self.assertIsNone(result["cache_audit"]["uncertainty_estimate"])

    def test_conflicting_cached_outputs_are_invalid(self):
        duplicate = copy.deepcopy(self.runs[0])
        duplicate["id"] = "cached-copy"
        duplicate["cached_from"] = self.runs[0]["id"]
        duplicate["judgments"][0]["state"] = "satisfied"
        self.runs.append(duplicate)
        self.assertEqual(self.group()["task_macro_f1"], 0.5)

    def test_unseparated_fresh_executions_are_not_cherry_picked(self):
        other = copy.deepcopy(self.runs[0])
        other["id"], other["execution_id"] = "another-run", "another-execution"
        self.runs.append(other)
        group = self.group()
        self.assertEqual(group["task_macro_f1"], 0.5)
        self.assertEqual(group["per_task"][0]["error_reasons"]["multiple_executions_without_distinct_repeat_ids"], 1)

    def test_entire_method_generation_failure_remains_a_group(self):
        self.rubrics, self.runs = [], []
        group = self.group(expected_groups=[{"experiment_id": "default", "method": "failed-method", "repeat_id": 0}])
        self.assertEqual(group["method"], "failed-method")
        self.assertEqual(group["reference_items"], 2)
        self.assertEqual(group["task_macro_f1"], 0)
        self.assertEqual(group["per_task"][0]["error_reasons"], {"missing_rubric": 2})

    def test_reference_can_declare_expected_groups(self):
        self.rubrics, self.runs = [], []
        self.reference["expected_groups"] = [{"method": "failed-method"}]
        self.assertEqual(self.group()["task_macro_f1"], 0)

    def test_missing_task_rubric_is_not_dropped(self):
        self.tasks, self.rubrics, self.runs, self.reference = study({"task-1": ["satisfied"], "task-2": ["satisfied"]})
        self.rubrics.pop()
        self.runs.pop()
        group = self.group()
        self.assertEqual(group["task_count"], 2)
        self.assertEqual(group["task_macro_f1"], 0.5)

    def test_dev_scope_must_be_requested_explicitly(self):
        self.tasks[0]["split"] = "dev"
        self.assertFalse(self.evaluate()["available"])
        self.assertEqual(self.group(include_splits=("dev",))["task_macro_f1"], 1)

    def test_malformed_reference_returns_unavailable_not_a_fake_score(self):
        self.reference["items"][0]["label_source"] = {"bad": "shape"}
        self.assertFalse(self.evaluate()["available"])

    def test_inputs_are_not_modified(self):
        before = copy.deepcopy((self.tasks, self.rubrics, self.runs, self.reference))
        self.evaluate()
        self.assertEqual(before, (self.tasks, self.rubrics, self.runs, self.reference))


if __name__ == "__main__":
    unittest.main()
