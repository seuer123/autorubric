"""Read-only QA of a worker's samples. Never run model commands or contact endpoints."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
from types import SimpleNamespace

from .collector import saved
from .protocol import PACKAGE, Study, action_json, digest, episode, read


def replay_tau(study, task, record, options):
    # Feed back only observed agent and customer messages. The environment must
    # recompute tool results, transitions, status and final state from scratch.
    steps = record["steps"]
    agents = iter(step["content"] for step in steps[1::2])
    prefix = "Customer: "
    customers = iter(step["content"][len(prefix):] for step in steps[::2]
                     if step["role"] == "user" and step["content"].startswith(prefix))

    def playback(messages):
        def complete(*_):
            text = next(messages, None)
            if text is None:
                raise ValueError("Missing recorded message")
            calls.append(None)
            return text
        calls = []
        return SimpleNamespace(calls=calls, complete=complete)

    replay = episode(study, task, record["job"], options, playback(agents), playback(customers))
    for key in ("status", "steps", "prompt_sha256", "artifacts", "invalid_actions", "dropped_pairs"):
        if digest(replay[key]) != digest(record[key]):
            raise ValueError(f"Replay mismatch in {key}")
    if len(replay["simulator_calls"]) != len(record["simulator_calls"]):
        raise ValueError("Customer call count mismatch")
    return sum(s["role"] == "tool" for s in steps)


def inspect_episode(item, domain):
    # Alerts describe the trajectory. A failure may be a valuable example.
    flags = set()
    if item["status"] != "finished":
        flags.add(item["status"])
    if item["invalid_actions"]:
        flags.add("invalid_action")
    if any(c.get("incomplete") for c in item["calls"]):
        flags.add("incomplete_output")
    if any(item["dropped_pairs"]):
        flags.add("history_shortened")
    if domain == "coding" and not item["artifacts"]["model_patch"].strip():
        flags.add("empty_patch")
    if domain == "web" and not item["artifacts"]["final_url"]:
        raise ValueError("Missing final URL")
    previous = None
    invalid = 0
    for action, result in zip(item["steps"][1::2], item["steps"][2::2]):
        if result["role"] == "user" and result["content"].startswith("Invalid action."):
            invalid += 1
            continue
        data = action_json(action["content"])
        name = data["name" if domain == "tau" else "action"]
        if domain == "tau" and name == "respond":
            if result["role"] != "user" or not result["content"].startswith("Customer: "):
                raise ValueError("Missing customer response")
        else:
            args = data["arguments"] if domain == "tau" else {k:v for k,v in data.items() if k != "action"}
            if (result["role"] != "tool" or result.get("tool_name") != name
                    or action.get("tool_name") != name or digest(action["arguments"]) != digest(args)):
                raise ValueError("Action and receipt disagree")
            if domain == "coding" and name == "bash" and not re.match(r"Exit code: \d+\n", result["content"]):
                raise ValueError("Missing command exit code")
        pair = digest([data, result["content"]])
        if pair == previous:
            flags.add("repeated_action_and_observation")
        previous = pair
    if invalid != item["invalid_actions"]:
        raise ValueError("Invalid action count mismatch")
    return sorted(flags)


def check_worker(source, plan, directory, options):
    meta = read(source / "worker.json")
    domain = meta["domain"]
    study = Study(domain, plan, read(directory / (domain + ".json")))
    if meta["study"] != study.identity or meta["model"] not in study.models:
        raise ValueError("Wrong plan or worker")
    part, count = map(int, meta["shard"].split("/"))
    if not 0 <= part < count:
        raise ValueError("Invalid shard")
    jobs = {job["id"]: (job, study.tasks[i]) for i in range(part, len(study.tasks), count)
            for job in study.jobs(i, meta["model"])}
    paths = sorted((source / "records").glob("*.json"))
    if not paths:
        raise ValueError("No records to audit")
    totals = Counter(records=len(paths))
    alerts = {}
    failures = source / "failures.jsonl"
    unresolved = set()
    if failures.exists():
        for line in failures.read_text().splitlines():
            key = json.loads(line)["job"]
            if key not in jobs:
                raise ValueError("Unexpected job in failure log")
            unresolved.add(key)
    for path in paths:
        if path.stem not in jobs:
            raise ValueError(f"Unexpected record {path.stem}")
        job, task = jobs[path.stem]
        item = saved(path, job)
        unresolved.discard(path.stem)
        for key, spec in (("calls", study.models[job["alias"]]), ("simulator_calls", study.simulator)):
            if any(not spec or c["model"] != spec.get("response_model", spec["model"]) for c in item[key]):
                raise ValueError(f"{path.stem}: response model mismatch")
        if any(c.get("incomplete") or c.get("finish") not in (None, "stop") for c in item["simulator_calls"]):
            raise ValueError(f"{path.stem}: incomplete customer response")
        for call, step in zip(item["calls"], item["steps"][1::2]):
            if (call.get("finish") not in (None, "stop", "length")
                    or (call.get("finish") == "length" and not call.get("incomplete"))
                    or (call.get("incomplete") and step["content"] != "[incomplete model output]")):
                raise ValueError(f"{path.stem}: inconsistent completion metadata")
        try:
            flags = inspect_episode(item, domain)
            if domain == "tau":
                totals["replayed_tools"] += replay_tau(study, task, item, options)
                totals["tool_error_receipts"] += sum(
                    s["role"] == "tool" and s["content"].startswith("Tool: Error") for s in item["steps"])
        except (ValueError, KeyError, TypeError) as err:
            raise ValueError(f"{path.stem}: {err}") from err
        totals["agent_calls"] += len(item["calls"])
        totals["invalid_actions"] += item["invalid_actions"]
        totals[item["status"]] += 1
        if flags:
            alerts[path.stem] = flags
    return dict(domain=domain, checked=dict(totals), alerts=alerts, unresolved_failures=sorted(unresolved))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="one run directory containing records/")
    parser.add_argument("--data", type=Path, default=Path("manifests"))
    parser.add_argument("--plan", type=Path, default=PACKAGE / "experiment.json")
    parser.add_argument("--worker", type=Path, default=Path("worker.json"))
    args = parser.parse_args()
    try:
        opts = read(args.worker).get("tau", {}) if args.worker.exists() else {}
        report = check_worker(args.source, read(args.plan), args.data, opts)
        print(json.dumps(report, indent=2))
        if report["unresolved_failures"]:
            raise SystemExit(1)
    except (ValueError, RuntimeError, OSError, KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
