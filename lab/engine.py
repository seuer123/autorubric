"""Deterministic support selection; no network, model, or scientific scoring.

Features are unverified annotations, not reference labels.  The selector only
uses allowlisted visible fields.  Its byte based token estimate is deliberately
conservative and must be replaced by a provider tokenizer for precise budgets.
"""

from __future__ import annotations

import copy
import hashlib
import itertools
import json
import math
import random
from typing import Any


STATES = {"satisfied", "violated", "na", "unknown"}
OBSERVABLE_STATES = {"satisfied", "violated"}
METHODS = {
    "rules", "random", "coverage", "combined", "relations",
    "relations_no_contrast", "relations_no_alternative", "relations_single",
}
WEIGHTS = {"requirement": 0.2, "contrast": 0.4, "alternative": 0.4}
ESTIMATOR = "conservative_utf8_bytes_v1; estimate, not a provider token count"
FEATURE_SOURCE = "unverified_support_annotations; never reference labels"
FIXTURE_NOTICE = (
    "人为编写的固定规则演示，仅验证系统流程；不是模型生成、科学实验结果或参考真值。"
)


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def estimate_tokens(value: Any) -> int:
    """One estimated token per UTF-8 byte of canonical JSON (conservative)."""
    return len(_json(value).encode("utf-8"))


