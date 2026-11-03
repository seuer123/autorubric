"""Read-only progress tests with synthetic manifests and a temporary database."""

import copy
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.reporting import experiment_progress  # noqa: E402
import server  # noqa: E402


class ReportingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "data/audit").mkdir(parents=True)
        (self.root / "data/audit/hidden.json").write_text('{"secret":"HIDDEN_AUDIT_CANARY"}')
        tasks = []
        for index in range(12):
            tasks.append({"id": f"task-{index}", "title": f"Public unit-test task {index}",
                          "split": "dev" if index < 4 else "test", "provenance": {"kind": "public"},
                          "trajectories": [{"id": f"task-{index}-tr-{i}", "role": "support" if i < 4 else "query",
                                            "model": "model-a" if i % 2 else "model-b"} for i in range(12)]})
        tasks.append({"id": "fixture", "title": "Fixture", "split": "demo", "provenance": {"kind": "fixture"},
                      "trajectories": [{"id": "fixture-q", "role": "query", "model": "invented"}]})
        (self.root / "data/public.json").write_text(json.dumps({"schema_version": 1, "tasks": tasks}))
        self.database = self.root / "var/lab.sqlite3"
        self.database.parent.mkdir()
        with sqlite3.connect(self.database) as connection:
            connection.execute("CREATE TABLE objects(kind TEXT,id TEXT,task_id TEXT,payload TEXT)")
            connection.execute("CREATE TABLE calls(id TEXT,phase TEXT,task_id TEXT,amount REAL,status TEXT,payload TEXT)")
            connection.execute("INSERT INTO calls VALUES ('call1','evaluation','task-0',1.25,'complete','{}')")
            connection.execute("INSERT INTO calls VALUES ('unrelated','evaluation','other',5,'reserved','{}')")
        self.plan = {"experiment_id": "experiment-new", "task_ids": ["task-0"], "methods": ["rules", "relations", "prompt"],
                     "query_ids": {"task-0": ["q1", "q2", "q3"]}, "protocol_version": "pilot-v2", "split": "dev",
                     "model": "test-model", "code_files": {"engine": "revision-a"}, "repeat_id": 0,
                     "budget_ratio": 0.6, "exploratory": True}
        self.manifest = {"plan": self.plan, "started_at": "2026-11-03T11:00:00+00:00", "status": "running",
            "tasks": {"task-0": {"query_ids": ["q1", "q2", "q3"], "preprocessing": {"status": "complete"},
                "methods": {"rules": {"rubric_id": "rubric1", "runs": {"q1": "run1"}, "generation": {"status": "complete"},
                                       "evaluations": {"q2": {"status": "failed"}}, "failures": []},
                            "relations": {"status": "failed_generation", "runs": {}, "generation": {"status": "failed"}}}}}}
        self.save_manifest("experiment-new", self.manifest)
        self.put("rubric", {"id": "rubric1", "task_id": "task-0", "method": "rules", "mode": "live", "frozen": True,
                            "experiment_id": "experiment-new", "selection": {"selected_ids": [], "relations": [],
                            "coverage": {"contrast": {"total": 3}, "alternative": {"total": 0}}}})
        self.put("run", {"id": "run1", "task_id": "task-0", "trajectory_id": "q1", "rubric_id": "rubric1",
                         "mode": "live", "method": "rules", "experiment_id": "experiment-new",
                         "judgments": [{"criterion_id": "c", "state": "unknown", "evidence": []}]})
        self.put("request", {"id": "not-readable-request", "api_key": "CREDENTIAL_CANARY"})

    def tearDown(self):
        self.temp.cleanup()

    def save_manifest(self, name, value):
        directory = self.root / "experiments" / name
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "manifest.json").write_text(json.dumps(value))

    def put(self, kind, value):
        with sqlite3.connect(self.database) as connection:
            connection.execute("INSERT INTO objects VALUES (?,?,?,?)", (kind, value["id"], value.get("task_id"), json.dumps(value)))

    def report(self, selected=None):
        return experiment_progress(self.root, self.database, selected)

    def test_real_inventory_is_counted_not_hardcoded_or_fixture_augmented(self):
        inventory = self.report()["inventory"]
        self.assertEqual(inventory["public_task_count"], 12)
        self.assertEqual(inventory["trajectory_count"], 144)
        self.assertEqual(inventory["support_count"], 48)
        self.assertEqual(inventory["query_count"], 96)
        self.assertEqual(inventory["model_count"], 2)
        self.assertEqual(inventory["splits"], {"dev": 4, "test": 8})

    def test_fixed_query_denominator_retains_failure_blocked_and_backlog(self):
        selected = self.report()["selected"]
        self.assertEqual(selected["counts"]["planned"], 9)
        self.assertEqual(selected["counts"]["completed"], 1)
        self.assertEqual(selected["counts"]["failed"], 1)
        self.assertEqual(selected["counts"]["blocked"], 3)
        self.assertEqual(selected["counts"]["pending"], 4)
        self.assertTrue(all(row["denominator"] == 3 for row in selected["rows"]))

    def test_saved_scores_are_not_accuracy_metrics(self):
        report = self.report()
        self.assertFalse(report["research_metrics_available"])
        self.assertFalse(report["selected"]["formal_effectiveness_verified"])
        self.assertNotIn("accuracy", report["selected"])
        self.assertNotIn("f1", report["selected"])

    def test_missing_selection_counts_stay_missing_but_recorded_zero_is_valid(self):
        rows = self.report()["selected"]["rows"]
        self.assertEqual(rows[0]["selected_count"], 0)
        self.assertEqual(rows[0]["candidate_alternative_groups"], 0)
        self.assertIsNone(rows[1]["selected_count"])
        self.assertIsNone(rows[1]["candidate_contrast_groups"])

    def test_missing_denominator_is_not_zero(self):
        self.manifest["plan"].pop("query_ids")
        self.manifest["tasks"]["task-0"].pop("query_ids")
        self.save_manifest("experiment-new", self.manifest)
        report = self.report()["selected"]
        self.assertIsNone(report["counts"]["planned"])
        self.assertTrue(all(row["denominator"] is None for row in report["rows"]))

    def test_sqlite_and_files_unchanged_and_hidden_files_not_read(self):
        before = hashlib.sha256(self.database.read_bytes()).hexdigest()
        from lab import reporting
        original = reporting._read_json
        def guard(path):
            self.assertNotIn("audit", path.parts)
            return original(path)
        with patch.object(reporting, "_read_json", side_effect=guard):
            serialized = json.dumps(self.report())
        self.assertNotIn("HIDDEN_AUDIT_CANARY", serialized)
        self.assertNotIn("CREDENTIAL_CANARY", serialized)
        self.assertEqual(before, hashlib.sha256(self.database.read_bytes()).hexdigest())

    def test_database_missing_is_not_zero_cost(self):
        report = experiment_progress(self.root, self.root / "missing.sqlite3")
        self.assertFalse(report["project_ledger"]["available"])
        self.assertIsNone(report["project_ledger"]["amount_usd"])
        self.assertFalse((self.root / "missing.sqlite3").exists())
        self.assertEqual(report["selected"]["counts"]["unknown"], 1)

    def test_manifest_run_with_missing_saved_record_is_not_completed(self):
        self.manifest["tasks"]["task-0"]["methods"]["rules"]["runs"]["q1"] = "missing-run"
        self.save_manifest("experiment-new", self.manifest)
        counts = self.report()["selected"]["counts"]
        self.assertEqual(counts["completed"], 0)
        self.assertEqual(counts["unknown"], 1)

    def test_different_protocols_never_merge_and_latest_selected_by_default(self):
        old = copy.deepcopy(self.manifest)
        old["plan"]["experiment_id"] = "experiment-old"
        old["plan"]["code_files"]["engine"] = "older-revision"
        old["started_at"] = "2026-11-02T11:00:00+00:00"
        self.save_manifest("experiment-old", old)
        report = self.report()
        self.assertEqual(report["selected_experiment_id"], "experiment-new")
        self.assertEqual(report["selected"]["counts"]["planned"], 9)
        self.assertEqual(len(report["experiments"]), 2)
        self.assertNotEqual(report["experiments"][0]["protocol_hash"], report["experiments"][1]["protocol_hash"])
        self.assertEqual(self.report("experiment-old")["selected_experiment_id"], "experiment-old")

    def test_cross_experiment_saved_run_not_counted_as_current_completion(self):
        with sqlite3.connect(self.database) as connection:
            value = json.loads(connection.execute("SELECT payload FROM objects WHERE kind='run'").fetchone()[0])
            value["experiment_id"] = "another-protocol-experiment"
            connection.execute("UPDATE objects SET payload=? WHERE kind='run'", (json.dumps(value),))
        self.assertEqual(self.report()["selected"]["counts"]["completed"], 0)

    def test_project_ledger_and_method_reconstruction_are_distinct(self):
        self.manifest["cost_report"] = {"incremental_payment_estimate": {"complete_amount_usd": 0.1, "known_ledger_amount_usd": 0.1},
            "per_task_method": [{"task_id": "task-0", "method": "rules",
                "incremental_payment_estimate": {"complete_amount_usd": 0},
                "original_execution_cost": {"complete_amount_usd": 0.7, "known_ledger_amount_usd": 0.7},
                "shared_preprocessing_cost_usd": 0.2, "standalone_with_full_shared_preprocessing_usd": 0.9}]}
        self.save_manifest("experiment-new", self.manifest)
        report = self.report()
        self.assertEqual(report["project_ledger"]["amount_usd"], 6.25)
        self.assertEqual(report["selected"]["cost_report"]["incremental_payment_estimate_usd"], 0.1)
        method = report["selected"]["cost_report"]["methods"][0]
        self.assertEqual(method["incremental_payment_estimate_usd"], 0)
        self.assertEqual(method["original_execution_cost_usd"], 0.7)

    def test_missing_cost_report_is_explicit(self):
        report = self.report()["selected"]["cost_report"]
        self.assertFalse(report["available"])
        self.assertIsNone(report["incremental_payment_estimate_usd"])

    def test_unknown_experiment_id_cannot_be_a_filesystem_path(self):
        with self.assertRaises(ValueError):
            self.report("../../data/audit/hidden")

    def test_fixture_experiment_is_excluded_from_research_catalog(self):
        fixture = {"plan": {"experiment_id": "fixture-exp", "task_ids": ["fixture"], "methods": ["rules"],
                            "query_ids": {"fixture": ["fixture-q"]}}, "started_at": "2099-01-01", "tasks": {}}
        self.save_manifest("fixture-exp", fixture)
        report = self.report()
        self.assertEqual(report["selected_experiment_id"], "experiment-new")
        self.assertFalse(any(e["experiment_id"] == "fixture-exp" for e in report["experiments"]))

    def test_readonly_http_route_does_not_touch_model_or_service_methods(self):
        handler = object.__new__(server.Handler)
        handler.path = "/api/experiments"
        handler.server = SimpleNamespace(lab=SimpleNamespace(store=SimpleNamespace(path=self.database)))
        handler.valid_host = lambda: True
        responses = []
        handler.respond = lambda result, *args, **kwargs: responses.append(result)
        with patch.object(server, "ROOT", self.root):
            handler.do_GET()
        self.assertTrue(responses[0]["read_only"])
        self.assertEqual(responses[0]["inventory"]["public_task_count"], 12)

    def silver_packet(self, name="reference-test", *, test=False, complete=True):
        from lab.reporting import _digest
        self.plan["source_digests"] = {"task-0": "frozen-source"}
        if test:
            self.plan.update(split="test", freeze_digest="main-freeze")
        self.save_manifest("experiment-new", self.manifest)
        packet = self.root / "var/model_reference" / name
        packet.mkdir(parents=True)
        plan = {"kind": "model_reference_plan", "model": "gpt-6-astra", "split": self.plan["split"],
                "primary_repeat": 0, "requirements_per_task": 5,
                "main_freeze_digest": self.plan.get("freeze_digest"),
                "tasks": [{"task_id": "task-0", "alias": "T001", "source_digest": "frozen-source", "source_catalog": {"S1": {"text": "Normative source"}}, "queries": [
                    {"trajectory_id": "q1", "alias": "Q001", "event_id_map": {"E0001": "e1"}},
                    {"trajectory_id": "q2", "alias": "Q002", "event_id_map": {"E0001": "e2"}}]}]}
        plan["plan_digest"] = _digest(plan)
        (packet / "plan.json").write_text(json.dumps(plan))
        if not complete:
            return packet
        groups = [{"group_id": "experiment-new:" + method + ":r0", "method": method, "repeat_id": 0}
                  for method in self.plan["methods"]]
        scope = {"plan_digest": plan["plan_digest"], "expected_groups": groups, "candidates": []}
        scope["scope_digest"] = _digest(scope)
        (packet / "candidates_frozen.json").write_text(json.dumps(scope))
        (packet / "reference_for_metrics.json").write_text(json.dumps({"kind": "model_reference", "model": "gpt-6-astra",
            "primary_repeat": 0, "plan_digest": plan["plan_digest"], "expected_groups": groups}))
        report = {"available": True, "kind": "model_reference", "model": "gpt-6-astra", "human_accuracy": None,
                  "primary_repeat": 0, "scope": {"task_count": 1, "query_count": 2, "requirement_count": 5, "fixed_denominator": 10},
                  "repeat_check": {"planned_cells": 10, "valid_repeat1_cells": 10, "primary_unique_execution_count": 2,
                                   "repeat1_unique_execution_count": 2, "reused_primary_execution_count": 0},
                  "reference_costs": {"identified_reference_cost_usd": 0.8},
                  "groups": [{**group, "fixed_denominator": 10, "task_macro_four_state_agreement": 0.6,
                              "task_macro_observable_f1": 0.7, "pooled_four_state_agreement": {"numerator": 6, "denominator": 10, "rate": 0.6},
                              "per_task": [{"task_id": "task-0", "errors": {"reference_not_fully_mapped": 2, "failed_run": 1, "state_disagreement": 1}}]}
                             for group in groups]}
        (packet / "report.json").write_text(json.dumps(report))
        return packet

    def test_shards_hidden_only_when_master_is_present_and_progress_timing_explained(self):
        self.manifest["parallel_protocol"] = "parallel-task-shards-v1"
        self.save_manifest("experiment-new", self.manifest)
        child = copy.deepcopy(self.manifest)
        child["plan"].update(experiment_id="child", group_experiment_id="experiment-new")
        child["started_at"] = "2099-01-01"
        self.save_manifest("child", child)
        result = self.report()
        self.assertEqual([e["experiment_id"] for e in result["experiments"]], ["experiment-new"])
        self.assertEqual(result["selected"]["counts"]["completed"], 1)
        self.assertEqual(result["selected"]["hidden_child_experiment_ids"], ["child"])
        self.assertIn("结束后", result["selected"]["progress_update_note"])
        (self.root / "experiments/experiment-new/manifest.json").unlink()
        result = self.report()
        self.assertEqual(result["selected_experiment_id"], "child")
        self.assertEqual(result["selected"]["counts"]["completed"], 1)

    def test_bound_silver_report_is_separate_from_human_accuracy_and_method_costs(self):
        self.silver_packet()
        result = self.report()
        reference = result["selected"]["silver_reference"]
        self.assertTrue(reference["available"])
        self.assertIsNone(reference["human_accuracy"])
        self.assertEqual(reference["binding"], "frozen_candidate_groups")
        self.assertEqual(reference["groups"][0]["fixed_denominator"], 10)
        self.assertEqual(reference["groups"][0]["error_counts"]["reference_not_fully_mapped"], 2)
        self.assertEqual(reference["reference_costs"]["identified_reference_cost_usd"], 0.8)
        self.assertEqual(result["project_ledger"]["amount_usd"], 6.25)
        self.assertFalse(result["research_metrics_available"])

    def test_test_reference_pending_report_does_not_manufacture_zero(self):
        self.silver_packet(test=True, complete=False)
        reference = self.report()["selected"]["silver_reference"]
        self.assertEqual(reference["status"], "pending")
        self.assertEqual(reference["scope"]["fixed_denominator"], 10)
        self.assertFalse(reference["available"])
        self.assertNotIn("groups", reference)

    def test_dev_packet_is_not_bound_by_task_overlap_without_candidate_groups(self):
        self.silver_packet(complete=False)
        self.assertEqual(self.report()["selected"]["silver_reference"]["status"], "not_registered")

    def test_other_main_experiment_does_not_reuse_dev_reference(self):
        self.silver_packet()
        other = copy.deepcopy(self.manifest)
        other["plan"]["experiment_id"] = "other-main"
        other["started_at"] = "2099-01-01"
        self.save_manifest("other-main", other)
        self.assertEqual(self.report()["selected"]["silver_reference"]["status"], "not_registered")

    def test_different_freeze_or_source_cannot_reuse_reference(self):
        self.silver_packet(test=True)
        self.plan["freeze_digest"] = "other-freeze"
        self.save_manifest("experiment-new", self.manifest)
        self.assertFalse(self.report()["selected"]["silver_reference"]["available"])
        self.plan["freeze_digest"] = "main-freeze"
        self.plan["source_digests"]["task-0"] = "other-source"
        self.save_manifest("experiment-new", self.manifest)
        self.assertFalse(self.report()["selected"]["silver_reference"]["available"])

    def test_report_cannot_drop_method_or_change_fixed_denominator(self):
        packet = self.silver_packet()
        path = packet / "report.json"
        original = json.loads(path.read_text())
        for mutate in (lambda r: r["groups"].pop(), lambda r: r["scope"].update(fixed_denominator=9)):
            report = copy.deepcopy(original)
            mutate(report)
            path.write_text(json.dumps(report))
            view = self.report()["selected"]["silver_reference"]
            self.assertFalse(view["available"])
            self.assertEqual(view["status"], "binding_invalid")
            self.assertNotIn("groups", view)

    def test_missing_primary_report_stays_unavailable(self):
        packet = self.silver_packet()
        path = packet / "report.json"
        report = json.loads(path.read_text())
        report.update(available=False, groups=[], reason="primary_repeat0_incomplete_or_invalid")
        path.write_text(json.dumps(report))
        view = self.report()["selected"]["silver_reference"]
        self.assertEqual(view["status"], "unavailable")
        self.assertFalse(view["available"])

    def test_multiple_bound_reference_versions_not_cherry_picked_or_merged(self):
        self.silver_packet("reference-a")
        self.silver_packet("reference-b")
        view = self.report()["selected"]["silver_reference"]
        self.assertEqual(view["status"], "ambiguous")
        self.assertFalse(view["available"])

    def test_silver_report_route_reads_no_model_requests_and_writes_nothing(self):
        self.silver_packet()
        before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in self.root.rglob("*") if p.is_file()}
        with patch("socket.socket", side_effect=AssertionError("No network")):
            self.assertTrue(self.report()["selected"]["silver_reference"]["available"])
        self.assertEqual(before, {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in self.root.rglob("*") if p.is_file()})

    def silver_stages(self, *, stopped=True):
        from lab.reporting import _digest
        packet = self.silver_packet(test=True, complete=False)
        plan = json.loads((packet / "plan.json").read_text())
        records = {}
        def record(name, phase, repeat, status, call_id):
            value = {"kind": "model_reference", "model": "gpt-6-astra", "phase": phase, "repeat_id": repeat,
                     "status": status, "input_digest": _digest(name), "ledger_calls": [{"id": call_id, "phase": phase,
                         "model": "gpt-6-astra", "status": status}]}
            if status == "complete":
                value["cost"] = {"call_id": call_id}
            else:
                value["error"] = {"type": "ValueError", "message": "HTTP 500 mock failure"}
            records[name] = value
            return value
        requirement = record("requirements/T001.json", "silver_requirements", 0, "complete", "req-call")
        requirement["answer"] = [{"reference_id": "H" + str(i), "text": "Requirement " + str(i), "source_id": "S1",
                                   "condition": "When applicable", "evidence_needed": "Visible event"} for i in range(1, 6)]
        frozen = {"plan_digest": plan["plan_digest"], "tasks": {"task-0": {"requirements": requirement["answer"], "input_digest": requirement["input_digest"]}}}
        frozen["requirements_digest"] = _digest(frozen)
        (packet / "requirements_frozen.json").write_text(json.dumps(frozen))
        for query in (1, 2):
            for repeat in (0, 1):
                name = f"labels/T001-Q{query:03d}-r{repeat}.json"
                label = record(name, "silver_label", repeat, "complete" if query == 1 else "failed", f"label-{query}-{repeat}")
                if query == 1:
                    label["answer"] = [{"reference_id": "H" + str(i), "state": "satisfied", "evidence": ["E0001"], "reason": "Mock only"} for i in range(1, 6)]
                elif repeat == 0:
                    earlier = copy.deepcopy(label)
                    earlier["ledger_calls"][0]["id"] = "label-earlier-attempt"
                    label["previous_attempts"] = [earlier]
        for name, value in records.items():
            (packet / name).parent.mkdir(exist_ok=True)
            (packet / name).write_text(json.dumps(value))
        if stopped:
            status = {"kind": "model_reference_execution_status", "status": "stopped_service_errors", "model": "gpt-6-astra",
                      "plan_digest": plan["plan_digest"], "main_freeze_digest": plan["main_freeze_digest"],
                      "actual_counts": {"label_stages_complete": 999, "primary_cells_complete": 999},
                      "stage_file_sha256": {name: hashlib.sha256((packet / name).read_bytes()).hexdigest() for name in records}}
            (packet / "execution_status.json").write_text(json.dumps(status))
        return packet

    def test_stopped_reference_counts_records_not_operator_claims_and_never_emits_metrics(self):
        self.silver_stages()
        reference = self.report()["selected"]["silver_reference"]
        stages = reference["stage_progress"]
        self.assertEqual(reference["status"], "stopped_service_errors")
        self.assertEqual(stages["requirements"]["complete"], 1)
        self.assertEqual(stages["labels"]["planned"], 4)
        self.assertEqual(stages["labels"]["complete"], 2)
        self.assertEqual(stages["labels"]["failed"], 2)
        self.assertEqual(stages["labels"]["known_unique_calls"], 5)
        self.assertEqual(stages["labels"]["known_failed_calls"], 3)
        self.assertEqual(stages["primary"]["complete_cells"], 5)
        self.assertEqual(stages["primary"]["unavailable_cells"], 5)
        self.assertEqual(stages["mapping_status"], "not_started")
        self.assertFalse(reference["available"])
        self.assertFalse(stages["operator_counts_used"])
        self.assertNotIn("groups", reference)
        self.assertNotIn("repeat_check", reference)

    def test_stop_record_wrong_plan_or_changed_stage_cannot_claim_verified_stop(self):
        packet = self.silver_stages()
        path = packet / "execution_status.json"
        original = json.loads(path.read_text())
        changed = copy.deepcopy(original)
        changed["plan_digest"] = "foreign-plan"
        path.write_text(json.dumps(changed))
        reference = self.report()["selected"]["silver_reference"]
        self.assertEqual(reference["status"], "records_unverified")
        self.assertFalse(reference["stage_progress"]["stopped_service_errors"])
        path.write_text(json.dumps(original))
        label_path = packet / "labels/T001-Q001-r0.json"
        label_path.write_text(label_path.read_text() + "\n")
        self.assertEqual(self.report()["selected"]["silver_reference"]["status"], "records_unverified")

    def test_missing_or_malformed_stage_is_not_filled_with_zero_or_repeat1(self):
        packet = self.silver_stages(stopped=False)
        (packet / "labels/T001-Q001-r0.json").unlink()
        path = packet / "labels/T001-Q002-r0.json"
        label = json.loads(path.read_text())
        label["repeat_id"] = 1
        path.write_text(json.dumps(label))
        reference = self.report()["selected"]["silver_reference"]
        primary = reference["stage_progress"]["primary"]
        self.assertEqual(primary["planned"], 2)
        self.assertEqual(primary["missing"], 1)
        self.assertEqual(primary["invalid"], 1)
        self.assertEqual(primary["complete"], 0)
        self.assertEqual(primary["unavailable_cells"], 10)
        self.assertFalse(reference["available"])
        self.assertNotIn("groups", reference)

    def test_unplanned_stages_do_not_inflate_counts_and_no_stop_inferred_from_failures(self):
        packet = self.silver_stages(stopped=False)
        (packet / "labels/T999-Q001-r0.json").write_text((packet / "labels/T001-Q001-r0.json").read_text())
        reference = self.report()["selected"]["silver_reference"]
        self.assertEqual(reference["status"], "stage_failures")
        self.assertEqual(reference["stage_progress"]["labels"]["planned"], 4)
        self.assertEqual(reference["stage_progress"]["labels"]["complete"], 2)
        self.assertFalse(reference["stage_progress"]["stopped_service_errors"])

    def test_stage_reader_is_readonly_and_rejects_invalid_label_evidence(self):
        packet = self.silver_stages(stopped=False)
        path = packet / "labels/T001-Q001-r0.json"
        value = json.loads(path.read_text())
        value["answer"][0]["evidence"] = ["FOREIGN_EVENT"]
        path.write_text(json.dumps(value))
        before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in self.root.rglob("*") if p.is_file()}
        with patch("socket.socket", side_effect=AssertionError("No network")):
            stages = self.report()["selected"]["silver_reference"]["stage_progress"]
        self.assertEqual(stages["primary"]["invalid"], 1)
        self.assertEqual(before, {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in self.root.rglob("*") if p.is_file()})


if __name__ == "__main__":
    unittest.main()
