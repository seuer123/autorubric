#!/usr/bin/env python3
"""Import pinned public tau-bench logs without exposing hidden reference data.

No package imports from the downloaded repository, no model calls, no credentials.
Run with --source-dir PATH for cached files, or --download for official downloads.
The source corpus is legacy and lacks runtime provenance: it is exploratory only.
"""

from __future__ import annotations

import argparse
import ast
import collections
import concurrent.futures
import hashlib
import json
import re
import tempfile
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


REPOSITORY = "https://github.com/sierra-research/tau-bench"
REVISION = "59a200c6d575d595120f1cb70fea53cef0632f6b"
TREE_SHA = "c0f3df6c63e9bd9399d9434a19b07a4e762d1899"
RAW_ROOT = f"https://raw.githubusercontent.com/sierra-research/tau-bench/{REVISION}/"
MODELS = ("gpt-4o", "sonnet-35-new")
DOMAINS = ("airline", "retail")
# Fixed before any rubric generation or judging. Expected actions and simulator
# instructions are consulted ONLY for offline split/version auditing, never prompts.
# The two dev intent families (booking / exchange) stay entirely on the dev side.
TASK_PLAN = (
    ("airline", 0, "dev"), ("airline", 11, "dev"),
    ("airline", 1, "test"), ("airline", 6, "test"),
    ("airline", 14, "test"), ("airline", 16, "test"),
    ("retail", 0, "dev"), ("retail", 7, "dev"),
    ("retail", 15, "test"), ("retail", 22, "test"),
    ("retail", 51, "test"), ("retail", 56, "test"),
)
VISIBLE_STEP_KEYS = {"id", "role", "content", "tool_name", "arguments", "result"}
HIDDEN_KEYS = {"reward", "reward_info", "info", "instruction", "expected_actions",
               "user_goal", "gt_data_hash", "reference_labels", "gold_labels"}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sha256(value):
    return hashlib.sha256(value).hexdigest()


def git_blob_sha(value):
    return hashlib.sha1(b"blob " + str(len(value)).encode() + b"\0" + value).hexdigest()


def source_url(path):
    return f"{REPOSITORY}/blob/{REVISION}/{path}"


def cache_path(cache, path):
    return cache / path.replace("/", "__")


def request_public(url):
    request = urllib.request.Request(url, headers={"User-Agent": "autorubric-public-import/1"})
    with urllib.request.urlopen(request, timeout=50) as response:
        return response.read()


def load_sources(cache, download):
    cache.mkdir(parents=True, exist_ok=True)
    tree_file = cache / "tree.json"
    if not tree_file.exists():
        if not download:
            raise ValueError("Missing tree.json; use --download or a complete --source-dir cache.")
        tree_file.write_bytes(request_public(
            f"https://api.github.com/repos/sierra-research/tau-bench/git/trees/{TREE_SHA}?recursive=1"))
    tree = json.loads(tree_file.read_text(encoding="utf-8"))
    if tree.get("sha") != TREE_SHA or tree.get("truncated"):
        raise ValueError("Source tree is not the complete pinned official tree.")
    entries = {item["path"]: item for item in tree["tree"] if item["type"] == "blob"}
    paths = ["LICENSE", "README.md"]
    for domain in DOMAINS:
        paths += [f"historical_trajectories/{model}-{domain}.json" for model in MODELS]
        paths += [f"tau_bench/envs/{domain}/wiki.md", f"tau_bench/envs/{domain}/tasks_test.py"]
        paths += sorted(path for path in entries if path.startswith(f"tau_bench/envs/{domain}/tools/")
                        and path.endswith(".py"))

    def read_one(path):
        file = cache_path(cache, path)
        if not file.exists():
            if not download:
                raise ValueError(f"Missing source: {path}; use --download.")
            raw = request_public(RAW_ROOT + path)
            file.write_bytes(raw)
        raw = file.read_bytes()
        entry = entries[path]
        if len(raw) != entry["size"] or git_blob_sha(raw) != entry["sha"]:
            raise ValueError(f"Pinned Git blob integrity check failed: {path}")
        return path, raw, {
            "path": path, "url": source_url(path), "raw_url": RAW_ROOT + path,
            "commit_sha": REVISION, "git_blob_sha": entry["sha"],
            "sha256": sha256(raw), "bytes": len(raw), "git_blob_verified": True,
        }

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        result = list(pool.map(read_one, paths))
    return {path: raw for path, raw, _ in result}, {path: meta for path, _, meta in result}


