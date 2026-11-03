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


if __name__ == "__main__":
    unittest.main()
