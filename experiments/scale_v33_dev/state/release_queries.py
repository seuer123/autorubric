"""Release only the registered trial-5 public projections to their reference shard."""

from pathlib import Path
from runpy import run_path
from time import process_time_ns

from register import HERE, V19, digest, put, read, verify_lock


def main():
    verify_lock()
    roster = read(HERE / "roster.json")
    public = read(HERE / "protocol.json")["specification"]
    by_task = {r["task"]: r for r in roster["all_candidate_tasks"]}
    tools = run_path(str(V19 / "support.py"))
    seen, cost = set(), {}
    for reader, tasks in roster["reference_shards"].items():
        folder = HERE / f"query_{reader}"
        path_list = []
        start, source_bytes = process_time_ns(), 0
        for name in tasks:
            row = by_task[name]
            assert name in roster["released_tasks"] and name not in roster["protected_tasks"]
            for role in row["roles"]["query"]:
                assert role["trial"] == 5 and role["terminal_marker"] and role["unresolved"] == 0
                assert role["member"] not in {s["member"] for s in row["roles"]["support"]} or (
                    role["submission"], role["member"]) not in {(s["submission"], s["member"]) for s in row["roles"]["support"]}
                turns, size, _ = tools["clean_turns"](name, role)
                view = tools["projected"](turns, role["id"])
                assert (name, role["id"]) not in seen
                seen.add((name, role["id"]))
                source_bytes += size
                path = folder / f"{name}__{role['id']}.json"
                put(path, {"task": name, "query": role["id"], "view": view, "policy": public,
                           "source_binding": {k: role[k] for k in ("submission", "trial", "member", "raw_sha256", "visible_sha256")},
                           "complete_published_trial": True,
                           "timing_information": "Public projection keeps turn and business call order. Do not infer a fine-grained delivery deadline from narrative and a tool receipt appearing in the same source turn alone."})
                path_list.append(path)
        cost[reader] = {"raw_member_bytes": source_bytes, "read_projection_cpu_ns": process_time_ns() - start}
        put(folder / "release.lock.json", {"registration_sha256": digest(HERE / "registration.lock.json"),
                                           "shard": reader, "tasks": tasks,
                                           "files": {p.name: digest(p) for p in path_list}, "episode_count": len(path_list)})
        print(reader, len(path_list), digest(folder / "release.lock.json"), flush=True)
    assert len(seen) == 12
    put(HERE / "query_costs.json", cost)


if __name__ == "__main__":
    main()