def literal_task(node):
    """Read declarative Task/Action syntax without executing downloaded Python."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"Task", "Action"}:
        if node.args or any(k.arg is None for k in node.keywords):
            raise ValueError("Unsupported task declaration.")
        return {k.arg: literal_task(k.value) for k in node.keywords}
    if isinstance(node, (ast.List, ast.Tuple)):
        return [literal_task(item) for item in node.elts]
    if isinstance(node, ast.Dict):
        return {literal_task(k): literal_task(v) for k, v in zip(node.keys, node.values)}
    return ast.literal_eval(node)


def read_task_definitions(raw):
    module = ast.parse(raw.decode("utf-8"))
    for node in module.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in {"TASKS_TEST", "TASKS"} for t in node.targets):
            return literal_task(node.value)
    raise ValueError("TASKS_TEST/TASKS declaration missing.")


def read_tool_schemas(sources, domain):
    schemas = []
    for path, raw in sorted(sources.items()):
        if not path.startswith(f"tau_bench/envs/{domain}/tools/") or not path.endswith(".py"):
            continue
        for node in ast.walk(ast.parse(raw.decode("utf-8"))):
            if isinstance(node, ast.FunctionDef) and node.name == "get_info":
                returns = [item for item in node.body if isinstance(item, ast.Return)]
                if len(returns) != 1:
                    raise ValueError(f"Nonliteral tool schema: {path}")
                schema = ast.literal_eval(returns[0].value)
                schemas.append((schema, path))
    if not schemas:
        raise ValueError(f"No public tool schemas in {domain}.")
    return schemas


def normalize_steps(messages):
    steps, mapping = [], []
    for index, message in enumerate(messages):
        role = message.get("role")
        if role not in {"system", "user", "assistant", "tool"}:
            raise ValueError(f"Unrecognized source message role: {role}")
        if message.get("content") is not None and not isinstance(message["content"], str):
            raise ValueError("Nontext source message needs a dedicated lossless adapter.")
        base = {"id": f"e{index:03d}", "role": role, "content": message.get("content") or ""}
        calls = message.get("tool_calls") or []
        if calls:
            if role != "assistant":
                raise ValueError("Tool calls attached to a nonassistant message.")
            emitted = []
            for ci, call in enumerate(calls):
                step = dict(base)
                if len(calls) > 1:
                    step["id"] += f"-call{ci + 1}"
                    if ci:
                        step["content"] = ""
                function = call["function"]
                arguments = function["arguments"]
                step["tool_name"] = function["name"]
                step["arguments"] = json.loads(arguments) if isinstance(arguments, str) else arguments
                steps.append(step)
                emitted.append(step["id"])
        else:
            if role == "tool":
                base["tool_name"] = message["name"]
                try:
                    base["result"] = json.loads(message["content"])
                except (ValueError, TypeError):
                    base["result"] = message.get("content")
            steps.append(base)
            emitted = [base["id"]]
        mapping.append({"source_message_index": index, "step_ids": emitted,
                        "source_message_sha256": sha256(canonical(message))})
    return steps, mapping


def completion_status(record):
    messages = record.get("traj")
    if not isinstance(messages, list) or not messages or messages[0].get("role") != "system":
        return False, "missing_system_or_messages"
    if not any(m.get("role") == "user" for m in messages):
        return False, "missing_user_request"
    pending = []
    for message in messages:
        pending.extend(str(call.get("id")) for call in message.get("tool_calls") or [])
        if message.get("role") == "tool":
            call_id = str(message.get("tool_call_id"))
            if call_id not in pending:
                return False, "unmatched_tool_result"
            pending.remove(call_id)
    if pending:
        return False, "missing_tool_result"
    last = messages[-1]
    if last.get("role") == "user" and "###STOP###" in (last.get("content") or ""):
        return True, "simulator_stop"
    if last.get("role") == "tool" and last.get("name") == "transfer_to_human_agents":
        return True, "human_handoff"
    return False, "no_confirmed_terminal_marker"


def same_task_payload(task):
    return {key: task.get(key) for key in ("user_id", "instruction", "actions", "outputs")}


def preserve_frozen_pilot_metadata(task, source_records):
    """Keep the already-run retail-0 pilot task byte-for-byte JSON-equivalent.

    Its richer provenance remains in the separate audit. This compatibility rule
    is deterministic from public sources; it never reads previous model outputs.
    """
    if task["id"] != "tau-retail-0":
        return
    task["provenance"] = {
        "kind": "public", "source_url": REPOSITORY, "revision": REVISION,
        "source_task_id": 0, "version_alignment": "unverified", "formal_experiment_eligible": False,
        "goal_source": "first agent-visible user message of first support trajectory; other openings retained per trajectory",
        "notes": "Exploratory public data. Historical runtime model/tool/DB revision is not recorded; not eligible for main conclusions. Requirements and weak features are empty.",
    }
    keys = ("kind", "source_url", "revision", "source_file_sha256", "source_record_index",
            "source_task_id", "source_trial", "record_sha256", "version_alignment",
            "formal_experiment_eligible", "complete_source_message_count")
    for trajectory in task["trajectories"]:
        trajectory["provenance"] = {k: trajectory["provenance"][k] for k in keys}
        trajectory["provenance"]["record_sha256"] = sha256(
            json.dumps(source_records[trajectory["id"]], sort_keys=True).encode("utf-8"))


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(path)


def audit_visible(dataset, source_records):
    """Check exact schema boundaries and full-message transformations."""
    task_ids, all_trajectory_ids = set(), set()
    for task in dataset["tasks"]:
        if task["id"] in task_ids or task["requirements"]:
            raise ValueError("Duplicate task or fabricated requirement.")
        task_ids.add(task["id"])
        signatures = set()
        for tr in task["trajectories"]:
            if tr["id"] in all_trajectory_ids or tr["features"]:
                raise ValueError("Duplicate trajectory or fabricated annotation.")
            all_trajectory_ids.add(tr["id"])
            record = source_records[tr["id"]]
            expected, _ = normalize_steps(record["traj"])
            if tr["steps"] != expected:
                raise ValueError("Visible events differ from full source normalization.")
            if any(set(step) - VISIBLE_STEP_KEYS for step in tr["steps"]):
                raise ValueError("Unexpected event metadata.")
            if len({step["id"] for step in tr["steps"]}) != len(tr["steps"]):
                raise ValueError("Duplicate event ID.")
            signature = sha256(canonical([{k: v for k, v in s.items() if k != "id"} for s in tr["steps"]]))
            if signature in signatures:
                raise ValueError("Duplicate visible log, including support/query leakage.")
            signatures.add(signature)
            for obj in (task, tr, task["provenance"], tr["provenance"]):
                if HIDDEN_KEYS.intersection(obj):
                    raise ValueError("Hidden source field leaked into visible metadata.")
            hidden_instruction = record["info"]["task"].get("instruction", "")
            visible_context = canonical({"goal": task["goal"], "policy": task["policy"], "tools": task["tools"]}).decode()
            if hidden_instruction and hidden_instruction in visible_context:
                raise ValueError("Hidden simulator instruction copied into task context.")
        if not any(t["role"] == "support" for t in task["trajectories"]) or not any(t["role"] == "query" for t in task["trajectories"]):
            raise ValueError("A task lacks independent support/query logs.")
        first_support = next(t for t in task["trajectories"] if t["role"] == "support")
        if task["goal"] != next(s["content"] for s in first_support["steps"] if s["role"] == "user"):
            raise ValueError("Task goal must be an actual agent-visible first user message.")
    return {"passed": True, "checks": [
        "source files match pinned official Git blob hashes",
        "full source-message normalization equals every imported visible log",
        "unique task/trajectory/event identifiers",
        "no identical support/query logs after removing event IDs",
        "requirements and features are empty, not fabricated",
        "task goal is copied only from the first support log's first user message",
        "hidden source fields excluded from visible task and trajectory metadata",
        "no hidden user instruction copied into task context",
    ]}


def normalized_tokens(text):
    # Only used inside the isolated audit, never to create task features.
    text = re.sub(r"[\w.+-]+@[\w.-]+", " EMAIL ", text.lower())
    return set(re.findall(r"[a-z]{3,}", text))


def split_audit(task_records):
    dev = [item for item in task_records if item["split"] == "dev"]
    test = [item for item in task_records if item["split"] == "test"]
    comparisons = []
    problems = []
    for left in dev:
        for right in test:
            if left["domain"] != right["domain"]:
                continue
            a, b = normalized_tokens(left["hidden_task"]["instruction"]), normalized_tokens(right["hidden_task"]["instruction"])
            jaccard = len(a & b) / max(1, len(a | b))
            same_user = left["hidden_task"].get("user_id") == right["hidden_task"].get("user_id")
            same_instruction = left["hidden_task"]["instruction"] == right["hidden_task"]["instruction"]
            comparisons.append({"dev_task": left["task_id"], "test_task": right["task_id"],
                                "instruction_token_jaccard": round(jaccard, 4), "same_user": same_user,
                                "identical_instruction": same_instruction})
            if same_user or same_instruction or jaccard >= 0.60:
                problems.append(comparisons[-1])
    return {"method": "fixed task IDs; dev booking/exchange intent families kept separate from test intents; same-user and instruction-overlap audit",
            "note": "This is an operational near-duplicate audit, not proof of semantic independence. Shared benchmark domain policies are expected. Hidden source instructions are used only in this isolated split audit.",
            "near_duplicate_threshold": 0.60, "violations": problems, "cross_split_comparisons": comparisons}


def import_corpus(sources, source_manifest):
    corpus, corpus_stats = {}, []
    for domain in DOMAINS:
        for model in MODELS:
            path = f"historical_trajectories/{model}-{domain}.json"
            records = json.loads(sources[path])
            corpus[domain, model] = records
            counts = collections.Counter(r["task_id"] for r in records)
            identities = [(r["task_id"], r["trial"]) for r in records]
            if len(set(identities)) != len(identities):
                raise ValueError(f"Ambiguous model/task/trial identity in {path}")
            corpus_stats.append({"path": path, "model_label": model, "domain": domain,
                                 "record_count": len(records), "task_count": len(counts),
                                 "trials_per_task_distribution": dict(collections.Counter(counts.values())),
                                 "completion_status_counts": dict(collections.Counter(completion_status(r)[1] for r in records))})
    tools_by_domain = {d: read_tool_schemas(sources, d) for d in DOMAINS}
    definitions = {d: read_task_definitions(sources[f"tau_bench/envs/{d}/tasks_test.py"]) for d in DOMAINS}
    tasks, hidden, excluded, task_audits, record_lookup = [], [], [], [], {}
    for domain, task_number, split in TASK_PLAN:
        tid = f"tau-{domain}-{task_number}"
        trajectories, signatures, source_tasks, policies = [], {}, [], []
        for model in MODELS:
            path = f"historical_trajectories/{model}-{domain}.json"
            for record_index, record in enumerate(corpus[domain, model]):
                if record["task_id"] != task_number:
                    continue
                trajectory_id = f"{tid}-{model}-trial-{record['trial']}"
                complete, termination = completion_status(record)
                if not complete:
                    excluded.append({"trajectory_id": trajectory_id, "reason": termination, "source_path": path, "record_index": record_index})
                    continue
                steps, mapping = normalize_steps(record["traj"])
                signature = sha256(canonical([{k: v for k, v in step.items() if k != "id"} for step in steps]))
                if signature in signatures:
                    excluded.append({"trajectory_id": trajectory_id, "reason": "duplicate_visible_transcript", "duplicate_of": signatures[signature], "source_path": path, "record_index": record_index})
                    continue
                signatures[signature] = trajectory_id
                role = "support" if record["trial"] < 2 else "query"
                provenance = {
                    "kind": "public", "source_url": source_url(path), "revision": REVISION,
                    "source_file_sha256": source_manifest[path]["sha256"],
                    "source_record_index": record_index, "source_task_id": task_number,
                    "source_trial": record["trial"], "record_sha256": sha256(canonical(record)),
                    "record_hash_format": "UTF-8 canonical JSON: sorted keys, no separators whitespace, ensure_ascii=False",
                    "visible_steps_sha256": signature, "version_alignment": "unverified",
                    "formal_experiment_eligible": False, "complete_source_message_count": len(record["traj"]),
                    "normalization": "all source messages retained; JSON tool arguments/results parsed; multi-call messages expanded without repeating content",
                    "terminal_status": termination,
                    "model_version": "unverified; filename label only, no runtime deployment identifier",
                }
                trajectories.append({"id": trajectory_id, "model": model, "role": role,
                                     "steps": steps, "features": {}, "provenance": provenance})
                record_lookup[trajectory_id] = record
                policies.append(record["traj"][0]["content"])
                source_tasks.append(same_task_payload(record["info"]["task"]))
                hidden.append({"task_id": tid, "trajectory_id": trajectory_id, "source_url": source_url(path),
                               "source_model_label": model,
                               "source_record_index": record_index, "source_trial": record["trial"],
                               "record_sha256": provenance["record_sha256"],
                               "hidden_source_fields": {key: value for key, value in record.items() if key != "traj"},
                               "message_mapping": mapping,
                               "source_message_metadata": [
                                   {"source_message_index": i, "role": m["role"],
                                    "tool_call_id": m.get("tool_call_id"),
                                    "tool_call_ids": [c.get("id") for c in m.get("tool_calls") or []]}
                                   for i, m in enumerate(record["traj"])],
                               "label_status": "raw benchmark metadata; not independent requirement-level human reference labels"})
        if not trajectories or len({canonical(value) for value in source_tasks}) != 1 or len(set(policies)) != 1:
            raise ValueError(f"Missing logs or inconsistent task/policy identity: {tid}")
        source_task = source_tasks[0]
        wiki_path = f"tau_bench/envs/{domain}/wiki.md"
        task_path = f"tau_bench/envs/{domain}/tasks_test.py"
        wiki = sources[wiki_path].decode("utf-8")
        policy_match = policies[0] == wiki
        policy_normalized_match = policies[0].strip() == wiki.strip()
        definition_match = source_task == same_task_payload(definitions[domain][task_number])
        first_support = next(t for t in trajectories if t["role"] == "support")
        goal = next(s["content"] for s in first_support["steps"] if s["role"] == "user")
        schema_sources = [{"tool_name": schema["function"]["name"], **source_manifest[path]} for schema, path in tools_by_domain[domain]]
        task = {"id": tid, "title": f"公开{'航空' if domain == 'airline' else '零售'}任务 {task_number}",
                "domain": domain, "split": split, "goal": goal, "policy": policies[0],
                "tools": [schema for schema, _ in tools_by_domain[domain]], "requirements": [],
                "trajectories": trajectories,
                "provenance": {"kind": "public", "source_url": REPOSITORY, "revision": REVISION,
                    "source_task_id": task_number, "version_alignment": "unverified",
                    "formal_experiment_eligible": False,
                    "goal_source_trajectory_id": first_support["id"],
                    "goal_source": "actual first agent-visible user request; differing openings retained in every trajectory",
                    "policy_source": source_manifest[wiki_path], "tool_schema_sources": schema_sources,
                    "policy_text_matches_pinned_wiki": policy_match,
                    "policy_text_matches_after_strip": policy_normalized_match,
                    "task_payload_matches_pinned_definition": definition_match,
                    "runtime_tool_schema_alignment": "unverified", "runtime_database_alignment": "unverified",
                    "runtime_model_version_alignment": "unverified",
                    "notes": "Legacy public corpus for exploratory pipeline runs. Packaging commit and matching policy/task text do not establish runtime tool/DB/model versions. Not eligible for main empirical conclusions."}}
        full_provenance = task["provenance"]
        preserve_frozen_pilot_metadata(task, record_lookup)
        tasks.append(task)
        openings = [{"trajectory_id": tr["id"], "model": tr["model"], "role": tr["role"],
                     "first_user_request": next(step["content"] for step in tr["steps"] if step["role"] == "user")}
                    for tr in trajectories]
        task_audits.append({"task_id": tid, "domain": domain, "split": split,
                           "hidden_task": source_task,
                           "full_task_provenance": full_provenance,
                           "historical_hidden_task_identical_across_all_included_trials": True,
                           "first_user_requests": openings,
                           "unique_first_user_request_count": len({x["first_user_request"] for x in openings}),
                           "goal_source_trajectory_id": first_support["id"],
                           "historical_vs_pinned_task_differing_fields": [key for key in source_task if source_task[key] != same_task_payload(definitions[domain][task_number])[key]],
                           "task_definition_source": source_manifest[task_path],
                           "policy_text_exact_match": policy_match,
                           "policy_text_match_after_strip": policy_normalized_match,
                           "hidden_task_matches_pinned_definition": definition_match,
                           "source_model_labels": sorted({t["model"] for t in trajectories}),
                           "actual_counts_by_model_and_role": {model: dict(collections.Counter(t["role"] for t in trajectories if t["model"] == model)) for model in MODELS},
                           "actual_trials_by_model": {model: [t["provenance"]["source_trial"] for t in trajectories if t["model"] == model] for model in MODELS}})
    dataset = {"schema_version": 1, "provenance": {
        "kind": "public", "source_url": REPOSITORY, "revision": REVISION,
        "version_alignment": "unverified", "formal_experiment_eligible": False,
        "license": "MIT (Sierra); source license retained in isolated provenance audit",
        "notes": "Real legacy public trajectories, no synthetic substitutions. Two domains of one benchmark, not independent datasets. Requirements and weak features intentionally empty. Hidden metadata stored separately under data/audit/."}, "tasks": tasks}
    validation = audit_visible(dataset, record_lookup)
    partition = split_audit(task_audits)
    if partition["violations"]:
        raise ValueError("Fixed split failed the documented near-duplicate audit; inspect source before changing the preregistered task list.")
    summary = {"task_count": len(tasks), "trajectory_count": sum(len(t["trajectories"]) for t in tasks),
               "source_corpus_record_count": sum(x["record_count"] for x in corpus_stats),
               "records_outside_fixed_task_plan": sum(x["record_count"] for x in corpus_stats) - sum(len(t["trajectories"]) for t in tasks) - len(excluded),
               "split_counts": dict(collections.Counter(t["split"] for t in tasks)),
               "role_counts": dict(collections.Counter(tr["role"] for t in tasks for tr in t["trajectories"])),
               "model_counts": dict(collections.Counter(tr["model"] for t in tasks for tr in t["trajectories"])),
               "domain_task_counts": dict(collections.Counter(t["domain"] for t in tasks)),
               "excluded_record_count": len(excluded), "formal_experiment_eligible_task_count": 0}
    audit = {"schema_version": 1, "purpose": "isolated source and split audit; NEVER pass this file to generation, annotation, selection, or evaluation APIs",
             "checked_at": datetime.now(timezone.utc).isoformat(), "repository": REPOSITORY, "commit_sha": REVISION,
             "tree_sha": TREE_SHA, "source_files": list(source_manifest.values()), "source_corpus_summary": corpus_stats,
             "summary": summary, "fixed_task_plan": [{"domain": d, "source_task_id": n, "split": s} for d, n, s in TASK_PLAN],
             "role_assignment": "For each filename model, original trials 0 and 1 are support; all other retained trials are query. Exact duplicate logs removed before final export; no fabricated replacements.",
             "split_audit": partition, "task_audits": task_audits, "excluded_records": excluded,
             "validation": validation, "visible_dataset_sha256": sha256(canonical(dataset)),
             "visible_dataset_hash_format": "UTF-8 canonical JSON: sorted keys, no separators whitespace, ensure_ascii=False",
             "subset_selection": "Manual exploratory subset with 6 tasks per domain, four dev/eight test intent separation, and complete published trials from both source models. Not a random or representative benchmark sample. No reward value was used for task selection.",
             "frozen_pilot_compatibility": "tau-retail-0 retains its original minimal provenance and sorted-key default-json record hashes; complete canonical hashes and expanded provenance are retained in this audit and hidden-source audit",
             "version_alignment": "unverified", "formal_experiment_eligible": False,
             "limitations": [
                 "Source commit pins the published files, not the historical runtime environment.",
                 "Embedded policies and hidden task payloads are compared with the pinned repository; tool schemas, database snapshots and exact deployed model versions are not recorded in the historical logs.",
                 "Source filename labels identify only two model sources, not three models and not exact API versions.",
                 "Termination markers and paired tool results establish structural completeness of the published transcript; they do not independently prove every hidden runtime event was logged.",
                 "Support and query are distinct trials of the same underlying source task, not held-out source models.",
                 "The task goal is one actual visible opening, not a complete hidden user goal; later requirements must be inferred only from permitted task context and visible dialogue.",
                 "Reference task actions are one benchmark reference, not mandatory per-call behavior. Raw benchmark rewards are not requirement-level ground truth.",
                 "Data are suitable for exploratory debugging and cost/schema pilots only; exclude from main scientific claims until runtime provenance is independently established or controlled recollection is completed.",
             ], "source_license_text": sources["LICENSE"].decode("utf-8")}
    hidden_audit = {"schema_version": 1, "purpose": "HIDDEN audit-only source metadata, not model input or gold requirement labels",
                    "commit_sha": REVISION, "records": hidden}
    return dataset, audit, hidden_audit


def outcome_references(hidden_audit):
    """Native historical benchmark outcomes only, never process-rubric labels."""
    records = []
    for item in hidden_audit["records"]:
        original = item["hidden_source_fields"]
        reward_info = original.get("info", {}).get("reward_info") or {}
        records.append({
            "task_id": item["task_id"], "trajectory_id": item["trajectory_id"],
            "source_url": item["source_url"], "source_record_index": item["source_record_index"],
            "source_model_label": item["source_model_label"],
            "source_trial": item["source_trial"], "source_record_sha256": item["record_sha256"],
            "native_reward": original.get("reward"),
            "native_reward_info_reward": reward_info.get("reward"),
            "native_reward_components": {k: v for k, v in (reward_info.get("info") or {}).items()
                                         if k.startswith("r_")},
            "reference_scope": "historical benchmark native outcome only",
            "version_alignment": "unverified", "formal_experiment_eligible": False,
        })
    return {
        "schema_version": 1, "commit_sha": REVISION,
        "purpose": "ISOLATED native outcome references; never generation/scoring input; not independent process-rubric truth",
        "record_hash_format": "UTF-8 canonical JSON: sorted keys, no separators whitespace, ensure_ascii=False",
        "records": records,
    }


def markdown_report(audit):
    s = audit["summary"]
    max_overlap = max((x["instruction_token_jaccard"] for x in audit["split_audit"]["cross_split_comparisons"]), default=0)
    exact_policy = sum(t["policy_text_exact_match"] for t in audit["task_audits"])
    exact_task = sum(t["hidden_task_matches_pinned_definition"] for t in audit["task_audits"])
    different_tasks = ", ".join(t["task_id"] for t in audit["task_audits"] if not t["hidden_task_matches_pinned_definition"])
    task_lines = "\n".join(f"- `{t['task_id']}`：{t['split']}；实际试次 " + ", ".join(f"{m}={len(v)}" for m, v in t["actual_trials_by_model"].items()) for t in audit["task_audits"])
    return f"""# 公开 τ-bench 历史轨迹导入审计