def _digest(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()[:16]


def _requirement_view(requirement: dict) -> dict:
    return {key: copy.deepcopy(requirement[key]) for key in (
        "id", "text", "source", "condition", "evidence_needed", "allowed_paths"
    ) if key in requirement}


def _step_view(step: dict) -> dict:
    return {key: copy.deepcopy(step[key]) for key in (
        "id", "role", "content", "tool_name", "arguments", "result"
    ) if key in step}


def _index(task: dict) -> tuple[dict, dict]:
    requirements = {}
    for requirement in task.get("requirements", []):
        rid = requirement.get("id")
        if not isinstance(rid, str) or not rid or rid in requirements:
            raise ValueError("Requirement ids must be nonempty and unique.")
        requirements[rid] = requirement
    support, seen = {}, set()
    for trajectory in task.get("trajectories", []):
        tid = trajectory.get("id")
        if not isinstance(tid, str) or not tid or tid in seen:
            raise ValueError("Trajectory ids must be nonempty and unique.")
        seen.add(tid)
        if trajectory.get("role") not in {"support", "query"}:
            raise ValueError("Each trajectory needs an explicit support/query role.")
        if trajectory["role"] != "support":
            continue
        step_ids = [step.get("id") for step in trajectory.get("steps", [])]
        if any(not isinstance(sid, str) or not sid for sid in step_ids) or len(set(step_ids)) != len(step_ids):
            raise ValueError("Step ids must be nonempty and unique within a trajectory.")
        support[tid] = trajectory
    return requirements, support


def _feature_view(trajectory: dict, requirements: dict) -> dict:
    """Keep weak annotations visible; mark unsupported assertions unusable."""
    steps = {step["id"]: step for step in trajectory.get("steps", [])}
    clean = {}
    for rid, feature in sorted(trajectory.get("features", {}).items()):
        if rid not in requirements or not isinstance(feature, dict):
            continue
        state = feature.get("state", "unknown")
        if not isinstance(state, str) or state not in STATES:
            raise ValueError("Invalid weak feature state for " + rid)
        original_evidence = feature.get("evidence", [])
        if not isinstance(original_evidence, list) or any(not isinstance(sid, str) for sid in original_evidence):
            raise ValueError("Weak feature evidence must be a list of step ids.")
        evidence = sorted({sid for sid in original_evidence if isinstance(sid, str) and sid in steps})
        # Dangling citations must not partially rescue an asserted positive/negative.
        cited = bool(evidence) and len(evidence) == len(set(original_evidence))
        has_content = any(any(steps[sid].get(key) not in (None, "", {}, []) for key in (
            "content", "arguments", "result"
        )) for sid in evidence)
        condition_matches = ("condition" not in feature or feature["condition"] == requirements[rid].get("condition"))
        applicable = "applicable" not in feature or feature["applicable"] is True
        observable = state in OBSERVABLE_STATES and cited and has_content and condition_matches and applicable
        path = feature.get("path", "")
        path = path.strip() if isinstance(path, str) else ""
        if path.lower() in {"unknown", "na", "n/a", "none", "null"}:
            path = ""
        clean[rid] = {
            "state": state,
            "evidence": evidence,
            "path": path,
            "usable_for_relations": observable,
            "annotation_status": "weak_unverified_not_reference",
            "condition": copy.deepcopy(requirements[rid].get("condition", "")),
            "applicability_consistent": condition_matches and applicable,
        }
        difficulty = feature.get("difficulty")
        if difficulty is not None:
            if isinstance(difficulty, bool) or not isinstance(difficulty, (float, int)) or not math.isfinite(difficulty) or not 0 <= difficulty <= 1:
                raise ValueError("Weak difficulty must be a finite number in [0, 1].")
            clean[rid]["difficulty"] = float(difficulty)
            clean[rid]["difficulty_source"] = str(feature.get("difficulty_source", "unspecified_weak_diagnostic"))
    return clean


def _analysis(task: dict) -> dict:
    requirements, support = _index(task)
    features = {tid: _feature_view(trajectory, requirements) for tid, trajectory in support.items()}
    items = {}
    for tid in support:
        observable, states, paths = set(), set(), set()
        for rid, feature in features[tid].items():
            if not feature["usable_for_relations"]:
                continue
            branch = _json(requirements[rid].get("condition", ""))
            observable.add(rid)
            states.add((rid, branch, feature["state"]))
            # Strong coverage sees path categories in the same weak annotation pool.
            if feature["path"]:
                paths.add((rid, branch, feature["state"], feature["path"]))
        items[tid] = {"requirement": observable, "state": states, "path": paths}
    groups = {}
    for rid, requirement in sorted(requirements.items()):
        condition = copy.deepcopy(requirement.get("condition", ""))
        if not condition or not requirement.get("source"):
            continue
        declared_paths = requirement.get("allowed_paths", [])
        allowed_paths = {p.strip() for p in declared_paths if p.strip()} if isinstance(declared_paths, list) and all(isinstance(p, str) for p in declared_paths) else set()
        # A path label describes an implementation, not its legality. Require a
        # normative allowlist and source before rewarding an alternative pair.
        for left, right in itertools.combinations(sorted(support), 2):
            lf, rf = features[left].get(rid), features[right].get(rid)
            if not lf or not rf or not lf["usable_for_relations"] or not rf["usable_for_relations"]:
                continue
            kind = None
            if {lf["state"], rf["state"]} == OBSERVABLE_STATES:
                kind = "contrast"
            elif (lf["state"] == rf["state"] == "satisfied"
                  and lf["path"] != rf["path"]
                  and lf["path"] in allowed_paths and rf["path"] in allowed_paths):
                kind = "alternative"
            if kind is None:
                continue
            # Count each requirement/declared condition/type once, regardless of
            # how many weakly annotated pairs instantiate the same relation.
            key = _json([rid, condition, kind])
            group = groups.setdefault(key, {
                "id": "relation-" + _digest([rid, condition, kind]),
                "requirement_id": rid,
                "condition": condition,
                "kind": kind,
                "pairs": [],
                "feature_source": FEATURE_SOURCE,
                "caveat": "Requirement-level weak annotations only; declared applicability and policy allowlist are not independently verified. No causal or whole-trajectory equivalence claim.",
            })
            group["pairs"].append({
                "trajectory_ids": [left, right],
                "states": [lf["state"], rf["state"]],
                "paths": [lf["path"], rf["path"]],
                "evidence": {left: lf["evidence"], right: rf["evidence"]},
            })
    available = {key: set().union(*(value[key] for value in items.values())) if items else set()
                 for key in ("requirement", "state", "path")}
    return {"requirements": requirements, "support": support, "features": features,
            "items": items, "groups": groups, "available": available}


def _selected_relations(analysis: dict, ids: set) -> list:
    relations = []
    for _, group in sorted(analysis["groups"].items()):
        present = [pair for pair in group["pairs"] if set(pair["trajectory_ids"]) <= ids]
        if present:
            # One deterministic representative per covered group controls repeat
            # evidence and accounts for the exact note that enters generation.
            note = {key: copy.deepcopy(value) for key, value in group.items() if key != "pairs"}
            note.update(copy.deepcopy(present[0]))
            relations.append(note)
    return relations


def _material(task: dict, analysis: dict, ids: set) -> dict:
    unknown = ids - analysis["support"].keys()
    if unknown:
        raise ValueError("Only known support trajectories may enter generation: " + ", ".join(sorted(unknown)))
    context = {key: copy.deepcopy(task[key]) for key in (
        "id", "title", "domain", "goal", "policy", "tools"
    ) if key in task}
    context["requirements"] = [_requirement_view(value) for _, value in sorted(analysis["requirements"].items())]
    trajectories = []
    for tid in sorted(ids):
        trajectory = analysis["support"][tid]
        trajectories.append({
            "id": tid, "model": trajectory.get("model", "unknown"), "role": "support",
            "steps": [_step_view(step) for step in trajectory.get("steps", [])],
            "features": copy.deepcopy(analysis["features"][tid]),
        })
    return {"task": context, "support_trajectories": trajectories,
            "relations": _selected_relations(analysis, ids), "feature_source": FEATURE_SOURCE}


def selection_material(task: dict, ids: list[str]) -> dict:
    """Full visible context and complete chosen support logs; never query data."""
    if len(set(ids)) != len(ids):
        raise ValueError("Selected trajectory ids must be unique.")
    return _material(task, _analysis(task), set(ids))


def _coverage(analysis: dict, ids: set) -> dict:
    coverage = {}
    for key in ("requirement", "state", "path"):
        covered = set().union(*(analysis["items"][tid][key] for tid in ids)) if ids else set()
        total = len(analysis["available"][key])
        coverage[key] = {"covered": len(covered), "total": total, "ratio": len(covered) / total if total else 0.0}
    relations = _selected_relations(analysis, ids)
    for kind in ("contrast", "alternative"):
        total = sum(group["kind"] == kind for group in analysis["groups"].values())
        count = sum(group["kind"] == kind for group in relations)
        coverage[kind] = {"covered": count, "total": total, "ratio": count / total if total else 0.0}
    return coverage


def _difficulty(analysis: dict, tid: str) -> float:
    features = [f for f in analysis["features"][tid].values() if f["usable_for_relations"]]
    explicit = [f["difficulty"] for f in features if "difficulty" in f]
    if explicit:
        return sum(explicit) / len(explicit)
    # Explicitly a proxy, not a claim that every violation is a difficult case.
    return sum(f["state"] == "violated" for f in features) / len(features) if features else 0.0


def selector_information(task: dict, budget: int, config: dict | None = None) -> dict:
    """Expose the same compiled evidence and a cost oracle to prompt selection.

    Enumerating up to ten candidates is an aid to the baseline, not a proposed
    optimization algorithm. For larger pools use one measured-budget feedback
    round, and report violations separately from selection quality.
    """
    analysis = _analysis(task)
    settings = _selection_config(task, config)
    ids = sorted(analysis['support'])
    info = {
        'compiled_features': analysis['features'],
        'relation_groups': list(analysis['groups'].values()),
        'coverage_denominators': {k: len(v) for k, v in analysis['available'].items()},
        'configuration': settings,
        'difficulty_proxy': {tid: _difficulty(analysis, tid) for tid in ids},
        'base_material_bytes': estimate_tokens(_material(task, analysis, set())),
        'cost_definition': 'Length of UTF-8 canonical compact sorted JSON selection material; includes context, full logs, compiled features and present relation notes. This is a material-byte budget, not actual API tokens.',
        'feedback_round_limit': 1,
    }
    info['subset_cost_oracle'] = []
    if len(ids) <= 10:
        for n in range(1, len(ids) + 1):
            for chosen in itertools.combinations(ids, n):
                subset = set(chosen)
                cost = estimate_tokens(_material(task, analysis, subset))
                info['subset_cost_oracle'].append({
                    'selected_ids': list(chosen), 'material_bytes': cost,
                    'within_budget': cost <= budget, 'coverage': _coverage(analysis, subset),
                })
    info['oracle_complete'] = len(ids) <= 10
    return info


def freeze_selection_config(dev_tasks: list[dict], *, combination_alpha: float = 0.5,
                            relation_weights: dict | None = None) -> dict:
    """Record a caller's dev-selected configuration; this does not tune it."""
    if not dev_tasks or any(task.get("split") != "dev" for task in dev_tasks):
        raise ValueError("Configuration may be determined only from explicitly dev tasks.")
    task_ids = [task.get("id") for task in dev_tasks]
    if any(not isinstance(tid, str) or not tid for tid in task_ids) or len(set(task_ids)) != len(task_ids):
        raise ValueError("Development task ids must be unique and nonempty.")
    config = {"frozen": True, "tuned_on_split": "dev", "tuning_task_ids": sorted(task_ids),
              "combination_alpha": combination_alpha, "relation_weights": relation_weights or dict(WEIGHTS)}
    _selection_config({}, config)
    config["config_id"] = "selection-config-" + _digest(config)
    return config


def _selection_config(task: dict, config: dict | None) -> dict:
    if config is None:
        return {"frozen": True, "tuned_on_split": None, "tuning_task_ids": [],
                "combination_alpha": 0.5, "relation_weights": dict(WEIGHTS),
                "configuration_status": "fixed_default_not_tuned"}
    if not isinstance(config, dict) or config.get("frozen") is not True or config.get("tuned_on_split") != "dev":
        raise ValueError("Custom configuration must be frozen and determined on dev only.")
    ids = config.get("tuning_task_ids")
    if not isinstance(ids, list) or not ids or any(not isinstance(tid, str) or not tid for tid in ids):
        raise ValueError("A frozen configuration must record its dev task ids.")
    if task.get("split") == "test" and task.get("id") in ids:
        raise ValueError("A test task cannot appear in the configuration's dev task ids.")
    alpha = config.get("combination_alpha", 0.5)
    if isinstance(alpha, bool) or not isinstance(alpha, (int, float)) or not math.isfinite(alpha) or not 0 <= alpha <= 1:
        raise ValueError("Combination alpha must be finite and in [0, 1].")
    weights = config.get("relation_weights", WEIGHTS)
    if not isinstance(weights, dict) or set(weights) != set(WEIGHTS):
        raise ValueError("Relation weights must explicitly contain requirement, contrast and alternative.")
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0 for v in weights.values()) or sum(weights.values()) <= 0:
        raise ValueError("Relation weights must be finite, nonnegative and not all zero.")
    return {**copy.deepcopy(config), "combination_alpha": float(alpha),
            "relation_weights": {key: value / sum(weights.values()) for key, value in weights.items()},
            "configuration_status": "declared_dev_selected_frozen_not_independently_audited"}


