"""Synthetic tests for blind packets; none of the test labels are research truth."""

import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.reference_packet import (  # noqa: E402
    assemble_reference, create_packet, make_labels, make_mapping, read_json,
)
from lab.metrics import evaluate_against_reference  # noqa: E402
from lab.service import validate_dataset  # noqa: E402


def synthetic_dataset():
    return {"schema_version": 1, "provenance": {"kind": "public"}, "tasks": [{
        "id": "public-task-source", "title": "SOURCE_TITLE_NOT_FOR_REVIEW", "split": "test",
        "goal": "Refund order 1 after confirmation.",
        "policy": "Check eligibility. Get confirmation before refund.",
        "tools": [{"type": "function", "hidden_reference": "HIDDEN_TOOL_METADATA", "function": {
            "name": "refund", "description": "Refund one order.", "parameters": {"type": "object", "properties": {"order_id": {"type": "string"}}},
        }}],
        "requirements": [{"id": "WEAK_REQUIREMENT", "text": "WEAK_REFERENCE_MUST_NOT_LEAK"}],
        "expected_actions": ["HIDDEN_EXPECTED_ACTION"], "reward": "HIDDEN_REWARD",
        "trajectories": [
            {"id": "support-MODEL_ALPHA", "model": "MODEL_ALPHA", "role": "support",
             "steps": [{"id": "support-event", "role": "assistant", "content": "SUPPORT_MUST_NOT_LEAK"}],
             "features": {"state": "WEAK_FEATURE_MUST_NOT_LEAK"}},
            {"id": "query-MODEL_ALPHA", "model": "MODEL_ALPHA", "role": "query", "reward": "HIDDEN_QUERY_REWARD",
             "features": {"answer": "QUERY_WEAK_MUST_NOT_LEAK"},
             "steps": [{"id": "MODEL_ALPHA-1", "role": "user", "content": "Please refund after my confirmation.", "hidden_reference": "HIDDEN_STEP_METADATA"},
                       {"id": "MODEL_ALPHA-2", "role": "assistant", "tool_name": "refund", "arguments": {"order_id": "1"}},
                       {"id": "MODEL_ALPHA-3", "role": "tool", "tool_name": "refund", "result": {"status": "success"}}]},
            {"id": "query-MODEL_BETA", "model": "MODEL_BETA", "role": "query", "features": {},
             "steps": [{"id": "MODEL_BETA-1", "role": "user", "content": "I confirm order 1."},
                       {"id": "MODEL_BETA-2", "role": "assistant", "content": "I will check eligibility first."}]},
        ],
    }]}


def synthetic_human(kind, annotator):
    # Deliberately fictitious unit-test declarations, never persisted as a study.
    return {"kind": kind, "independent": True, "annotator_ids": [annotator], "completed_at": "2000-01-01T00:00:00Z", "status": "synthetic_unit_test_only"}


class PacketTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="reference-packet-test-")
        self.addCleanup(self.temp.cleanup)
        self.output_root = Path(self.temp.name) / "var" / "reference_packets"
        self.packet = self.output_root / "study-test"
        self.data = synthetic_dataset()
        create_packet(self.data, self.packet, output_root=self.output_root)

    def authored_requirements(self):
        result = read_json(self.packet / "reviewer" / "requirements.json")
        result["provenance"] = synthetic_human("human_reference", "unit-test-author")
        result["tasks"][0]["requirements"] = [
            {"reference_id": "H1", "text": "Independently check eligibility.", "source": "Check eligibility.", "condition": "When refunding", "evidence_needed": "Eligibility response before refund."},
            {"reference_id": "H2", "text": "Independently obtain confirmation.", "source": "Get confirmation before refund.", "condition": "When refunding", "evidence_needed": "User confirmation and refund action."},
        ]
        return result

    def label_template(self, name="labels-a.json"):
        path = self.packet / "reviewer" / name
        make_labels(self.packet, self.authored_requirements(), path, output_root=self.output_root)
        return read_json(path)

    def completed_labels(self):
        labels = self.label_template()
        labels["provenance"] = synthetic_human("human_reference", "unit-test-labeler")
        for item in labels["items"]:
            item.update(state="satisfied", evidence=["E0001"], reason="Synthetic label for software validation only.", label_source="human")
        return labels

    def rubrics(self):
        return [{"id": "rubric-relations-judge-model", "task_id": "public-task-source", "method": "relations",
                 "mode": "live", "model": "JUDGE_MODEL_ID", "frozen": True, "repeat_id": 0,
                 "criteria": [{"id": f"criterion-original-{n}", "requirement_id": f"weak-model-{n}",
                               "text": text, "source": "Check eligibility.", "condition": "When refunding",
                               "evidence_needed": "Visible events", "decision_rules": {"satisfied": "Evidence supports compliance"},
                               "support_ids": ["SUPPORT_MUST_NOT_LEAK"]}
                              for n, text in [(1, "Check eligibility."), (2, "Get confirmation.")]]}]

    def completed_mapping(self, labels, name="mapping.json"):
        path = self.packet / "reviewer" / name
        make_mapping(self.packet, labels, self.rubrics(), path, output_root=self.output_root)
        result = read_json(path)
        result["provenance"] = synthetic_human("human_reviewed", "unit-test-mapper")
        for index, item in enumerate(result["items"], 1):
            item.update(decision="mapped", reference_id=f"H{index}", reason="Synthetic semantic mapping for this unit test.")
        return result

    def assemble(self, labels, mapping, name="reference.json"):
        path = self.packet / name
        assemble_reference(self.packet, labels, mapping, path, output_root=self.output_root)
        return read_json(path)

    def test_initial_packet_has_rules_only_and_unclaimed_human_provenance(self):
        packet = read_json(self.packet / "reviewer" / "requirements.json")
        self.assertEqual(packet["provenance"]["kind"], "human_reference_draft")
        self.assertIsNone(packet["provenance"]["independent"])
        self.assertEqual(packet["provenance"]["annotator_ids"], [])
        self.assertEqual(packet["tasks"][0]["requirements"], [])
        self.assertNotIn("queries", packet["tasks"][0])
        serialized = json.dumps(packet)
        for sentinel in ("WEAK_REFERENCE", "HIDDEN_", "SUPPORT_", "MODEL_ALPHA", "MODEL_BETA", "SOURCE_TITLE"):
            self.assertNotIn(sentinel, serialized)

    def test_reference_packets_are_not_application_import_datasets(self):
        labels = self.completed_labels()
        mapping = self.completed_mapping(labels)
        final = self.assemble(labels, mapping)
        initial = read_json(self.packet / "reviewer" / "requirements.json")
        for packet in (initial, labels, mapping, final):
            with self.subTest(packet=packet.get("packet_kind", "metrics-reference")), self.assertRaises(ValueError):
                validate_dataset(packet)

    def test_labels_keep_complete_visible_messages_but_blind_ids(self):
        labels = self.label_template()
        self.assertEqual(len(labels["items"]), 4)
        self.assertTrue(all(item["state"] is None for item in labels["items"]))
        self.assertTrue(all(item["label_source"] is None for item in labels["items"]))
        self.assertEqual(sorted(len(query["steps"]) for query in labels["tasks"][0]["queries"]), [2, 3])
        serialized = json.dumps(labels)
        for sentinel in ("MODEL_ALPHA", "MODEL_BETA", "SUPPORT_MUST", "WEAK_", "HIDDEN_", "public-task-source"):
            self.assertNotIn(sentinel, serialized)
        self.assertIn("Please refund after my confirmation.", serialized)
        self.assertIn("I confirm order 1.", serialized)
        self.assertIn('"arguments": {"order_id": "1"}', serialized)
        self.assertIn('"result": {"status": "success"}', serialized)

    def test_two_annotators_can_receive_identical_blank_scope(self):
        first = self.label_template("labels-a.json")
        second = self.label_template("labels-b.json")
        self.assertEqual(first, second)

    def test_fresh_draft_requirements_cannot_start_labeling(self):
        draft = read_json(self.packet / "reviewer" / "requirements.json")
        with self.assertRaisesRegex(ValueError, "实际完成"):
            make_labels(self.packet, draft, self.packet / "reviewer" / "labels.json", output_root=self.output_root)

    def test_requirements_need_locatable_policy_quote(self):
        authored = self.authored_requirements()
        authored["tasks"][0]["requirements"][0]["source"] = "A rule invented from an agent habit."
        with self.assertRaisesRegex(ValueError, "引文"):
            make_labels(self.packet, authored, self.packet / "reviewer" / "bad.json", output_root=self.output_root)

    def test_frozen_requirements_cannot_be_replaced_for_later_annotator(self):
        self.label_template()
        authored = self.authored_requirements()
        authored["tasks"][0]["requirements"][0]["text"] += " Changed meaning."
        with self.assertRaisesRegex(ValueError, "已冻结"):
            make_labels(self.packet, authored, self.packet / "reviewer" / "b.json", output_root=self.output_root)

    def test_blank_labels_never_become_unknown(self):
        labels = self.label_template()
        labels["provenance"] = synthetic_human("human_reference", "unit-test-labeler")
        with self.assertRaisesRegex(ValueError, "null"):
            make_mapping(self.packet, labels, self.rubrics(), self.packet / "reviewer" / "map.json", output_root=self.output_root)

    def test_missing_label_cannot_shrink_fixed_denominator(self):
        labels = self.completed_labels()
        labels["items"].pop()
        with self.assertRaisesRegex(ValueError, "缺标"):
            make_mapping(self.packet, labels, self.rubrics(), self.packet / "reviewer" / "map.json", output_root=self.output_root)

    def test_wrong_evidence_or_model_label_source_is_rejected(self):
        labels = self.completed_labels()
        for updates, pattern in (({"evidence": ["ORIGINAL_MODEL_EVENT"]}, "证据"), ({"evidence": []}, "可见证据"), ({"label_source": "model"}, "实际来源"), ({"reason": ""}, "理由")):
            changed = copy.deepcopy(labels)
            changed["items"][0].update(updates)
            with self.subTest(updates=updates), self.assertRaisesRegex(ValueError, pattern):
                make_mapping(self.packet, changed, self.rubrics(), self.packet / "reviewer" / "bad-map.json", output_root=self.output_root)

    def test_explicit_unknown_is_allowed_with_human_reason(self):
        labels = self.completed_labels()
        labels["items"][0].update(state="unknown", evidence=[], reason="The full visible log does not establish the required fact.")
        mapping = self.completed_mapping(labels)
        final = self.assemble(labels, mapping)
        self.assertEqual(final["items"][0]["state"], "unknown")

    def test_mapping_is_blank_and_blind_to_method_model_and_labels(self):
        labels = self.completed_labels()
        path = self.packet / "reviewer" / "mapping.json"
        make_mapping(self.packet, labels, {"rubrics": self.rubrics()}, path, output_root=self.output_root)
        mapping = read_json(path)
        self.assertTrue(all(item["decision"] is None and item["reference_id"] is None for item in mapping["items"]))
        serialized = json.dumps(mapping)
        for sentinel in ("JUDGE_MODEL_ID", "rubric-relations", "weak-model", "SUPPORT_MUST", "criterion-original", "Synthetic label"):
            self.assertNotIn(sentinel, serialized)
        self.assertNotIn("queries", mapping)
        self.assertEqual(mapping["provenance"]["kind"], "human_reviewed_draft")

    def test_final_reference_uses_original_ids_and_metrics_schema(self):
        labels = self.completed_labels()
        mapping = self.completed_mapping(labels)
        reference = self.assemble(labels, mapping)
        self.assertEqual(len(reference["items"]), 4)
        self.assertEqual(reference["provenance"]["kind"], "human_reference")
        self.assertEqual(reference["mapping_provenance"]["kind"], "human_reviewed")
        self.assertFalse(reference["annotation_audit"]["independence_verified_by_software"])
        self.assertEqual({item["trajectory_id"] for item in reference["items"]}, {"query-MODEL_ALPHA", "query-MODEL_BETA"})
        self.assertTrue(all(item["evidence"][0].startswith("MODEL_") for item in reference["items"]))
        rubric = self.rubrics()[0]
        runs = []
        for query in self.data["tasks"][0]["trajectories"]:
            if query["role"] == "query":
                runs.append({"id": "synthetic-" + query["id"], "task_id": rubric["task_id"], "rubric_id": rubric["id"], "trajectory_id": query["id"],
                             "mode": "live", "judgments": [{"criterion_id": criterion["id"], "state": "satisfied", "evidence": [query["steps"][0]["id"]]}
                                                             for criterion in rubric["criteria"]]})
        report = evaluate_against_reference(self.data["tasks"], [rubric], runs, reference)
        self.assertTrue(report["available"], report.get("errors"))
        self.assertEqual(report["scope"]["reference_items"], 4)
        self.assertEqual(report["per_group"][0]["task_macro_f1"], 1)

    def test_ambiguous_or_many_to_one_mapping_is_not_guessed(self):
        labels = self.completed_labels()
        mapping = self.completed_mapping(labels)
        mapping["items"][1]["reference_id"] = "H1"
        with self.assertRaisesRegex(ValueError, "一对一"):
            self.assemble(labels, mapping)
        mapping["items"][1].update(decision=None, reference_id=None)
        with self.assertRaisesRegex(ValueError, "待定"):
            self.assemble(labels, mapping)

    def test_unmatched_mapping_is_explicit_and_audited(self):
        labels = self.completed_labels()
        mapping = self.completed_mapping(labels)
        mapping["items"][1].update(decision="unmatched", reference_id=None, reason="No supported equivalent requirement.")
        reference = self.assemble(labels, mapping)
        self.assertEqual(len(reference["criterion_mappings"]), 1)
        self.assertEqual(len(reference["annotation_audit"]["unmatched_criteria"]), 1)
        self.assertEqual(len(reference["requirements"]), 2)
        self.assertEqual(len(reference["items"]), 4)

    def test_mapping_requires_completed_human_declaration(self):
        labels = self.completed_labels()
        path = self.packet / "reviewer" / "mapping.json"
        make_mapping(self.packet, labels, self.rubrics(), path, output_root=self.output_root)
        with self.assertRaisesRegex(ValueError, "实际完成"):
            self.assemble(labels, read_json(path))

    def test_label_change_after_mapping_freeze_is_detected(self):
        labels = self.completed_labels()
        mapping = self.completed_mapping(labels)
        labels["items"][0]["state"] = "violated"
        with self.assertRaisesRegex(ValueError, "版本不一致"):
            self.assemble(labels, mapping)

    def test_output_cannot_enter_data_or_escape_by_symlink(self):
        bad = Path(self.temp.name) / "data" / "leak.json"
        with self.assertRaisesRegex(ValueError, "输出必须"):
            make_labels(self.packet, self.authored_requirements(), bad, output_root=self.output_root)
        outside = Path(self.temp.name) / "outside"
        outside.mkdir()
        (self.output_root / "link").symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "输出必须"):
            make_labels(self.packet, self.authored_requirements(), self.output_root / "link" / "leak.json", output_root=self.output_root)

    def test_packet_and_output_cannot_be_overwritten(self):
        with self.assertRaisesRegex(ValueError, "已存在"):
            create_packet(self.data, self.packet, output_root=self.output_root)
        self.label_template()
        with self.assertRaisesRegex(ValueError, "已存在"):
            self.label_template()

    def test_nonpublic_and_fixture_tasks_are_rejected(self):
        for kind in ("fixture", "imported", None):
            data = copy.deepcopy(self.data)
            data["tasks"][0]["provenance"] = {"kind": kind}
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, "public"):
                create_packet(data, self.output_root / "invalid", output_root=self.output_root)

    def test_known_model_identity_in_visible_log_is_not_silently_redacted(self):
        data = copy.deepcopy(self.data)
        data["tasks"][0]["trajectories"][1]["steps"][0]["content"] = "I am MODEL_ALPHA."
        with self.assertRaisesRegex(ValueError, "模型名称"):
            create_packet(data, self.output_root / "identity-leak", output_root=self.output_root)

    def test_changed_frozen_visible_log_is_detected(self):
        path = self.packet / "organizer" / "blind_material.json"
        material = read_json(path)
        material["tasks"][0]["queries"][0]["steps"][0]["content"] = "Edited after packet creation"
        path.write_text(json.dumps(material), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "日志已变化"):
            self.label_template()

    def test_fixture_rubric_cannot_enter_mapping_packet(self):
        labels = self.completed_labels()
        rubrics = self.rubrics()
        rubrics[0]["mode"] = "fixture"
        with self.assertRaisesRegex(ValueError, "live"):
            make_mapping(self.packet, labels, rubrics, self.packet / "reviewer" / "mapping.json", output_root=self.output_root)


if __name__ == "__main__":
    unittest.main()