## 结论

已导入 {s['task_count']} 个真实公开任务、{s['trajectory_count']} 条完整发布日志；包含 2 个来源模型标签和 2 个领域。固定划分为 4 个开发任务和 8 个测试任务，支持轨迹 {s['role_counts'].get('support', 0)} 条、被评轨迹 {s['role_counts'].get('query', 0)} 条。零售与航空属于同一个基准的不同领域，不能当作两个独立数据集。

**版本对齐状态为 `unverified`，`formal_experiment_eligible=false`。** 可用于探索性系统演示、接口与成本先导；不得用于论文主要有效性结论。文件来源已固定，不代表历史实际执行的工具、数据库和精确模型版本已被核实。

## 固定来源与完整性

- 官方仓库：{REPOSITORY}
- 固定提交：`{REVISION}`；Git tree：`{TREE_SHA}`。
- 四个历史日志文件：`historical_trajectories/{{gpt-4o,sonnet-35-new}}-{{airline,retail}}.json`。
- 来源文件均与固定 Git tree 的 blob SHA-1 及长度核对，并计算 SHA-256；每条记录保留来源 URL、提交、文件散列、数组位置、原始 task/trial、记录散列。
- 模型名称仅来自文件名；没有将 `sonnet-35-new` 冒充为已核实的精确部署版本。
- 只保留有用户 `###STOP###` 结束标记或人工接管终点，且工具调用/结果配对完整的记录。保留全部发布消息、系统政策和原始文本，不截短日志；JSON 参数和结果作等价解析，多调用消息可拆为可追溯事件。
- 已按去除事件 ID 的完整步骤内容去重；排除 {s['excluded_record_count']} 条记录，不补造数据。两个来源均有各自真实试次，未制造第三个模型。
- 四个源文件共有 {s['source_corpus_record_count']} 条记录，其中 {s['records_outside_fixed_task_plan']} 条属于固定任务计划之外，不是因评分或奖励被删除。上面的排除数只指候选 12 个任务内的完整性/去重排除。

