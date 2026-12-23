"""Reserve the untouched extended-scope identities without opening their execution files."""

from collections import Counter

from shared import HERE, EXP, LOCK, digest, read, registry, seal


SOURCE = EXP / "scale_v59_dev/multiverse_intake/metadata_audit.json"


def reserve():
    prior = read(SOURCE)
    register = registry()
    used = {row["task_key_sha256"] for row in register}
    normal = set(prior["extended_office_allowlist"]) | set(prior["commerce_and_support_allowlist"])
    rows = []
    for task in prior["metadata"]:
        key = task["task_key_sha256"]
        services = {name.lower() for name in task["service_names"]}
        if key not in used and services and services <= normal:
            rows.append({"task_key_sha256": key, "setting": task["setting"], "scenario_type": task["scenario_type"],
                         "service_names": sorted(services)})
    assert len(rows) == 22 and len({r["task_key_sha256"] for r in rows}) == 22
    counts = dict(Counter(row["setting"] for row in rows))
    assert counts == {"MT": 8, "ST": 6, "IF": 5, "MTIF": 3}
    return {"scope": "Metadata-only expansion beyond the 11 now-used narrow tasks. All remain unassigned until a future lock, with no episode bodies read or labels inspected for this reserve.",
            "metadata_sha256": digest(SOURCE), "excluded_current_registration_sha256": digest(LOCK),
            "setting_counts": counts, "total": len(rows), "rows": rows}


if __name__ == "__main__":
    document = reserve()
    path = HERE / "expansion_reserve.json"
    seal(path, document)
    assert read(path) == document
    print(document["total"], "unopened metadata identities", document["setting_counts"])