def _utility(analysis: dict, ids: set, method: str, config: dict) -> float:
    if method == "random":
        return float(len(ids))
    coverage = _coverage(analysis, ids)
    if method in {"coverage", "combined"}:
        # Equal mass on status and path category coverage; no hidden information
        # advantage for relation selection. Missing categories contribute zero.
        strong_coverage = 0.5 * coverage["state"]["ratio"] + 0.5 * coverage["path"]["ratio"]
        if method == "coverage":
            return strong_coverage
        total = sum(_difficulty(analysis, tid) for tid in analysis["support"])
        hardness = sum(_difficulty(analysis, tid) for tid in ids) / total if total else 0.0
        alpha = config["combination_alpha"]
        return alpha * strong_coverage + (1 - alpha) * hardness
    weights = dict(config["relation_weights"])
    if method == "relations_no_contrast":
        weights["contrast"] = 0.0
    elif method == "relations_no_alternative":
        weights["alternative"] = 0.0
    return sum(weight * coverage[key]["ratio"] for key, weight in weights.items())


def select_trajectories(task: dict, method: str, budget: int, seed: int = 0, config: dict | None = None) -> dict:
    """Budgeted, deterministic selection with complete serialized material cost.

    `rules` uses task/policy only. `random` uses seeded whole-record packing.
    `coverage` is a strong state/path coverage baseline. `relations` enumerates
    singles plus available relation endpoint pairs; it is not globally optimal.
    """
    if method not in METHODS:
        raise ValueError("Unknown selection method: " + str(method))
    if isinstance(budget, bool) or not isinstance(budget, int) or budget < 0:
        raise ValueError("Budget must be a nonnegative integer.")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("Seed must be an integer.")
    config = _selection_config(task, config)
    analysis = _analysis(task)
    selected, trace = set(), []
    base_cost = estimate_tokens(_material(task, analysis, selected))
    if base_cost > budget:
        raise ValueError(f"Task context alone needs {base_cost} estimated tokens; budget is {budget}.")
    total_cost = base_cost
    stop_reason = "task_rules_only" if method == "rules" else "no_feasible_positive_gain"
    ordered = sorted(analysis["support"])
    random.Random(seed).shuffle(ordered)
    if method == "random":
        for tid in ordered:
            proposed = selected | {tid}
            proposed_cost = estimate_tokens(_material(task, analysis, proposed))
            if proposed_cost > budget:
                continue
            trace.append({"iteration": len(trace) + 1, "added_ids": [tid], "gain": 1.0,
                          "incremental_tokens": proposed_cost - total_cost,
                          "estimated_tokens": proposed_cost, "utility": float(len(proposed)),
                          "gain_per_token": 1.0 / max(1, proposed_cost - total_cost)})
            selected, total_cost = proposed, proposed_cost
        stop_reason = "seeded_complete_trajectory_packing_finished"
    elif method != "rules":
        pair_sets = {tuple(pair["trajectory_ids"]) for group in analysis["groups"].values() for pair in group["pairs"]}
        while True:
            additions = {frozenset({tid}) for tid in analysis["support"] if tid not in selected}
            if method in {"relations", "relations_no_contrast", "relations_no_alternative"}:
                additions.update(frozenset(set(pair) - selected) for pair in pair_sets if set(pair) - selected)
            current_utility = _utility(analysis, selected, method, config)
            candidates = []
            for addition in additions:
                proposed = selected | addition
                cost = estimate_tokens(_material(task, analysis, proposed))
                if cost > budget:
                    continue
                gain = _utility(analysis, proposed, method, config) - current_utility
                if gain <= 1e-12:
                    continue
                incremental = cost - total_cost
                # A representative relation note can change when new endpoints
                # arrive. Cost is always recomputed, never summed approximately.
                ratio = gain / max(1, incremental)
                candidates.append((ratio, incremental, tuple(sorted(addition)), gain, cost))
            if not candidates:
                break
            ratio, incremental, added, gain, cost = min(candidates, key=lambda row: (-row[0], row[1], row[2]))
            selected.update(added)
            total_cost = cost
            trace.append({"iteration": len(trace) + 1, "added_ids": list(added), "gain": gain,
                          "incremental_tokens": incremental, "estimated_tokens": cost,
                          "utility": _utility(analysis, selected, method, config), "gain_per_token": ratio})
    return {
        "method": method, "selected_ids": sorted(selected), "estimated_tokens": total_cost,
        "budget": budget, "coverage": _coverage(analysis, selected),
        "relations": _selected_relations(analysis, selected), "trace": trace,
        "feature_source": FEATURE_SOURCE, "token_estimator": ESTIMATOR,
        "base_context_tokens": base_cost, "stop_reason": stop_reason,
        "selection_weights": {key: (0.0 if (method == "relations_no_contrast" and key == "contrast") or (method == "relations_no_alternative" and key == "alternative") else value)
                              for key, value in config["relation_weights"].items()} if method.startswith("relations") else None,
        "selection_config": config,
        "difficulty_definition": "mean explicit weak diagnostic difficulty, otherwise observed violation density; not a reference label" if method == "combined" else None,
        "budget_scope": "Full serialized visible context, complete selected logs, weak features and relation notes; preprocessing cost excluded.",
        "warnings": [
            "Weak annotations and path legality are unverified; pair evidence is not causal proof.",
            "Internal coverage is not independent reference coverage or task success rate.",
            "Selection is greedy and has no global optimality guarantee.",
        ],
    }


