"""Reconcile the six frozen filesystem references against the source-role register."""

from collections import Counter

from register import HERE, digest, need, read, save


def sealed_files(lock, base):
    for name, expected in read(lock)["files"].items():
        path = (base / name).resolve()
        need(path.is_relative_to(HERE) and digest(path) == expected, f"Invalid sealed file: {name}")


def reader_inputs(lane):
    folder = HERE / lane
    base = HERE if lane == "reader_a" else folder
    material_name = "manifest.json" if lane == "reader_a" else "material.json"
    for name in ("material", "reference"):
        sealed_files(folder / f"{name}.lock.json", base)
    material = read(folder / material_name)
    references = read(folder / "reference.json")
    for packet in (material, references):
        need(packet["registration_sha256"] == digest(HERE / "registration.lock.json"),
             f"Registration mismatch in {lane}")
    return material["rows"], references["rows"]


def query_attestation(lane, row):
    if lane == "reader_a":
        packet = read(HERE / row["packet"])
        return (
            row["source_git_blob"], row["source_bytes"], row["source_sha256"],
            row["prompt_git_blob"], {e[0] for e in packet["view"]["events"]},
            row["public_prompt_matched"], row["actual_user_message_sha256"],
        )
    return (
        row["query_git_blob"], row["query_bytes"], row["query_sha256"],
        row["prompt_git_blob"], set(row["source_event_ids"]),
        row["public_prompt_readback"], row["user_prompt_hashes"][0],
    )


def summarize():
    sealed_files(HERE / "registration.lock.json", HERE)
    sealed_files(HERE / "support/delivery.lock.json", HERE / "support")
    registry = read(HERE / "registration.json")
    support = read(HERE / "support/manifest.json")
    need(support["registration_sha256"] == digest(HERE / "registration.lock.json"), "Support registration mismatch")
    supporting_rows = {(row["task"], row["slot"]): row for row in support["rows"]}
    reference_kinds = registry["references"]
    checks = {}
    for lane in ("reader_a", "reader_b"):
        material, references = reader_inputs(lane)
        lane_tasks = {t["task"]: t for t in registry["tasks"] if t["reader"] == lane}
        expected = {(task, endpoint) for task in lane_tasks for endpoint in ("C", "R")}
        need(len(material) == len(lane_tasks) and {r["task"] for r in material} == set(lane_tasks),
             f"Query material roles differ from registration in {lane}")
        need(len(references) == len(expected) and {(r["task"], r["endpoint"]) for r in references} == expected,
             f"Reference slots differ from registration in {lane}")
        for row in material:
            task = row["task"]
            registered = lane_tasks[task]
            blob, size, source, prompt_blob, event_ids, prompt_read, user_sha = query_attestation(lane, row)
            q = registered["roles"]["Q1"]
            need(row["query"] == "Q1" and row["opaque_task"] == registered["opaque_task"], f"Incorrect Query role: {task}")
            need((blob, size, prompt_blob) == (q["git_blob"], q["bytes"], registered["prompt"]["git_blob"]) and prompt_read,
                 f"Incorrect source attestation: {task}")
            paired_refs = {}
            for ref in references:
                if ref["task"] != task:
                    continue
                need(ref["query"] == "Q1" and ref["state"] in reference_kinds["states"] and ref["strength"] in reference_kinds["strength"],
                     f"Wrong reference fields: {task}")
                witnesses = set(ref["witness_events"])
                need(witnesses <= event_ids and (witnesses or ref["strength"] == "unavailable"), f"Reference evidence mismatch: {task}")
                paired_refs[ref["endpoint"]] = {"state": ref["state"], "strength": ref["strength"]}
            for slot in ("S1", "S2", "S3"):
                s = supporting_rows[task, slot]
                need(s["source_git_blob"] == registered["roles"][slot]["git_blob"] and s["source_sha256"] != source,
                     f"Support and Query source mismatch: {task} {slot}")
            support_prompts = {
                supporting_rows[task, slot]["wrapped_prompt_digests"][0] for slot in ("S1", "S2", "S3")
            }
            checks[task] = {
                "rank": registered["rank"],
                "task": task,
                "full_user_prompt_matches_support": support_prompts == {user_sha},
                "references": paired_refs,
            }
    need(len(checks) == 6, "Incomplete cohort")
    counts = {}
    for endpoint in ("C", "R"):
        observed = Counter((row["references"][endpoint]["strength"], row["references"][endpoint]["state"])
                           for row in checks.values())
        counts[endpoint] = {f"{strength}.{state}": n for (strength, state), n in sorted(observed.items())}
    rows = sorted(checks.values(), key=lambda row: row["rank"])
    return {
        "scope": "Independent source adequacy for six development tasks; no scored model comparison.",
        "tasks": rows,
        "counts": counts,
        "support_roles": len(supporting_rows),
        "query_roles": len(rows),
        "reference_positions": sum(sum(endpoint.values()) for endpoint in counts.values()),
        "model_calls": 0,
    }


if __name__ == "__main__":
    result = summarize()
    save(HERE / "summary.json", result)
    files = ("registration.lock.json", "support/delivery.lock.json", "reader_a/reference.lock.json",
             "reader_b/reference.lock.json", "reader_a/material.lock.json", "reader_b/material.lock.json",
             "summarize.py", "summary.json")
    lock = HERE / "summary.lock.json"
    save(lock, {"files": {name: digest(HERE / name) for name in files}})
    print(result["counts"], digest(lock))
