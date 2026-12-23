"""Replay reference tool inputs offline without forwarding private information to models or exports.

Requires Python 3.10+, pydantic 2 and the pinned tau-bench repository.
Run with --repo pointing to the directory containing trajectory_pipeline/.
"""

import argparse
import collections
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import types

ap = argparse.ArgumentParser()
ap.add_argument("--upstream", type=Path, default=Path("/tmp/auto-tau-bench-upstream"))
ap.add_argument("--repo", type=Path, default=Path("/Users/wangxiangyuan/Desktop/autorubric"))
ap.add_argument("--output", type=Path)
args = ap.parse_args()
sys.path[:0] = [str(args.repo), str(args.upstream)]
from trajectory_pipeline import tau

def no_network(*args, **kwargs):
    raise AssertionError("unexpected model call")
sys.modules["litellm"] = types.SimpleNamespace(completion=no_network)
from tau_bench.envs import get_env
from tau_bench.types import Action

revision = subprocess.check_output(["git", "-C", str(args.upstream), "rev-parse", "HEAD"], text=True).strip()
assert revision == tau.REVISION
options = {"source_dir": str(args.upstream)}
manifests = list(tau.prepare(options))
assert len(manifests) == 165
assert args.repo.joinpath("trajectory_pipeline/tau.py").resolve() == Path(tau.__file__).resolve()

def quiet_result():
    # Original calculate_reward() overwrites the agent's database. Only compare actual side effects.
    return types.SimpleNamespace(reward=0.0)

def compare(domain):
    report = collections.Counter()
    rejected = collections.Counter()
    mismatched = collections.Counter()
    active = set()
    ref = get_env(domain, user_strategy="human", user_model="unused", task_split="test", task_index=0)
    # Avoid scoring or emitting any private references.
    ref.user.reset = lambda instruction: "Hello"
    ref.user.step = lambda reply: "###STOP###"
    ref.user.get_total_cost = lambda: 0.0
    ref.calculate_reward = quiet_result
    for task in (m for m in manifests if m["payload"]["domain"] == domain):
        index = task["payload"]["index"]
        ref.reset(index)
        assert ref.task.instruction not in json.dumps(task)
        with tau.open_env(task, options, no_network, 1) as actor:
            assert actor.scenario == ref.task.instruction
            assert actor.scenario not in actor.prompt
            assert actor.data == ref.data
            assert set(actor.tools.keys()) == set(ref.tools_map.keys()) - {"think"}
            for name, tool in actor.tools.items():
                assert tool.get_info() == ref.tools_map[name].get_info()
            report["cases"] += 1
            report["initial_data_match"] += 1
            done = False
            for source_action in ref.task.actions:
                if done:
                    report["after_transfer"] += 1
                    continue
                action = copy.deepcopy(source_action)
                requested = {"name": action.name, "arguments": copy.deepcopy(action.kwargs)}
                old = copy.deepcopy(requested)
                report["actions"] += 1
                active.add(action.name)
                try:
                    out, done = actor.act(requested)
                except ValueError:
                    rejected[action.name] += 1
                    continue
                assert old == requested
                response = ref.step(action)
                if response.observation.startswith("Error:"):
                    report["upstream_errors"] += 1
                if response.done:
                    report["transfers"] += 1
                if out == "Tool: " + response.observation:
                    report["observations_match"] += 1
                else:
                    mismatched[action.name] += 1
                if response.done == done:
                    report["done_match"] += 1
                if actor.data == ref.data:
                    report["post_action_data_match"] += 1
            report["terminal_data_match"] += int(actor.data == ref.data)
            if "database_sha256" in (artifacts := actor.artifacts()):
                canonical = json.dumps(ref.data, sort_keys=True, ensure_ascii=False,
                                      separators=(",", ":"), allow_nan=False).encode("utf8")
                assert artifacts["database_sha256"] == hashlib.sha256(canonical).hexdigest()
                report["terminal_digest_match"] += 1
            if not done:
                actor.simulator = lambda _: "###STOP###"
                observed, done = actor.act({"name": "respond", "arguments": {"content": "Goodbye"}})
                ended = ref.step(Action(name="respond", kwargs={"content": "Goodbye"}))
                assert done and ended.done and observed == "Customer: " + ended.observation
                report["customer_end_match"] += 1
    report["distinct_tool_types"] = len(active)
    return dict(stats=report, rejections=rejected, mismatches=mismatched)

aggregate = {"pinned_revision": revision, "model_calls": 0}
for domain in tau.COUNTS:
    aggregate[domain] = compare(domain)
    print(domain, aggregate[domain], flush=True)
if args.output:
    args.output.write_text(json.dumps(aggregate, ensure_ascii=False, indent=2))
for domain in tau.COUNTS:
    data = aggregate[domain]
    stats = data["stats"]
    assert not data["rejections"] and not data["mismatches"]
    assert stats["actions"] == stats["observations_match"] == stats["post_action_data_match"] == stats["done_match"]
    assert stats["cases"] == stats["initial_data_match"] == stats["terminal_data_match"]