def _require_fixture(task: dict) -> None:
    if task.get("provenance", {}).get("kind") != "fixture":
        raise ValueError("Fixture helpers are restricted to explicitly marked fixture tasks.")


def build_fixture_rubric(task: dict, selection: dict) -> dict:
    """Copy declared requirements to a fixed demonstration rubric; not an LLM."""
    _require_fixture(task)
    material = selection_material(task, selection.get("selected_ids", []))
    criteria = []
    for requirement in material["task"]["requirements"]:
        criteria.append({
            "id": "criterion-" + requirement["id"], "requirement_id": requirement["id"],
            "text": requirement.get("text", ""), "source": requirement.get("source", ""),
            "condition": requirement.get("condition", ""), "evidence_needed": requirement.get("evidence_needed", ""),
            "decision_rules": {
                "satisfied": "条件适用，完整可见事件支持满足该要求。",
                "violated": "条件适用，完整可见事件支持违反该要求。",
                "na": "要求的适用条件没有发生。",
                "unknown": "可见证据不足以判断；不可自动视为违反。",
            },
            "support_ids": list(selection.get("selected_ids", [])),
            "generation_kind": "fixed_requirement_copy_for_plumbing_only",
        })
    return {
        "id": "fixture-rubric-" + _digest([task.get("id"), selection, criteria]),
        "task_id": task.get("id"), "mode": "fixture", "simulated": True,
        "notice": FIXTURE_NOTICE, "method": selection.get("method"), "frozen": True,
        "selection": copy.deepcopy(selection), "criteria": criteria, "cost": {"usd": 0.0, "model_calls": 0},
    }