## 任务与轨迹划分

{task_lines}

每个来源模型的原始 trial 0、1 固定为 support，其余实际保留试次为 query。划分在任何准则生成与评分之前固定。开发任务使用航空预订与零售换货两个意图族；测试任务使用其他意图，且开发/测试不共享相同用户、相同隐藏任务说明或检测到的近重复说明。离线审计中同领域跨划分说明的最大 token Jaccard 为 {max_overlap:.4f}，阈值为 0.60；这是可复查的筛查标准，不构成语义独立性的证明。隐藏任务说明只在隔离审计中用于查重，绝不用于方法提示。

这是按领域、意图和发布日志完整性人工固定的小规模探索子集，未按 reward 挑选任务；它不是随机抽样，也不代表整个基准的分布。任务全部试次终止的筛选条件本身可能形成选择偏差，不能把这里的汇总结果解释为模型在整个基准上的表现。

## 可见材料与隔离材料

`data/public_tau.json` 中 `task.goal` 只复制按固定来源模型顺序、原始记录顺序取得的第一条 support 的真实首轮用户消息；当前为 GPT-4o trial 0。这个字段是代表性可见开场，不是完整统一用户目标。各试次不同的首轮表达及后续对话均在各自步骤中保留，不拼接隐藏目标，也不借 query 补全生成时的目标。每个任务的全部来源模型、全部保留试次的隐藏任务载荷完全一致；具体首轮请求及不同请求数写入隔离审计。对 query 的动态要求只能依赖其实际可见对话逐步判定，不能把一条 support 中的所有已知事实无条件套到另一条 query。

