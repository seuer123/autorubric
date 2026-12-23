"""Run disjoint worker shards and resume completed jobs without resampling."""

from contextlib import contextmanager
import fcntl
import json
from pathlib import Path
import sys

from .client import Budget, Chat, RequestError
from .protocol import digest, episode, read, write


@contextmanager
def exclusive(directory):
    directory.mkdir(exist_ok=True, parents=True)
    with (directory / ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Another worker owns this output directory") from None
        yield


def saved(path, job):
    item = read(path)
    checksum = item.pop("sha256")
    if digest(item) != checksum or item["job"] != job:
        raise ValueError(f"{path}: checksum or experiment mismatch")
    steps = item["steps"]
    if (item["status"] not in {"finished", "step_limit", "context_limit"} or not item["calls"]
            or len(steps) != 1 + 2 * len(item["calls"])
            or len(item["dropped_pairs"]) != len(item["calls"])
            or not 0 <= item["invalid_actions"] <= len(item["calls"])
            or steps[0]["role"] != "user"
            or any(s["role"] != "assistant" for s in steps[1::2])
            or any(s["role"] not in {"user", "tool"} for s in steps[2::2])
            or any(s["id"] != f"s{i}" for i, s in enumerate(steps))):
        raise ValueError(f"{path}: incomplete episode")
    return item


def run(study, args):
    if args.model not in study.models:
        raise ValueError("Unknown model alias")
    if args.repeat is not None and not 1 <= args.repeat <= study.models[args.model].get("repeats", 1):
        raise ValueError("Trial number outside the model's planned repeats")
    part, count = map(int, args.shard.split("/"))
    if not 0 <= part < count or (args.limit is not None and args.limit < 1):
        raise ValueError("Use a positive --limit and a zero-based --shard, e.g. 0/4")
    worker = read(args.worker)
    options = worker.get(study.domain, {}).copy()
    if study.domain == "coding":
        for key in ("command_timeout", "max_output_chars"):
            if key in options:
                raise ValueError(f"Set {key} in the shared plan, outside worker settings")
            if key in study.limits:
                options[key] = study.limits[key]
    connections = worker["connections"]
    # The model settings are shared by all machines. Only the endpoint varies.
    connection = connections.get(args.model, connections.get("local"))
    if not connection:
        raise ValueError("Configure a worker connection for the selected model")
    indices = list(range(part, len(study.tasks), count))
    if args.task:
        indices = [i for i in indices if study.tasks[i]["id"] in args.task]
        if len(indices) != len(set(args.task)):
            raise ValueError("Task not found on this shard")
    processed = skipped = 0
    with exclusive(args.out):
        identity = dict(study=study.identity, domain=study.domain, model=args.model, shard=args.shard)
        stamp = args.out / "worker.json"
        if stamp.exists() and read(stamp) != identity:
            raise ValueError("Worker directory belongs to a different plan, model or shard")
        write(stamp, identity)
        budget = Budget(args.out, args.budget_usd)
        agent = Chat(args.model, study.models[args.model], connection, budget, study.limits["max_tokens"])
        simulator = None
        if study.simulator:
            simulator = Chat("simulator", study.simulator, connections["simulator"], budget, 1024)
        for index in indices:
            for job in study.jobs(index, args.model):
                if args.repeat is not None and args.repeat != job["repeat"]:
                    continue
                path = args.out / "records" / (job["id"] + ".json")
                if path.exists():
                    saved(path, job)
                    skipped += 1
                    continue
                if processed == args.limit:
                    break
                print(f"{job['id']} {job['task_id']}", flush=True)
                try:
                    item = episode(study, study.tasks[index], job, options, agent, simulator)
                    write(path, dict(item, sha256=digest(item)))
                except Exception as exc:
                    error = {"job": job["id"], "error": type(exc).__name__}
                    with (args.out / "failures.jsonl").open("a", encoding="utf8") as f:
                        f.write(json.dumps(error) + "\n")
                    # Arbitrary exception messages can contain endpoint responses and user data.
                    detail = str(exc) if isinstance(exc, RequestError) else type(exc).__name__
                    frame = exc.__traceback__
                    while frame.tb_next:
                        frame = frame.tb_next
                    where = f"{Path(frame.tb_frame.f_code.co_filename).name}:{frame.tb_lineno}"
                    print(f"{job['id']} interrupted ({detail}, {where}). Fix and resume.", file=sys.stderr)
                    return 1
                processed += 1
                print(f"  {item['status']} ({len(item['calls'])} turns)", flush=True)
            if processed == args.limit:
                break
        print(f"collected={processed} resumed={skipped} cumulative_reserved_usd={budget.reserved:.6f}")
    return 0
