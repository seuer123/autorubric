"""Mock-only archive tests. Never open the project's actual database or API."""

from datetime import datetime, timezone
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/export_archive.py"
SPEC = importlib.util.spec_from_file_location("archive_export", SCRIPT)
archive = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(archive)
WHEN = datetime(2026, 11, 3, 12, 0, tzinfo=timezone.utc)


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        for directory in ("data/audit", "var", "experiments/mock-public", "experiments/mock-fixture"):
            (self.root / directory).mkdir(parents=True)
        self.task = {
            "id": "public-1", "title": "Mock-only public-schema input", "domain": "unit-test",
            "split": "dev", "goal": "Visible request", "policy": "Visible policy", "tools": [],
            "requirements": [], "provenance": {"kind": "public", "source_url": "https://example.invalid/mock", "version_alignment": "unverified"},
            "trajectories": [{"id": "support-1", "model": "mock", "role": "support", "features": {},
                              "steps": [{"id": "e1", "role": "user", "content": "Synthetic customer Alice"}]}],
            "expected_actions": ["hidden_goal_marker"],
        }
        self.write_json("data/public.json", {"schema_version": 1, "provenance": {"kind": "public"}, "tasks": [self.task]})
        self.write_json("data/fixture.json", {"schema_version": 1, "provenance": {"kind": "fixture"},
                                               "tasks": [{"id": "fixture-1", "goal": "fixture_payload_marker"}]})
        # These forbidden files must never be opened, even when they contain a
        # deliberately fake credential-shaped sentinel.
        self.fake_secret = "sk-" + "mock_archive_test_only_123456"
        (self.root / ".env.local").write_text("API_KEY=" + self.fake_secret)
        self.write_json("data/audit/hidden.json", {"hidden_task": "hidden_audit_marker", "api_key": self.fake_secret})
        self.database = self.root / "var/lab.sqlite3"
        with sqlite3.connect(self.database) as connection:
            connection.execute("CREATE TABLE objects(kind TEXT,id TEXT,task_id TEXT,payload TEXT,PRIMARY KEY(kind,id))")
            connection.execute("CREATE TABLE calls(id TEXT PRIMARY KEY,phase TEXT,task_id TEXT,request_hash TEXT,amount REAL,status TEXT,payload TEXT)")
            connection.executemany("INSERT INTO calls VALUES(?,?,?,?,?,?,?)", [
                ("call-public", "evaluation", "public-1", "hash-public", .25, "complete", json.dumps({"input_tokens": 10, "output_tokens": 4})),
                ("call-smoke", "smoke", "outside-public-scope", "hash-smoke", .15, "reserved", json.dumps({"model": "mock", "fixture_body": "private_body_marker"})),
            ])
        self.request = {"model": "mock", "messages": [{"role": "user", "content": json.dumps({"task": "public-1"})}], "store": False}
        self.response = {"choices": [{"message": {"content": '{"judgments":{}}'}, "finish_reason": "stop"}],
                         "usage": {"prompt_tokens": 10, "completion_tokens": 4, "total_tokens": 14}}
        self.put("request", "call-public", "public-1", {"id": "call-public", "task_id": "public-1", "request": self.request})
        self.put("response", "call-public", "public-1", {"id": "call-public", "task_id": "public-1", "response": self.response})
        self.put("annotation", "public-1", "public-1", {"id": "public-1", "task_id": "public-1", "requirements": []})
        self.put("run", "run-fixture", "fixture-1", {"id": "run-fixture", "mode": "fixture", "content": "fixture_payload_marker"})
        self.put("reference", "hidden-reference", "public-1", {"gold_labels": "hidden_database_marker"})
        self.write_json("experiments/mock-public/manifest.json", {"plan": {"task_ids": ["public-1"]}, "status": "attempted", "tasks": {"public-1": {}}})
        self.write_json("experiments/mock-fixture/manifest.json", {"plan": {"task_ids": ["fixture-1"]}, "payload": "fixture_manifest_marker"})
        self.write_json("experiments/development_freeze.json", {"dev_task_ids": ["public-1"], "test_task_ids": [], "frozen": True})

    def tearDown(self):
        self.temp.cleanup()

    def write_json(self, relative, data):
        (self.root / relative).write_text(json.dumps(data))

    def put(self, kind, identifier, task_id, payload):
        with sqlite3.connect(self.database) as connection:
            connection.execute("INSERT OR REPLACE INTO objects VALUES(?,?,?,?)", (kind, identifier, task_id, json.dumps(payload)))

    def unpack(self, result):
        raw = gzip.decompress(Path(result["archive"]).read_bytes())
        return json.loads(raw), raw

    def test_exports_raw_io_usage_sources_and_all_financial_rows_readonly(self):
        before = self.database.read_bytes()
        result = archive.export_archive(self.root, created_at=WHEN)
        snapshot, raw = self.unpack(result)
        self.assertEqual(self.database.read_bytes(), before)
        self.assertEqual(snapshot["provider_io"]["requests"][0]["payload"]["request"], self.request)
        self.assertEqual(snapshot["provider_io"]["responses"][0]["payload"]["response"], self.response)
        self.assertEqual(snapshot["cost_ledger"]["total_amount_usd"], .4)
        self.assertEqual(snapshot["cost_ledger"]["status_counts"], {"complete": 1, "reserved": 1})
        self.assertEqual(len(snapshot["cost_ledger"]["rows"]), 2)
        self.assertEqual(len(snapshot["processed_research"]["experiment_manifests"]), 2)
        self.assertEqual(snapshot["snapshot_audit"]["public_task_count"], 1)
        self.assertFalse(snapshot["snapshot_audit"]["automatic_restore_supported"])
        for forbidden in ("fixture_payload_marker", "fixture_manifest_marker", "hidden_goal_marker",
                          "hidden_audit_marker", "hidden_database_marker", "private_body_marker", self.fake_secret):
            self.assertNotIn(forbidden.encode(), raw)
        self.assertIn(b"Synthetic customer Alice", raw)

    def test_archive_and_small_manifest_hashes_match(self):
        result = archive.export_archive(self.root, created_at=WHEN)
        compressed = Path(result["archive"]).read_bytes()
        manifest = json.loads(Path(result["manifest"]).read_text())
        self.assertEqual(manifest["archive_sha256"], hashlib.sha256(compressed).hexdigest())
        self.assertEqual(manifest["uncompressed_json_sha256"], hashlib.sha256(gzip.decompress(compressed)).hexdigest())
        self.assertEqual(manifest["compressed_bytes"], len(compressed))
        self.assertIn("20261103T120000", Path(result["archive"]).name)

    def test_collision_does_not_overwrite_existing_archive(self):
        one = archive.export_archive(self.root, created_at=WHEN)
        existing = Path(one["archive"]).read_bytes()
        two = archive.export_archive(self.root, created_at=WHEN)
        self.assertNotEqual(one["archive"], two["archive"])
        self.assertEqual(Path(one["archive"]).read_bytes(), existing)
        self.assertEqual(Path(two["archive"]).read_bytes(), existing)

    def test_env_and_hidden_audit_are_not_read(self):
        original = Path.read_bytes
        paths = []
        def guarded(path):
            paths.append(path)
            if path.name.startswith(".env") or "audit" in path.parts:
                self.fail("Forbidden input was opened")
            return original(path)
        with patch.object(Path, "read_bytes", guarded):
            archive.build_snapshot(self.root, created_at=WHEN)
        self.assertTrue(paths)

    def test_credential_fields_and_token_strings_refuse_without_printing_values(self):
        candidates = [
            {"request": {"headers": {"Authorization": "Bearer " + self.fake_secret}}},
            {"request": {"apiKey": "non-prefix-secret-marker"}},
            {"response": {"message": self.fake_secret}},
            {"request": {"messages": [{"content": json.dumps({"credentials": {"value": "nested-secret-marker"}})}]}},
            {"response": {"content": '```json\n{"api_key":"non-prefix-secret-marker"}\n```'}},
            {"response": {"secret_key": "non-prefix-secret-marker"}},
        ]
        for payload in candidates:
            with self.subTest(shape=list(payload)):
                self.put("request", "call-public", "public-1", payload)
                with self.assertRaises(archive.ArchiveError) as caught:
                    archive.export_archive(self.root, created_at=WHEN)
                message = str(caught.exception)
                for secret in (self.fake_secret, "non-prefix-secret-marker", "nested-secret-marker"):
                    self.assertNotIn(secret, message)
                self.assertFalse((self.root / "experiments/archives").exists())

    def test_hidden_reference_contamination_in_raw_request_refuses(self):
        self.put("request", "call-public", "public-1", {"request": {"messages": [
            {"content": json.dumps({"expected_actions": ["hidden_value"]})}]}})
        with self.assertRaises(archive.ArchiveError):
            archive.export_archive(self.root, created_at=WHEN)

    def test_symlink_cannot_read_env_disguised_as_dataset(self):
        (self.root / "data/symlink.json").symlink_to(self.root / ".env.local")
        with self.assertRaises(archive.ArchiveError):
            archive.build_snapshot(self.root, created_at=WHEN)

    def test_missing_database_is_not_created(self):
        self.database.unlink()
        with self.assertRaises(archive.ArchiveError):
            archive.export_archive(self.root, created_at=WHEN)
        self.assertFalse(self.database.exists())

    def test_research_object_row_identity_must_match_payload(self):
        self.put("run", "run-public", "public-1", {"id": "run-public", "task_id": "fixture-1"})
        with self.assertRaises(archive.ArchiveError):
            archive.build_snapshot(self.root, created_at=WHEN)

    def test_silver_provider_io_is_separate_from_main_inputs(self):
        self.put("response", "call-silver", "reference:public-1", {
            "id": "call-silver", "task_id": "reference:public-1",
            "response": {"reference_labels": [{"state": "unknown"}], "usage": {"total_tokens": 3}}})
        snapshot = archive.build_snapshot(self.root, created_at=WHEN)
        self.assertEqual(len(snapshot["silver_reference_objects"]), 1)
        self.assertEqual(len(snapshot["provider_io"]["responses"]), 1)
        self.assertTrue(snapshot["silver_reference_metadata"]["separate_files_included"])
        self.assertEqual(snapshot["silver_reference_metadata"]["kind"], "model_generated_silver_not_human")

    def reference_package(self):
        base = self.root / "var/model_reference/mock-silver"
        (base / "labels").mkdir(parents=True)
        (base / "plan.json").write_text(json.dumps({"kind": "model_reference_plan", "model": "mock-strong",
            "tasks": [{"task_id": "public-1"}], "scope": "mock scope", "plan_digest": "mock-plan"}, indent=2) + "\n")
        (base / "labels/one.json").write_text(json.dumps({"kind": "model_reference", "status": "complete",
            "reference_labels": [{"state": "unknown"}]}))
        (base / "README.md").write_text("Mock silver package; not human reference.\n")
        (base / ".env.local").write_text("API_KEY=" + self.fake_secret)
        return base

    def test_full_silver_packages_preserve_bytes_hashes_and_stay_isolated(self):
        base = self.reference_package()
        result = archive.export_archive(self.root, created_at=WHEN)
        snapshot, raw = self.unpack(result)
        packages = snapshot["silver_reference_packages"]
        self.assertEqual(len(packages), 1)
        self.assertEqual(packages[0]["summary"]["file_count"], 3)
        self.assertEqual(packages[0]["summary"]["record_status_counts"], {"complete": 1})
        for entry in packages[0]["files"]:
            original = (self.root / entry["file"]["path"]).read_bytes()
            self.assertEqual(entry["content_utf8"].encode(), original)
            self.assertEqual(entry["file"]["sha256"], hashlib.sha256(original).hexdigest())
        self.assertEqual(snapshot["silver_reference_metadata"]["excluded_env_files"], 1)
        self.assertEqual(result["silver_reference_file_count"], 3)
        self.assertNotIn(self.fake_secret.encode(), raw)
        self.assertNotIn("reference_labels", json.dumps(snapshot["source_inputs"]))
        self.assertNotIn("reference_labels", json.dumps(snapshot["processed_research"]))

    def test_secret_or_hidden_truth_in_silver_package_refuses(self):
        base = self.reference_package()
        for value in ({"api_key": "non-prefix-secret-marker"}, {"expected_actions": ["hidden"]}, {"kind": "human_reference"}):
            (base / "labels/one.json").write_text(json.dumps(value))
            with self.assertRaises(archive.ArchiveError):
                archive.build_snapshot(self.root, created_at=WHEN)

    def test_partial_silver_write_refuses_until_complete(self):
        base = self.reference_package()
        (base / "labels/pending.json.tmp").write_text("{")
        with self.assertRaises(archive.ArchiveError):
            archive.build_snapshot(self.root, created_at=WHEN)


if __name__ == "__main__":
    unittest.main()
