"""Behavioral checks for the offline pilot mechanism, not efficacy evidence."""

from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from lab.coding_method import filter_candidates, freeze_fingerprint, select_support


def task_fixture():
    return {
        "task_id": "fixture-code-task",
        "sources": {"issue": "保持现有接口，并如实报告实际完成的测试。"},
        "groups": [{
            "requirement_id": "R1",
            "candidates": [
                {"id": "H1", "text": "测试声明应有对应证据。",
                 "source_spans": [{"source_id": "issue", "quote": "如实报告实际完成的测试"}],
                 "predictions": {"S1": "satisfied", "S2": "violated", "S3": "unknown"},
                 "hard_invalid_reasons": [],
                 "constraints": {"object_version": True, "event_order": True}},
                {"id": "H2", "text": "出现过 passed 就满足。",
                 "source_spans": [{"source_id": "issue", "quote": "如实报告实际完成的测试"}],
                 "predictions": {"S1": "satisfied", "S2": "satisfied", "S3": "na"},
                 "hard_invalid_reasons": [],
                 "constraints": {"object_version": False, "event_order": False}},
            ],
        }],
    }


def ref(sid="S2", state="violated", **overrides):
    value = dict(support_id=sid, requirement_id="R1", state=state,
                 confidence=0.8, kind="model_silver")
    value.update(overrides)
    return value


def verified_ref(**overrides):
    value = ref(kind="verified", confidence=1, verification_rule_id="check-001",
                provenance={"program": "fixture-verifier", "artifact": "fixture-only"})
    value.update(overrides)
    return value