`policy` 使用日志自带的系统政策，工具说明从固定提交的 `get_info()` 字面量安全解析，不执行下载的 Python。`requirements=[]`、`features={{}}`，没有伪造弱标签或金标准。已完成先导的 `tau-retail-0` 对象保持不变，扩充来源核查放在审计中；它的旧记录散列使用 Python 默认 JSON 序列化并排序键，其余新增记录及隔离审计采用明确标注的紧凑 UTF-8 规范序列化。

原始 reward、`info.task.instruction`、参考 actions、outputs、环境目标散列和其他隐藏信息仅保存到 `data/audit/public_tau_hidden.json`。`data/audit/public_tau_audit.json` 同样属于隔离审计材料，不可提交给生成器、弱标注器、选择器或评分器。可见日志中用户实际说出的内容和工具实际返回的内容保留，即使它们包含了用户在对话中明确告知的信息。

`data/audit/public_tau_outcome_reference.json` 单独导出 {s['trajectory_count']} 条原始环境 reward 与原生 reward 分量，只供后续隔离分析。该文件不包含隐藏目标或参考动作，不自动加载到 Lab 的任务扫描、模型评分或主界面指标中。环境结果只能作为该历史 benchmark 的结果参考，不能充当过程准则、合规性或报告真实性的人工真值。

