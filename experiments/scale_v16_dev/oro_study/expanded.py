"""Admit additional model-isolated Support from the same four development episodes only."""

from collections import Counter
from hashlib import file_digest, sha256
import json

import duckdb

from materials import CACHE, HERE, SOURCE, collect, load_roles, projection, read
from select_cases import choose, describe

# Same-family provider aliases are merged exactly as in the source admission.
ALIASES = {"zai-org/glm-5.2-tee": "z-ai/glm-5.2", "moonshotai/kimi-k2.6-tee": "moonshotai/kimi-k2.6",
           "qwen/qwen3.5-397b-a17b-tee": "qwen/qwen3.5-397b-a17b"}
MAX_PROJECTED_TRACE_BYTES = 73_000


def wire(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def blob_sha(path):
    with path.open("rb") as opened:
        return file_digest(opened, "sha256").hexdigest()


def stable(path, obj):
    data = (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    if not path.exists():
        path.write_bytes(data)
    assert path.read_bytes() == data


def identities():
    roster = read(SOURCE / "role_roster.json")
    source = read(SOURCE / "trace_manifest.json")
    asset = next(r for r in source["files"] if r["table"] == "inference_trajectories")
    inference = CACHE / asset["path"]
    assert blob_sha(inference) == asset["sha256"]
    pool = {}
    rejected = Counter()
    with duckdb.connect() as db:
        for row in roster["tasks"]:
            task = row["task"]
            if task not in roster["preassigned_development_tasks"]:
                continue
            query = row["held_out_query"]
            selection = list(row["support_pool"])
            already = {p["episode"] for p in selection}
            candidates = db.execute("""
                SELECT episode_result_id, agent_id, agent_version_id, eval_run_id,
                       list(DISTINCT lower(trim(t.model_name))) FILTER (WHERE t.source='agent' AND t.model_name IS NOT NULL) AS models
                FROM read_parquet(?), unnest(steps) AS s(t)
                WHERE task_id=? GROUP BY ALL
            """, [str(inference), task]).fetchall()
            for episode, agent, version, run_id, models in sorted(candidates):
                if episode in already:
                    continue
                if episode == query["episode"] or agent == query["agent"]:
                    rejected["heldout_agent_or_run"] += 1
                    continue
                canonical = sorted({ALIASES.get(m, m) for m in models or [] if m})
                if len(canonical) != 1:
                    rejected["multiple_or_without_observed_model"] += 1
                    continue
                if canonical == query["models_observed"]:
                    rejected["heldout_model"] += 1
                    continue
                selection.append({"episode": episode, "agent": agent, "agent_version": version,
                                  "run_id": run_id, "models_observed": canonical})
            pool[task] = selection
    return pool, rejected


def prepare():
    override, exclusions = identities()
    source_support = load_roles("support", override)
    out = {}
    for task, roster in source_support.items():
        descriptions, tracks = {}, {}
        raw_sha = set()
        original = {}
        for slot, (identity, steps) in roster.items():
            try:
                events, activity = collect(steps)
            except (ValueError, KeyError, AssertionError):
                if slot in ("S1", "S2", "S3"):
                    raise
                exclusions["broken_calls_or_receipts"] += 1
                continue
            if not {"user", "tool"} <= {r[1] for r in events}:
                exclusions["missing_public_user_or_tool"] += 1
                continue
            track, omissions = projection(events, activity, "historical_1")
            description = describe(events, activity)
            if slot in ("S1", "S2", "S3"):
                original[slot] = description
            state = sha256(wire(events)).hexdigest()
            if state in raw_sha:
                exclusions["visible_duplicate"] += 1
                continue
            raw_sha.add(state)
            if len(wire(track)) > MAX_PROJECTED_TRACE_BYTES:
                exclusions["projected_trace_byte_limit"] += 1
                continue
            descriptions[slot] = description
            tracks[slot] = {"role": slot, "source": identity, "visible_sha256": state, "projection_bytes": len(wire(track)),
                            "omitted_fields": omissions}
        assert len(tracks) >= 3 and len({t["source"]["models_observed"][0] for t in tracks.values()}) >= 3
        result = choose(task, descriptions, {k: t["source"] for k, t in tracks.items()})
        out[task] = {"pool": tracks, "initial_three": choose(task, original), "expanded_selection": result}
    x = {"scope": "Only four preassigned development tasks. Never read Query or reserve body. Extra Supports must have a verified exactly linked visible public trace, one recorded model, different agent and model than Q, distinct visible content, and fit a common projection size cap. The candidate and baseline enumerate the same model- and agent-distinct pairs.",
         "num_trajectories": sum(len(x["pool"]) for x in out.values()), "exclusions": dict(exclusions),
         "total_pair_candidates": sum(len(x["expanded_selection"]["pairs"]) for x in out.values()),
         "changed_tasks": [k for k, v in out.items() if v["expanded_selection"]["changed"]], "tasks": out}
    stable(HERE / "selection.json", x)
    print("expanded", x["num_trajectories"], "valid_pairs", x["total_pair_candidates"], "changed", x["changed_tasks"], "exclusions",dict(exclusions))
    for k,x in out.items():
        print(k,len(x["pool"]),[(x["expanded_selection"][s]["pair"],x["expanded_selection"][s]["rank"]) for s in ("random","coverage","evidence")])
    return x


if __name__ == "__main__":
    prepare()
