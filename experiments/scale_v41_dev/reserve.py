"""Prepare opaque source roles for a later study without opening any reserved execution."""

from collections import Counter, defaultdict
from hashlib import sha256

from register import HERE, V40, bind, digest, put, read, verify


SALT = "mcpmark-v41-untouched-provider-rotation-20261205"
PROVIDERS = ("Anthropic", "DeepSeek", "Moonshot", "OpenAI")


def priority(text):
    return sha256(f"{SALT}|{text}".encode()).hexdigest()


def reserve():
    enrollment_path = HERE / "enrollment.lock.json"
    versions_path = HERE / "version_gate" / "results.lock.json"
    verify(enrollment_path)
    for name, expected in read(versions_path)["files"].items():
        path = (versions_path.parent / name).resolve()
        assert path.is_relative_to(versions_path.parent) and digest(path) == expected, name
    enrollment = read(enrollment_path)
    records = HERE / "version_gate" / "comparisons.json"
    all_index = V40 / "candidate_index.json"
    assert digest(all_index) == "20e3d881e9b9de599b93df3ca5f06fcf2a509f31e827967b0c0245bf533f49c3"
    all_tasks = {r["key"]: r for r in read(all_index)["tasks"]}
    exposed = {r["key"] for r in enrollment["tasks"]} | set(enrollment["already_development_exposed"])
    assert len(exposed) == 7
    seen_groups = {all_tasks[t]["fixture_proxy_key"] for t in exposed}
    by_task = {r["task"]: r for r in read(records)["rows"]}
    assert len(by_task) == 59 and exposed <= set(by_task)
    per_service = defaultdict(list)
    for key in enrollment["protected_keys"]:
        task = all_tasks[key]
        if task["ordinary_scope_by_directory_only"]:
            assert task["structural_four_roles"] and key in by_task
            per_service[task["service"]].append(task)
    rows, counters = [], {}
    for service, cohort in sorted(per_service.items()):
        counts = Counter()
        offset = int(priority(service)[:8], 16) % len(PROVIDERS)
        provider_cycle = PROVIDERS[offset:] + PROVIDERS[:offset]
        for i, task in enumerate(sorted(cohort, key=lambda x: priority(x["key"]))):
            options = {r["provider"]: r for r in task["roles"].values()}
            assert set(options) == set(PROVIDERS)
            provider = provider_cycle[i % len(provider_cycle)]
            counts[provider] += 1
            support = [options[name] for name in PROVIDERS if name != provider]
            stats = by_task[task["key"]]["matches"]
            rows.append({"task": task["key"], "opaque_task": task["opaque_task"], "service": service,
                         "directory_group": task["fixture_proxy_key"], "group_seen_in_witnesses": task["fixture_proxy_key"] in seen_groups,
                         "definition_all_exact": stats["definition_all_exact"], "actual_runtime_binding": "not_examined",
                         "query": options[provider], "support_pool": support,
                         "original_v40_roles": task["roles"], "rank_sha256": priority(task["key"])})
        assert max(counts.get(p, 0) for p in PROVIDERS) - min(counts.get(p, 0) for p in PROVIDERS) <= 1
        counters[service] = dict(counts)
    assert len(rows) == 52
    assert {r["task"] for r in rows}.isdisjoint(exposed)
    exact = sum(r["definition_all_exact"] is True for r in rows)
    summary = {"all_protected_four_provider_ids": len(enrollment["protected_keys"]), "ordinary_candidate_ids": len(rows),
               "all_static_definition_fields_exact": exact, "static_revision_review_needed": len(rows) - exact,
               "ordinary_directory_groups": len({r["directory_group"] for r in rows}),
               "unused_witness_directory_groups": len({r["directory_group"] for r in rows if not r["group_seen_in_witnesses"]}),
               "ids_in_unused_witness_directory_groups": sum(not r["group_seen_in_witnesses"] for r in rows),
               "prospective_query_count_per_service_provider": counters}
    path = HERE / "reserve_roles.json"
    put(path, {"rows": rows, "summary": summary, "salt": SALT,
               "scope": "Opaque roles for source-admission planning. No selected or protected body or verdict is read here. Candidate runtime bindings, direct reference denominators and group dependence have not been verified. The balanced alternative does not alter v40 or the six v41 witness assignments."})
    put(HERE / "reserve_roles.lock.json", {"files": bind([path, enrollment_path, versions_path, all_index, records, HERE / "reserve.py"])})
    print(summary, flush=True)


if __name__ == "__main__":
    reserve()