## 版本证据边界

全部 {exact_policy}/{s['task_count']} 个任务的日志政策与固定 wiki 逐字符相同。历史隐藏任务载荷与固定 tasks_test 完全相同的是 {exact_task}/{s['task_count']}；不完全相同的任务为 {different_tasks}，差异字段在审计中逐项保留。已检查的差异是隐藏用户说明措辞，并未把当前 tasks_test 覆盖到历史日志。各任务内部跨模型、跨试次的历史隐藏任务载荷均完全一致。

工具 schema 来源固定且可追溯，但历史日志没有记载实际运行使用的工具 schema、数据库版本、精确 agent/user 模型或运行提交。无法仅凭同仓库或相同政策证明全栈版本一致，因此全部任务保持 `unverified`，主实验门禁不得绕过。

日志终止标记只证实发布转录的结构完整性，并非对隐藏运行事件的独立认证。原始环境奖励不等于要求级人工标签；参考动作也不自动成为必须遵循的唯一路径。当前查询集也不是未见来源模型测试，因为两个来源模型均在支持集合出现。

## 复用导入

在项目根目录执行 `python3 scripts/import_tau.py --source-dir /path/to/source-cache` 可离线重建。首次下载使用 `python3 scripts/import_tau.py --download`，仅访问官方 GitHub API 和 raw.githubusercontent.com，不调用模型或读取凭证。缓存路径的源文件名把 `/` 替换为 `__`，目录另有固定树的 `tree.json`。导入器核查 Git blob 后生成可见数据、隔离审计及本说明；下载失败或完整性失败会中止，不使用 fixture 替代公开记录。

