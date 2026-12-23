"""Check whether selected Support actions cover the actual Query writes."""

from collections import defaultdict
from hashlib import sha256
from pathlib import Path

from query_reader import read_query
from query_source import CACHE, Document, canonical_digest, read_messages, visible
from registration import HERE, put, read
from study_run import PRIORITY, TASKS, lib, verify_metadata


def write_names(events):
    return {r[1] for r in events if r[0] == "call" and r[1] in PRIORITY}


def pool_operations():
    source = read(HERE / "support_sources.json")
    archives = {r["source"]: r for r in source["archives"]}
    by_archive = defaultdict(dict)
    for task, supplied in source["tasks"].items():
        held_out = TASKS[task]["model_heldout_query"]
        for role, ticket in supplied["role_sources"].items():
            assert ticket["agent"] != held_out["agent"] and ticket["user_model"] != held_out["user_model"]
            assert ticket["record_id"] != held_out["record_id"]
            assert ticket["position"] not in by_archive[ticket["file"]]
            by_archive[ticket["file"]][ticket["position"]] = (task, role, ticket)
    operations, bytes_read = defaultdict(dict), 0
    for name, allowed in by_archive.items():
        raw = (CACHE / name).read_bytes()
        bytes_read += len(raw)
        assert sha256(raw).hexdigest() == archives[name]["sha256"], name
        doc = Document(raw)
        root = doc.fields()
        for pos, span in enumerate(doc.array(root["simulations"])):
            if pos not in allowed:
                continue
            task, role, ticket = allowed[pos]
            record = doc.fields(span[0])
            assert doc.scalar(record["id"]) == ticket["record_id"]
            assert doc.scalar(record["task_id"]) == task
            events, errors = visible(read_messages(doc, raw, record["messages"]))
            assert not errors and canonical_digest(events) == ticket["visible_sha256"]
            operations[task][role] = sorted(write_names(events))
    return operations, bytes_read


def main():
    verify_metadata()
    lib.verify("reference")
    registered = read(HERE / "gen_index.json")
    by_task = {j["task"]: j for j in registered if j["cohort"] == "prospective" and j["arm"] == "evidence_policy"}
    pool, nbytes = pool_operations()
    expected_counts = read(HERE / "selection.json")["tasks"]
    output = {}
    for task in TASKS:
        entry = by_task[task]
        assert len(pool[task]) == expected_counts[task]["pool_count"]
        selected = set().union(*(pool[task][s] for s in entry["pair"]))
        index = set(entry["active_policy_ops"])
        assert len(index) <= 3 and index <= selected
        raw = read_query(task)[2]
        observed = write_names([x[1:] for x in raw])
        available = set().union(*pool[task].values())
        output[task] = {"observed_query_write_operations": sorted(observed), "indexed_operations": sorted(index),
                        "evidence_pair": entry["pair"], "selected_pair_write_operations": sorted(selected),
                        "support_pool_operations": sorted(available), "operations_by_candidate": pool[task],
                        "indexed_query_operations": sorted(observed & index),
                        "not_in_pool": sorted(observed - available), "in_pool_not_in_pair": sorted((observed & available) - selected),
                        "in_pair_not_indexed": sorted((observed & selected) - index)}
    path = HERE / "route_alignment.json"
    put(path, {"scope": "A mechanical overlap audit using native call names, including attempts. It does not adjudicate results or share Query operations with the generation model.",
               "tasks": output, "native_support_archive_bytes": nbytes,
               "candidates_replayed": sum(len(v) for v in pool.values())})
    lib.lock("route_alignment", [Path(__file__), path, HERE / "support.lock.json", HERE / "design.lock.json",
                                 HERE / "reference.lock.json"])
    for t, task in output.items():
        print(t, "query", task["observed_query_write_operations"], "index", task["indexed_operations"],
              "missing from pool", task["not_in_pool"], "omitted by pair", task["in_pool_not_in_pair"])


if __name__ == "__main__":
    main()
