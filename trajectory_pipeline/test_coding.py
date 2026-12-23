"""Offline checks plus an opt-in smoke test against a real instance image."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from trajectory_pipeline import coding


INSTANCE = "astropy__astropy-12907"
BASE = "d16bfe05a744909de4b27f5875fe0d4ed41ce607"
TASK = {"id": INSTANCE, "goal": "Fix nested models.",
        "payload": {"repo": "astropy/astropy", "base_commit": BASE}}


class CodingTests(unittest.TestCase):
    def test_snapshot_projects_public_columns_and_verifies_input(self):
        row = dict(instance_id=INSTANCE, repo="astropy/astropy", base_commit=BASE,
                   problem_statement=TASK["goal"])
        digest = hashlib.sha256((json.dumps(row) + "\n").encode()).hexdigest()
        row.update(patch="SECRET", test_patch="SECRET", hints_text="SECRET",
                   FAIL_TO_PASS=["SECRET"], PASS_TO_PASS=["SECRET"])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "verified.jsonl"
            path.write_text(json.dumps(row) + "\n", encoding="utf-8")
            with patch.object(coding, "PUBLIC_SHA256", digest):
                task, = coding.prepare({"snapshot": path})
            self.assertNotIn("SECRET", json.dumps(task))
            self.assertEqual(task["goal"], TASK["goal"])
            with self.assertRaises(ValueError):
                list(coding.prepare({"snapshot": path}))

    def test_command_stays_in_container_and_final_patch_is_exact(self):
        setup = f"head\n{BASE}\nSWE-bench\ntree\n".encode()
        patch_data = b"diff --git a/foo b/foo\n+edited\r\n"
        replies = [b"id", b"image", setup, b"command output\n124", patch_data, b"id"]
        completed = [subprocess.CompletedProcess([], 0, reply) for reply in replies]
        command = 'printf "%s" "$PWD"'
        with patch.object(subprocess, "run", side_effect=completed) as run:
            with coding.open_env(TASK, {}, None, 0) as env:
                self.assertIn(TASK["goal"], env.start())
                for bad in ({}, {"action": "bash"}, {"action": "bash", "command": "\0"}):
                    with self.assertRaises(ValueError):
                        env.act(bad)
                observation, done = env.act({"action": "bash", "command": command})
                self.assertIn("Exit code: 124", observation)
                self.assertFalse(done)
                _, done = env.act({"action": "finish", "summary": "Test timed out."})
                self.assertTrue(done)
                self.assertEqual(env.artifacts()["model_patch"].encode(), patch_data)
        launch, _, _, execute, _, cleanup = [call.args[0] for call in run.call_args_list]
        self.assertEqual(launch[launch.index("--network") + 1], "none")
        self.assertIn("docker.io/swebench/sweb.eval.x86_64.astropy_1776_astropy-12907:latest", launch)
        self.assertEqual(execute[:2], ["docker", "exec"])
        self.assertEqual(execute[-1], command)
        self.assertEqual(cleanup, ["docker", "rm", "-f", launch[launch.index("--name") + 1]])

    def test_mismatched_base_stops_before_agent_and_cleans_up(self):
        replies = [b"id", b"image", b"bad\nbase\nSWE-bench\ntree\n", b"id"]
        with patch.object(coding, "_docker", side_effect=replies) as docker:
            with self.assertRaisesRegex(RuntimeError, "base commit"):
                with coding.open_env(TASK, {}, None, 0):
                    self.fail("Should reject wrong image")
            self.assertEqual(docker.call_args.args[:2], ("rm", "-f"))

    def test_verbose_failure_retains_exit_code_and_actual_last_line(self):
        half = coding._STREAM_HALF
        for size in (half - 1, 2 * half, 2 * half + 1, 7 * half):
            with self.subTest(size=size):
                raw = b"BEGIN" + b"." * (size - 12) + b"FAILED\n"
                captured = subprocess.run(
                    [sys.executable, "-I", "-S", "-c", coding._CAPTURE, str(half)],
                    input=raw, capture_output=True, check=True,
                ).stdout
                self.assertEqual(len(captured), min(len(raw), 2 * half + 1))
                if size <= 2 * half:
                    self.assertEqual(captured, raw)
                responses = [b"image", f"head\n{BASE}\nSWE-bench\ntree\n".encode(), captured + b"\n1"]
                with patch.object(coding, "_docker", side_effect=responses):
                    env = coding.CodingEnvironment(TASK, "test", {"max_output_chars": 15})
                    observation, done = env.act({"action": "bash", "command": "test"})
                self.assertFalse(done)
                self.assertTrue(observation.startswith("Exit code: 1\nBEGIN"))
                self.assertTrue(observation.endswith("FAILED\n"))
                self.assertEqual("1 MiB" in observation, size > 2 * half)

    def test_missing_exit_status_is_a_worker_failure(self):
        responses = [b"image", f"head\n{BASE}\nSWE-bench\ntree\n".encode(), b"ok\n"]
        with patch.object(coding, "_docker", side_effect=responses):
            env = coding.CodingEnvironment(TASK, "test", {})
            with self.assertRaisesRegex(RuntimeError, "exit status"):
                env.act({"action": "bash", "command": "test"})

    @unittest.skipUnless(os.environ.get("AUTORUBRIC_TEST_DOCKER") == "1", "See coding.md")
    def test_official_image(self):
        with coding.open_env(TASK, {}, None, 0) as env:
            self.assertEqual(env.artifacts()["model_patch"], "")
            result, _ = env.act({"action": "bash", "command": "python -c 'import astropy'"})
            self.assertIn("Exit code: 0", result)
            env.act({"action": "bash", "command": "echo OK > autorubric-smoke.txt"})
            self.assertIn("+OK", env.artifacts()["model_patch"])
        with coding.open_env(TASK, {"command_timeout": 1}, None, 0) as env:
            result, _ = env.act({"action": "bash", "command": "sleep 3"})
            self.assertIn("Exit code: 124", result)
            self.assertEqual(env.artifacts()["model_patch"], "")