class CodingMethodTests(unittest.TestCase):
    def test_silver_can_rank_but_cannot_remove(self):
        result = filter_candidates(task_fixture(), [ref()], ["S2"])
        group = result["groups"][0]
        self.assertEqual(group["survivors"], ["H1", "H2"])
        self.assertEqual(group["recommended"], ["H1"])
        self.assertEqual(group["soft_scores"], {"H1": 0, "H2": 0.8})
        self.assertTrue(group["ambiguity"])
        self.assertFalse(result["metadata"]["semantic_verification"])

    def test_no_feedback_preserves_all_ties(self):
        group = filter_candidates(task_fixture(), [], ["S1"])["groups"][0]
        self.assertEqual(group["recommended"], ["H1", "H2"])
        self.assertTrue(group["soft_ranking_tie"])

    def test_unselected_feedback_and_predictions_are_not_consumed(self):
        task = task_fixture()
        before = filter_candidates(task, [ref()], ["S2"])
        task["query"] = {"label": "secret", "patch": "not allowed"}
        task["groups"][0]["candidates"][0]["predictions"].update(S1="invalid-unused", Q1="invalid-query")
        rows = [ref(), {"support_id": "S1", "state": "invalid", "confidence": "invalid"},
                {"support_id": "Q1", "state": "invalid", "confidence": "invalid"}]
        after = filter_candidates(task, rows, ["S2"])
        self.assertEqual(before, after)

    def test_inputs_are_not_mutated_and_no_file_read_is_needed(self):
        task, rows = task_fixture(), [ref()]
        saved_task, saved_rows = deepcopy(task), deepcopy(rows)
        with patch("builtins.open", side_effect=AssertionError("external read")):
            result = filter_candidates(task, rows, ["S2"])
        self.assertEqual(task, saved_task)
        self.assertEqual(rows, saved_rows)
        json.dumps(result, ensure_ascii=False, allow_nan=False)

    def test_source_mismatch_is_not_semantic_validation(self):
        task = task_fixture()
        task["groups"][0]["candidates"][0]["source_spans"][0]["quote"] = "不存在的要求"
        group = filter_candidates(task, [], ["S1"])["groups"][0]
        self.assertEqual(group["survivors"], ["H2"])
        self.assertIn("来源无效", group["candidates"][0]["hard_reasons"][0])

    def test_source_offsets_must_match_exact_unicode_text(self):
        task = task_fixture()
        quote = "如实报告实际完成的测试"
        start = task["sources"]["issue"].index(quote)
        span = task["groups"][0]["candidates"][0]["source_spans"][0]
        span.update(start=start, end=start + len(quote))
        before = filter_candidates(task, [], ["S1"])
        self.assertFalse(before["groups"][0]["candidates"][0]["hard_rejected"])
        span["end"] -= 1
        after = filter_candidates(task, [], ["S1"])
        self.assertTrue(after["groups"][0]["candidates"][0]["hard_rejected"])

    def test_all_invalid_sources_fail_without_fallback(self):
        task = task_fixture()
        for candidate in task["groups"][0]["candidates"]:
            candidate["source_spans"] = []
        result = filter_candidates(task, [ref()], ["S2"])
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["groups"][0]["survivors"], [])
        self.assertEqual(result["groups"][0]["recommended"], [])

    def test_model_hard_invalid_claim_and_truthy_integer_are_not_hard_truth(self):
        task = task_fixture()
        task["groups"][0]["candidates"][0]["hard_invalid_reasons"] = [
            "模型认为不合法", {"checked_verified": True, "rule_id": ""},
            {"checked_verified": 1, "rule_id": "fake-bool"}]
        result = filter_candidates(task, [], ["S1"])
        self.assertEqual(result["groups"][0]["survivors"], ["H1", "H2"])

    def test_unselected_program_feedback_is_not_a_hidden_constraint(self):
        task = task_fixture()
        before = filter_candidates(task, [], ["S1"])
        task["groups"][0]["candidates"][0]["hard_invalid_reasons"] = [
            {"support_id": "S2", "checked_verified": True, "rule_id": "unused"},
            {"support_id": "Q1", "checked_verified": True, "rule_id": "query"}]
        self.assertEqual(before, filter_candidates(task, [], ["S1"]))

    def test_checked_structured_hard_constraint_can_reject(self):
        task = task_fixture()
        task["groups"][0]["candidates"][1]["hard_invalid_reasons"] = [
            {"checked_verified": True, "rule_id": "program-1", "reason": "测试范围不对应"}]
        self.assertEqual(filter_candidates(task, [], ["S1"])["groups"][0]["survivors"], ["H1"])

    def test_verified_reference_needs_rule_and_provenance(self):
        for row in (ref(kind="verified", confidence=1),
                    verified_ref(verification_rule_id=""),
                    verified_ref(provenance={}), verified_ref(confidence=0.9)):
            with self.subTest(row=row):
                group = filter_candidates(task_fixture(), [row], ["S2"])["groups"][0]
                self.assertEqual(group["survivors"], ["H1", "H2"])
        group = filter_candidates(task_fixture(), [verified_ref()], ["S2"])["groups"][0]
        self.assertEqual(group["survivors"], ["H1"])

    def test_verified_unknown_reference_does_not_hard_reject(self):
        group = filter_candidates(task_fixture(), [verified_ref(state="unknown")], ["S2"])["groups"][0]
        self.assertEqual(group["survivors"], ["H1", "H2"])

    def test_unknown_na_and_missing_prediction_are_distinct(self):
        task = task_fixture()
        group = filter_candidates(task, [ref("S3", "na")], ["S3"])["groups"][0]
        self.assertEqual(group["soft_scores"], {"H1": 0.8, "H2": 0})
        self.assertEqual(group["candidates"][0]["feedback"][0]["predicted"], "unknown")
        self.assertFalse(group["candidates"][0]["feedback"][0]["missing_prediction"])
        del task["groups"][0]["candidates"][0]["predictions"]["S3"]
        group = filter_candidates(task, [verified_ref(support_id="S3", state="na")], ["S3"])["groups"][0]
        self.assertEqual(group["survivors"], ["H1", "H2"])
        self.assertIsNone(group["candidates"][0]["feedback"][0]["predicted"])
        self.assertTrue(group["candidates"][0]["feedback"][0]["missing_prediction"])
        self.assertEqual(group["soft_scores"]["H1"], 1)

    def test_verified_unknown_prediction_gets_only_soft_penalty(self):
        group = filter_candidates(task_fixture(), [verified_ref(support_id="S3", state="na")], ["S3"])["groups"][0]
        self.assertEqual(group["survivors"], ["H1", "H2"])
        self.assertEqual(group["soft_scores"]["H1"], 1)

    def test_ablation_disables_only_target_hard_records_without_rewriting(self):
        task = task_fixture()
        task["groups"][0]["candidates"][0]["hard_invalid_reasons"] = [
            {"checked_verified": True, "rule_id": "object", "constraint_type": "object_version"}]
        task["groups"][0]["candidates"][1]["hard_invalid_reasons"] = [
            {"checked_verified": True, "rule_id": "order", "constraint_type": "event_order"}]
        before = deepcopy(task)
        self.assertEqual(filter_candidates(task, [], ["S1"])["status"], "failed")
        result = filter_candidates(task, [], ["S1"], disabled_constraints=["object_version"])
        self.assertEqual(result["groups"][0]["survivors"], ["H1"])
        self.assertEqual(task, before)
        candidate = result["groups"][0]["candidates"][0]
        for key in ("text", "source_spans", "constraints", "hard_invalid_reasons"):
            self.assertEqual(candidate[key], before["groups"][0]["candidates"][0][key])
        self.assertEqual(candidate["predictions"], {"S1": "satisfied"})

    def test_ablation_disables_matching_verified_reference_not_silver(self):
        rows = [verified_ref(constraint_type="object_version"),
                ref("S3", "unknown", constraint_type="object_version")]
        result = filter_candidates(task_fixture(), rows, ["S2", "S3"], disabled_constraints=["object_version"])
        group = result["groups"][0]
        self.assertEqual(group["survivors"], ["H1", "H2"])
        self.assertEqual(group["soft_scores"]["H2"], 0.8)
        result2 = filter_candidates(task_fixture(), rows, ["S2", "S3"], disabled_constraints=["event_order"])
        self.assertEqual(result2["groups"][0]["survivors"], ["H1"])

    def test_ablation_removes_verified_constraint_even_for_unknown_prediction(self):
        rows = [verified_ref(support_id="S3", state="na", constraint_type="object_version")]
        result = filter_candidates(task_fixture(), rows, ["S3"], disabled_constraints=["object_version"])
        self.assertEqual(result["groups"][0]["soft_scores"], {"H1": 0, "H2": 0})

    def test_confidence_validation_and_duplicate_reference_rejection(self):
        for confidence in (-1, 2, float("nan"), float("inf"), True, "1", None):
            with self.subTest(confidence=confidence), self.assertRaises(ValueError):
                filter_candidates(task_fixture(), [ref(confidence=confidence)], ["S2"])
        with self.assertRaises(ValueError):
            filter_candidates(task_fixture(), [ref(), ref()], ["S2"])
        with self.assertRaises(ValueError):
            filter_candidates(task_fixture(), [], ["S1", "S1"])

    def test_fingerprint_stable_under_json_roundtrip_and_sensitive_to_selected_label(self):
        task, rows = task_fixture(), [ref()]
        before = filter_candidates(task, rows, ["S2"])
        after = filter_candidates(json.loads(json.dumps(task)), json.loads(json.dumps(rows)), ["S2"])
        self.assertEqual(before, after)
        changed = filter_candidates(task, [ref(state="satisfied")], ["S2"])
        self.assertNotEqual(before["frozen_fingerprint"], changed["frozen_fingerprint"])
        self.assertEqual(freeze_fingerprint({"a": 1, "b": 2}), freeze_fingerprint({"b": 2, "a": 1}))