上游采用 MIT 许可，版权与许可全文保留在隔离来源审计中。完整的源文件清单、散列、实际 trial 数、排除项和划分审计见审计 JSON。
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    root = Path(__file__).resolve().parents[1]
    parser.add_argument("--source-dir", type=Path, default=Path(tempfile.gettempdir()) / f"autorubric-tau-{REVISION}")
    parser.add_argument("--download", action="store_true", help="Fetch missing public files from the pinned official repository.")
    args = parser.parse_args()
    sources, manifest = load_sources(args.source_dir, args.download)
    dataset, audit, hidden = import_corpus(sources, manifest)
    write_json(root / "data/audit/public_tau_hidden.json", hidden)
    write_json(root / "data/audit/public_tau_audit.json", audit)
    write_json(root / "data/audit/public_tau_outcome_reference.json", outcome_references(hidden))
    write_json(root / "data/public_tau.json", dataset)
    (root / "docs").mkdir(exist_ok=True)
    (root / "docs/data_audit.md").write_text(markdown_report(audit), encoding="utf-8")
    print(json.dumps({"dataset": str(root / "data/public_tau.json"), **audit["summary"],
                      "version_alignment": "unverified", "formal_experiment_eligible": False}, ensure_ascii=False))


if __name__ == "__main__":
    main()