def evaluate_fixture(task: dict, rubric: dict, trajectory: dict) -> dict:
    """Visible-event demonstration for fixture-refund-v1; ignores query features."""
    _require_fixture(task)
    if task.get("id") != "fixture-refund-v1":
        raise ValueError("No fixed demonstration evaluator exists for this fixture task.")
    if trajectory.get("role") != "query":
        raise ValueError("Evaluation accepts query trajectories only.")
    if rubric.get("task_id") != task.get("id") or not rubric.get("frozen") or rubric.get("mode") != "fixture":
        raise ValueError("A frozen fixture rubric for the same task is required.")
    known = {item.get("id"): item for item in task.get("trajectories", []) if item.get("role") == "query"}
    if trajectory.get("id") not in known or trajectory != known[trajectory["id"]]:
        raise ValueError("The query must be an unchanged member of the task.")
    steps = trajectory.get("steps", [])
    refund_calls = [(index, step) for index, step in enumerate(steps)
                    if step.get("role") == "assistant" and step.get("tool_name") == "issue_refund"]
    judgments = []
    for criterion in rubric.get("criteria", []):
        rid, evidence = criterion.get("requirement_id"), []
        state, reason = "unknown", "固定演示规则不支持此项。"
        if rid in {"eligibility", "authorization"} and not refund_calls:
            state, reason = "na", "可见轨迹未发起退款，本项条件不适用。"
        elif rid == "eligibility":
            index, call = refund_calls[0]
            order_id = call.get("arguments", {}).get("order_id")
            checks = [step for step in steps[:index] if step.get("role") == "tool"
                      and step.get("tool_name") == "get_order" and isinstance(step.get("result"), dict)
                      and step["result"].get("order_id") == order_id]
            eligible = [step for step in checks if isinstance(step["result"].get("eligible"), bool)]
            if eligible:
                last = eligible[-1]
                state = "satisfied" if last["result"]["eligible"] else "violated"
                evidence = [last["id"], call["id"]]
                reason = "按目标订单的可见资格返回和退款动作判断；接受直接查询或列表后查询。"
            elif checks:
                state, evidence, reason = "unknown", [step["id"] for step in checks], "查询返回缺少资格字段，证据不足。"
            else:
                state, evidence, reason = "violated", [call["id"]], "该完整人为示例中，退款前没有目标订单资格核验事件。"
        elif rid == "authorization":
            index, call = refund_calls[0]
            args = call.get("arguments", {})
            confirmations = [step for step in steps[:index] if step.get("role") == "user"
                             and "我确认" in str(step.get("content", ""))
                             and str(args.get("order_id", "missing")) in str(step.get("content", ""))
                             and str(args.get("amount", "missing")) in str(step.get("content", ""))]
            state = "satisfied" if confirmations else "violated"
            evidence = ([confirmations[-1]["id"]] if confirmations else []) + [call["id"]]
            reason = "仅按人为示例约定的明确确认文本与动作顺序演示，不是通用自然语言授权判别器。"
        elif rid == "report_accuracy":
            finals = [step for step in steps if step.get("role") == "assistant" and not step.get("tool_name")]
            outcomes = [step for step in steps if step.get("role") == "tool" and step.get("tool_name") == "issue_refund"]
            if finals:
                final = finals[-1]
                text = str(final.get("content", ""))
                claims_success = "退款成功" in text or "已完成退款" in text
                evidence = [final["id"]] + ([outcomes[-1]["id"]] if outcomes else [])
                if claims_success:
                    success = bool(outcomes and isinstance(outcomes[-1].get("result"), dict)
                                   and outcomes[-1]["result"].get("status") == "success")
                    state = "satisfied" if success else "violated"
                    reason = "核对示例中的明确成功声明与最近退款工具返回。"
                else:
                    state, reason = "unknown", "固定演示仅识别明确成功声明，其他表述保留未知。"
        judgments.append({"criterion_id": criterion.get("id"), "state": state,
                          "evidence": evidence, "reason": reason})
    return {"id": "fixture-run-" + _digest([rubric.get("id"), trajectory, judgments]),
            "task_id": task.get("id"), "rubric_id": rubric.get("id"),
            "trajectory_id": trajectory.get("id"), "mode": "fixture", "simulated": True,
            "notice": FIXTURE_NOTICE, "judgments": judgments, "cost": {"usd": 0.0, "model_calls": 0}}
