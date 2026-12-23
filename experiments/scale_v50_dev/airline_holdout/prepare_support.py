"""Read the 54 registered Support roles, with no access to Query messages or labels."""

from collections import defaultdict
import importlib.util
import time

from register import HERE, digest, read, require, save

EXP = HERE.parents[1]
PRE = EXP / "scale_v24_dev/cross_source/airline/build_support.py"
OUT = HERE / "support_material"


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def main():
    root_lock = HERE / "registration.lock.json"
    for name, expected in read(root_lock)["files"].items():
        require(digest(HERE / name) == expected, f"Wrong registered dependency: {name}")
    cohort = read(HERE / "registration.json")
    protocol = read(HERE / "protocol.json")
    masking = HERE / "query_material/identity.py"
    sanitize = module("v50_support_redaction", masking).view
    prior = module("v50_old_support", PRE)
    s = prior.s
    selector, original_sha, selection_sha = prior.prior.exact_selector()
    work = defaultdict(dict)
    task_rows = {r["task"]: r for r in cohort["tasks"]}
    for r in cohort["tasks"]:
        for slot in ("S1", "S2", "S3"):
            role = r["roles"][slot]
            require(role["record_id"] != r["roles"]["Q1"]["record_id"], "Support overlaps its independent Query")
            work[role["file"]][role["position"]] = r["task"], slot, role
    require(sum(map(len, work.values())) == 54, "Wrong Support count")
    features, packets, source, policies = defaultdict(dict), defaultdict(dict), defaultdict(dict), {}
    source_read_bytes, archive_manifest = 0, []
    started = time.monotonic_ns()
    for filename, positions in work.items():
        raw = (s.CACHE / filename).read_bytes()
        digest_hex = s.sha(raw)
        source_read_bytes += len(raw)
        require(all((len(raw), digest_hex) == (r["archive_bytes"], r["archive_sha256"]) for _, _, r in positions.values()),
                "Source archive bytes drifted")
        doc = s.Document(raw)
        root = doc.fields()
        identity = prior.prior.source_data(doc, root)
        env = doc.fields(doc.fields(root["info"][0])["environment_info"][0])
        policy = doc.scalar(env["policy"])
        runtime = s.runtime(s.CACHE, identity["commit"])
        archive_manifest.append({"archive": filename, "source_sha256": digest_hex, "bytes": len(raw),
                                 "registered_supports": len(positions)})
        for i, span in enumerate(doc.array(root["simulations"])):
            if i not in positions:
                continue
            task, slot, role = positions[i]
            fields = doc.fields(span[0])
            require((doc.scalar(fields["task_id"]), doc.scalar(fields["id"]), doc.scalar(fields["trial"])) ==
                    (task, role["record_id"], role["trial"]), "Original Support identity drifted")
            require((identity["agent"], identity["user"], identity["policy"], identity["commit"], identity["domain"]) ==
                    (role["agent"], role["user_model"], role["policy_sha256"], role["runtime_git_commit"], "airline"),
                    "Archive metadata differs from the registered role")
            require(runtime == cohort["runtime_objects_by_commit"][identity["commit"]]
                    and policies.setdefault(task, policy) == policy, "Same-task policy or runtime identity mismatch")
            messages = s.public_messages(doc, fields["messages"])
            events, errors = s.visible(messages)
            require(not errors and s.digest(events) == role["visible_sha256"] and len(events) == role["events"],
                    "Visible exact source differs from registration")
            source_view, states, _ = s.project(doc, span, role, task)
            projected, redaction_counts = sanitize(task, events, slot)
            require([e[:2] for e in projected["events"]] == [e[:2] for e in s.projection(events, slot)["events"]],
                    "Projection must preserve evidence addresses and roles")
            features[task][slot] = {"model": role["agent"], "features": s.coverage_features(events, source_view),
                                    "certs": s.certificate_features(events, states, s.receipts(messages))}
            packets[task][slot] = {"events": projected["events"]}
            source[task][slot] = {k: role[k] for k in ("record_id", "archive_sha256", "position", "visible_sha256",
                                                     "policy_sha256", "scene_sha256", "events")}
            source[task][slot]["redaction_counts"] = redaction_counts
    choices, costs, materials = {}, {}, {}
    for task in cohort["ordered_tasks"]:
        require(set(features[task]) == {"S1", "S2", "S3"}, f"Support slots missing: {task}")
        began = time.process_time_ns()
        choice = selector(task, features[task], cohort["prior_seed"])
        costs[task] = time.process_time_ns() - began
        winner = next(o for o in choice["options"] if o["pair"] == choice["evidence"])
        witness = [
            {k: ref[k] for k in ("operation", "feature", "subcategory", "left", "right")}
            for ref in winner["pair_only_witnesses"]
        ][:2]
        choices[task] = {k: choice[k] for k in ("random", "coverage", "evidence", "changed", "evidence_strict_gain")}
        choices[task]["witnesses"] = witness
        choices[task]["pairs_evaluated"] = len(choice["options"])
        policy = [{"id": f"policy_{i:02}", "text": text}
                  for i, text in enumerate(policies[task].split("\n\n"), 1) if text.strip()]
        materials[task] = {"input": {"objective": protocol["objective"], "policy": policy,
                                     "endpoints": protocol["endpoints"]}, "support": packets[task]}
    save(OUT / "materials.json", materials)
    save(OUT / "selection.json", {"tasks": choices, "source": source, "archives": archive_manifest,
                                  "registration_sha256": digest(root_lock)})
    costs_file = OUT / "costs.json"
    measures = {"registered_supports": 54, "source_archive_bytes_for_digest_and_offsets": source_read_bytes,
                "query_bodies_read": 0, "outcomes_read": 0, "model_calls": 0}
    if not costs_file.is_file():
        save(costs_file, {**measures, "selection_cpu_ns_by_task": costs, "runtime_ns": time.monotonic_ns() - started})
    else:
        require(all(read(costs_file)[k] == v for k, v in measures.items()), "Report capacity changed")
    dependencies = (PRE, EXP / "scale_v21_dev/airline_pool_extension/check.py",
                    EXP / "scale_v21_dev/airline_pool_extension/pair_selector.py",
                    EXP / "scale_v21_dev/airline_prospective/support.py", masking, HERE / "prepare_support.py", root_lock)
    products = ("materials.json", "selection.json", "costs.json")
    save(OUT / "delivery.lock.json", {"registration_sha256": digest(root_lock),
                                      "files": {n: digest(OUT / n) for n in products},
                                      "code_sha256": {str(p.relative_to(EXP)): digest(p) for p in dependencies},
                                      "selector_source_sha256": selection_sha, "selector_ancestor_code_sha256": original_sha})
    print(len(materials), "tasks,", sum(v["changed"] for v in choices.values()), "strict changes", flush=True)


if __name__ == "__main__":
    main()