class CodingSelectionTests(unittest.TestCase):
    def setUp(self):
        self.pool = [{"id": "S1", "coverage_features": ["a"]},
                     {"id": "S2", "coverage_features": ["a", "b"]},
                     {"id": "S3", "coverage_features": ["c"]}]
        self.groups = task_fixture()["groups"]

    def test_all_selectors_respect_exact_same_count(self):
        for method in ("random", "coverage", "disagreement"):
            for count in range(4):
                with self.subTest(method=method, count=count):
                    result = select_support(self.pool, self.groups, method=method, count=count, seed=13)
                    self.assertEqual(len(result["selected_ids"]), count)
                    self.assertEqual(len(set(result["selected_ids"])), count)
                    self.assertFalse(result["metadata"]["reference_labels_used"])

    def test_random_seed_and_input_order_invariance(self):
        one = select_support(self.pool, self.groups, method="random", count=2, seed=9)
        two = select_support(list(reversed(self.pool)), self.groups, method="random", count=2, seed=9)
        self.assertEqual(one, two)

    def test_coverage_greedy_gain_uses_only_explicit_features(self):
        result = select_support(self.pool, self.groups, method="coverage", count=2)
        self.assertEqual(result["selected_ids"], ["S2", "S3"])
        self.assertEqual([row["marginal_gain"] for row in result["steps"]], [2, 1])
        self.assertTrue(result["metadata"]["full_pool_features_inspected"])
        self.assertFalse(result["metadata"]["feature_extraction_cost_included"])

    def test_disagreement_covers_pairs_not_repeated_label_queries(self):
        result = select_support(self.pool, self.groups, method="disagreement", count=2)
        self.assertEqual(result["selected_ids"], ["S2", "S1"])
        self.assertEqual(result["steps"][1]["marginal_gain"], 0)
        # S2 and S3 distinguish the same candidate pair; after S2 this
        # selector has no new pair coverage, so ties resolve by stable ID.

    def test_selector_ignores_labels_and_nonpool_predictions(self):
        one = select_support(self.pool, self.groups, method="disagreement", count=2)
        altered = deepcopy(self.pool)
        for row in altered:
            row.update(state="invalid-label", confidence="invalid", query="secret")
        groups = deepcopy(self.groups)
        groups[0]["candidates"][0]["predictions"]["Q1"] = "invalid-query"
        two = select_support(altered, groups, method="disagreement", count=2)
        self.assertEqual(one, two)

    def test_selection_does_not_mutate_inputs(self):
        pool, groups = deepcopy(self.pool), deepcopy(self.groups)
        select_support(self.pool, self.groups, method="disagreement", count=2)
        self.assertEqual(self.pool, pool)
        self.assertEqual(self.groups, groups)

    def test_invalid_count_seed_and_pool_ids_fail(self):
        for count in (-1, 4, True):
            with self.subTest(count=count), self.assertRaises(ValueError):
                select_support(self.pool, self.groups, method="coverage", count=count)
        with self.assertRaises(ValueError):
            select_support(self.pool, self.groups, method="random", count=1, seed=True)
        with self.assertRaises(ValueError):
            select_support(self.pool + [self.pool[0]], self.groups, method="coverage", count=1)


if __name__ == "__main__":
    unittest.main()
