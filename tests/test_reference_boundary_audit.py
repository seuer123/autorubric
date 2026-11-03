"""Temporary mock snapshots only; no real experiment snapshot or model call."""

import copy
import importlib.util
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/audit_reference_boundary.py"
SPEC = importlib.util.spec_from_file_location("reference_audit", SCRIPT)
audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit)


class BoundaryAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        for folder in ("experiments/mock", "var/model_reference/mock", "var", "scripts", "lab"):
            (self.root / folder).mkdir(parents=True, exist_ok=True)
        self.baselines = {name: ("mock reference code " + name).encode() for name in audit.REFERENCE_CODE}
        for name, raw in self.baselines.items():
            (self.root / name).write_bytes(raw)
        (self.root / "lab/main.py").write_text("mock main implementation")
        self.freeze = {"frozen": True, "test_task_ids": ["T1"], "methods": ["relations"],
                       "query_ids": {"T1": ["Q1"]}, "code_files": {"lab/main.py": audit.primary_digest("mock main implementation")}}
        self.freeze["freeze_digest"] = audit.primary_digest(self.freeze)
        self.write("experiments/freeze.json", self.freeze)
        reference = {"kind": "model_reference_plan", "main_freeze_digest": self.freeze["freeze_digest"], "scope": "mock"}
        reference["plan_digest"] = audit.primary_digest(reference)
        self.write("var/model_reference/mock/plan.json", reference)
        self.master = {"status": "attempted", "plan": {"experiment_id": "master", "freeze_digest": self.freeze["freeze_digest"],
            "task_ids": ["T1"], "methods": ["relations"], "query_ids": {"T1": ["Q1"]}},
            "tasks": {"T1": {"preprocessing": {"status": "complete"}, "methods": {"relations": {
                "status": "complete", "rubric_id": "rubric1", "generation": {"status": "complete"},
                "runs": {"Q1": "run1"}, "evaluations": {"Q1": {"status": "complete"}}}}}}}
        self.write("experiments/mock/manifest.json", self.master)
        self.database = self.root / "var/lab.sqlite3"
        with sqlite3.connect(self.database) as connection:
            connection.execute("CREATE TABLE objects(kind TEXT,id TEXT,task_id TEXT,payload TEXT,PRIMARY KEY(kind,id))")
        self.rubric = {"id": "rubric1", "task_id": "T1", "experiment_id": "master", "criteria": [{"id": "C1", "text": "mock"}]}
        self.run = {"id": "run1", "task_id": "T1", "experiment_id": "master", "rubric_id": "rubric1", "trajectory_id": "Q1",
                    "judgments": [{"criterion_id": "C1", "state": "satisfied", "reason": "mock", "evidence": ["E1"]}]}
        self.put("rubric", self.rubric)
        self.put("run", self.run)
        self.git = patch.object(audit, "_git_blob", side_effect=lambda root, commit, name: self.baselines[name])
        self.git.start()

    def tearDown(self):
        self.git.stop()
        self.temp.cleanup()

    def write(self, name, value):
        (self.root / name).write_text(json.dumps(value, ensure_ascii=False, indent=2))

    def put(self, kind, value):
        with sqlite3.connect(self.database) as connection:
            connection.execute("INSERT OR REPLACE INTO objects VALUES(?,?,?,?)", (kind, value["id"], value["task_id"], json.dumps(value)))

    def capture(self):
        return audit.snapshot(self.root, ["experiments/mock/manifest.json"], "experiments/freeze.json", "var/model_reference/mock/plan.json")

    def test_unchanged_full_payload_verifies_and_never_overwrites(self):
        before = self.database.read_bytes()
        snapshot = self.capture()
        original = Path(snapshot["path"]).read_bytes()
        first = audit.verify(self.root, snapshot["path"])
        second = audit.verify(self.root, snapshot["path"])
        self.assertTrue(first["verified"])
        self.assertTrue(second["verified"])
        self.assertNotEqual(first["path"], second["path"])
        self.assertEqual(Path(snapshot["path"]).read_bytes(), original)
        self.assertEqual(self.database.read_bytes(), before)
        record = json.loads(original)
        self.assertEqual(record["captured"]["objects"]["run:run1"]["payload"], self.run)
        self.assertEqual(record["captured"]["objects"]["rubric:rubric1"]["payload"], self.rubric)
        self.assertEqual(snapshot["fixed_query_slots"], 1)

    def test_same_id_run_payload_tampering_is_detected(self):
        snapshot = self.capture()
        self.run["judgments"][0]["state"] = "violated"
        self.put("run", self.run)
        result = audit.verify(self.root, snapshot["path"])
        self.assertFalse(result["verified"])
        self.assertIn("objects:run:run1", result["changed"])

    def test_same_id_rubric_payload_tampering_is_detected(self):
        snapshot = self.capture()
        self.rubric["criteria"][0]["text"] = "changed"
        self.put("rubric", self.rubric)
        result = audit.verify(self.root, snapshot["path"])
        self.assertFalse(result["verified"])
        self.assertIn("objects:rubric:rubric1", result["changed"])

    def test_reference_and_primary_code_changes_are_detected(self):
        snapshot = self.capture()
        (self.root / audit.REFERENCE_CODE[0]).write_text("changed")
        result = audit.verify(self.root, snapshot["path"])
        self.assertFalse(result["verified"])
        self.assertIn("committed baseline", result["error"])
        (self.root / audit.REFERENCE_CODE[0]).write_bytes(self.baselines[audit.REFERENCE_CODE[0]])
        (self.root / "lab/main.py").write_text("changed")
        result = audit.verify(self.root, snapshot["path"])
        self.assertFalse(result["verified"])
        self.assertIn("Primary frozen code", result["error"])

    def test_manifest_change_is_detected_even_when_scope_is_same(self):
        snapshot = self.capture()
        self.master["project_ledger_spent_usd"] = 999
        self.write("experiments/mock/manifest.json", self.master)
        result = audit.verify(self.root, snapshot["path"])
        self.assertFalse(result["verified"])
        self.assertIn("files:experiments/mock/manifest.json", result["changed"])

    def test_nonterminal_master_or_unfinished_slot_refuses_snapshot(self):
        self.master["status"] = "running"
        self.write("experiments/mock/manifest.json", self.master)
        with self.assertRaisesRegex(audit.AuditError, "not terminal"):
            self.capture()
        self.master["status"] = "attempted"
        self.master["tasks"]["T1"]["methods"]["relations"]["evaluations"]["Q1"] = {}
        self.write("experiments/mock/manifest.json", self.master)
        with self.assertRaisesRegex(audit.AuditError, "not finished"):
            self.capture()
        self.assertFalse((self.root / "experiments/reference_audits").exists())

    def test_failed_groups_keep_slots_and_can_be_terminal(self):
        task = self.master["tasks"]["T1"]
        task["preprocessing"] = {"status": "failed"}
        task["methods"]["relations"] = {"status": "blocked_preprocessing", "generation": {}, "runs": {}, "evaluations": {"Q1": {}}}
        self.write("experiments/mock/manifest.json", self.master)
        result = self.capture()
        self.assertEqual(result["fixed_query_slots"], 1)
        self.assertEqual(result["full_object_count"], 0)


if __name__ == "__main__":
    unittest.main()
