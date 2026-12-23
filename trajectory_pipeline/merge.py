"""Validate handoffs and export complete cases for the existing AutoRubric importer."""

from collections import Counter, defaultdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .collector import saved
from .protocol import SOURCES, action_json, digest, encode, read, write


def trajectory(item):
    job = item["job"]
    steps = item["steps"].copy()
    patch = item["artifacts"].get("model_patch")
    if patch is not None:
        steps.append(dict(id=f"s{len(steps)}", role="tool", tool_name="final_patch", content=patch))
    meta = dict(study=job["study"], alias=job["alias"], repeat=job["repeat"], seed=job["seed"],
                status=item["status"], prompt_sha256=item["prompt_sha256"])
    return dict(id=job["id"], model=job["model"], role=job["role"], steps=steps,
                features={}, provenance=meta)


def execution_signature(steps):
    normalized = []
    for step in steps:
        event = {k: v for k, v in step.items() if k != "id"}
        if event["role"] == "assistant":
            try:
                event["content"] = action_json(event["content"])
            except ValueError:
                pass  # Keep malformed replies verbatim for comparison.
        normalized.append(event)
    return digest(normalized)


def index_records(study, sources):
    index = {}
    for source in sources:
        meta = read(source / "worker.json")
        if meta["study"] != study.identity:
            raise ValueError(f"Different experiment at {source}")
        for path in sorted((source / "records").glob("*.json")):
            if path.stem in index:
                if path.read_bytes() != index[path.stem].read_bytes():
                    raise ValueError(f"Conflicting results for {path.stem}. Retain both for review.")
                continue
            index[path.stem] = path
    return index


def merge(study, args):
    if args.out.exists():
        raise ValueError("Use a new merge directory")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.out.parent) as tmp:
        staged = Path(tmp) / "result"
        export(study, args.sources, args.panel, staged)
        staged.rename(args.out)
    return 0


def export(study, sources, panel, directory):
    index = index_records(study, sources)
    total = len(index)
    counts = Counter()
    duplicates = {}
    missing = []
    review = {}
    oversized = []
    response_models = defaultdict(set)
    complete = exported = 0
    if panel != "multi":
        spec = study.models.get(panel)
        if not spec or spec["role"] != "support" or spec.get("repeats", 1) < 2:
            raise ValueError("--panel must be multi or the alias of a repeated support model")
    directory.mkdir()
    provenance = dict(kind="public", source_url=SOURCES[study.domain], revision=study.manifest,
                      study=study.identity, panel=panel)
    with (directory / "inventory.jsonl").open("w", encoding="utf8") as inventory:
        for i, task in enumerate(study.tasks):
            selected = []
            unavailable = []
            prompts = set()
            checkouts = set()
            signatures = defaultdict(list)
            for job in study.jobs(i):
                target = job["role"] == "query" or (
                    job["repeat"] == 1 if panel == "multi" else job["alias"] == panel)
                path = index.pop(job["id"], None)
                if not path:
                    missing.append(job["id"])
                    if target:
                        unavailable.append(job["id"])
                    continue
                item = saved(path, job)
                prompts.add(item["prompt_sha256"])
                if study.domain == "coding":
                    artifacts = item["artifacts"]
                    checkouts.add((artifacts["image_id"], artifacts["initial_tree"]))
                counts[item["status"]] += 1
                counts["invalid_actions"] += item["invalid_actions"]
                counts["incomplete_outputs"] += sum(bool(c.get("incomplete")) for c in item["calls"])
                for alias, calls in ((job["alias"], item["calls"]), ("simulator", item["simulator_calls"])):
                    for call in calls:
                        if call["model"]:
                            response_models[alias].add(call["model"])
                row = dict(job=job, status=item["status"], turns=len(item["calls"]),
                           invalid_actions=item["invalid_actions"], panel=target, path=str(path))
                inventory.write(json.dumps(row) + "\n")
                if target:
                    if item["status"] == "context_limit":
                        review[job["id"]] = "context_limit"
                    elif item["invalid_actions"] == len(item["calls"]):
                        review[job["id"]] = "no_valid_action"
                    if job["id"] in review:
                        unavailable.append(job["id"])
                        continue
                    tr = trajectory(item)
                    signature = execution_signature(tr["steps"])
                    signatures[signature].append(job["id"])
                    selected.append(tr)
            if len(prompts) > 1:
                raise ValueError(f"Different agent prompts within {task['id']}")
            if len(checkouts) > 1:
                raise ValueError(f"Different container images or checkouts within {task['id']}")
            repeated = [group for group in signatures.values() if len(group) > 1]
            if repeated:
                duplicates[task["id"]] = repeated
            if unavailable:
                continue
            complete += 1
            if repeated:
                continue
            selected.sort(key=lambda tr: (tr["role"] == "query", tr["provenance"]["alias"],
                                          tr["provenance"]["repeat"]))
            public = {k: task[k] for k in ("goal", "policy", "tools")}
            public.update(id=f"collected-{study.identity[:10]}-{panel}-{i}", title=task["id"],
                          domain=study.domain, split="test", requirements=[], trajectories=selected,
                          provenance=dict(provenance, source_id=task["id"]))
            data = dict(schema_version=1, provenance=provenance, tasks=[public])
            if len(encode(data)) > 25_000_000:
                oversized.append(task["id"])
                continue
            write(directory / "visible" / f"{study.domain}-{i:04}.json", data)
            exported += 1
    if index:
        raise ValueError("Unrecognized record in worker directory")
    model_ids = {k: sorted(v) for k, v in response_models.items()}
    seen = {}
    for alias, ids in model_ids.items():
        if len(ids) > 1:
            raise ValueError(f"Endpoint changed models for {alias}. Review source workers.")
        if alias == "simulator":
            continue
        if ids[0] in seen:
            raise ValueError(f"Shared response model for {alias} and {seen[ids[0]]}. Review aliases.")
        seen[ids[0]] = alias
    summary = dict(study=study.identity, panel=panel, cases=len(study.tasks), records=total,
                   missing=len(missing), panel_complete=complete, exported=exported,
                   duplicates=duplicates, review=review, oversized=oversized, counts=dict(counts),
                   response_models=model_ids)
    write(directory / "summary.json", summary)
    write(directory / "missing.json", missing)
    print(f"records={total} missing={len(missing)} panel_complete={complete} exported={exported}")
