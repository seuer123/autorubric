#!/usr/bin/env python3
"""Prepare blinded human-reference work, without deriving any reference labels.

This offline script is deliberately separate from the application and model
client. It writes only beneath var/reference_packets by default. Source IDs are
retained in organizer-only manifests; reviewer materials use opaque aliases.
"""

from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random
import sys
import uuid


PROJECT = Path(__file__).resolve().parents[1]
OUTPUT_ROOT = PROJECT / "var" / "reference_packets"
STATES = {"satisfied", "violated", "na", "unknown"}
VISIBLE_STEP_FIELDS = ("role", "content", "tool_name", "arguments", "result")
CONTEXT_FIELDS = ("goal", "policy", "tools")
INSTRUCTIONS = [
    "材料由程序整理；程序未提供人工参考要求、标签或语义映射。",
    "独立参考要求只根据任务规则和工具说明确定，不读取模型弱标注或生成准则。",
    "state=null 表示尚未标注，不是 unknown。unknown 只能由人工基于证据不足主动判断。",
    "满足/违反必须引用本条 Query 的事件编号；不适用与证据不足也需要人工写明理由。",
    "提交前检查可见文本中是否仍有模型自述或身份线索；文风匿名不代表绝对身份盲法。",
]


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("无法读取有效 JSON 文件：" + str(Path(path).name)) from exc


def safe_path(path, output_root=OUTPUT_ROOT):
    root = Path(output_root).resolve()
    resolved = Path(path).resolve()
    if not resolved.is_relative_to(root) or resolved == root:
        raise ValueError("输出必须位于 var/reference_packets 的独立子目录中，不能写入 data 或模型输入目录。")
    return resolved


def write_new(path, value, output_root=OUTPUT_ROOT):
    path = safe_path(path, output_root)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
        path.chmod(0o600)
    except FileExistsError as exc:
        raise ValueError("输出已存在，不能覆盖已发放或冻结的标注材料：" + path.name) from exc
    return path


def draft_provenance(kind):
    return {"kind": kind + "_draft", "independent": None, "annotator_ids": [], "completed_at": None,
            "status": "awaiting_actual_human_work"}


def require_human(value, kind):
    if (not isinstance(value, dict) or value.get("kind") != kind or value.get("independent") is not True
            or not isinstance(value.get("annotator_ids"), list) or not value["annotator_ids"]
            or any(not isinstance(item, str) or not item.strip() for item in value["annotator_ids"])
            or not isinstance(value.get("completed_at"), str) or not value["completed_at"].strip()):
        raise ValueError("需要实际完成后的独立人工声明、匿名标注者编号和完成时间；程序不会代填。")
    return copy.deepcopy(value)


def visible_tool(tool):
    if not isinstance(tool, dict):
        raise ValueError("工具说明必须使用规范化对象。")
    allowed = ("type", "name", "description", "parameters", "returns", "strict")
    result = {key: copy.deepcopy(tool[key]) for key in allowed if key in tool}
    if "function" in tool:
        if not isinstance(tool["function"], dict):
            raise ValueError("工具 function 字段必须是对象。")
        result["function"] = {key: copy.deepcopy(tool["function"][key])
                              for key in allowed if key in tool["function"]}
    return result


def _identity_check(value, model_names):
    # Preserve complete visible messages. If an explicit known model name is in
    # the content, fail rather than silently deleting evidence to claim blindness.
    text = canonical(value).casefold()
    if any(len(name.strip()) >= 4 and name.casefold() in text for name in model_names if isinstance(name, str)):
        raise ValueError("可见规则或日志含来源模型名称，无法在保留全文的同时直接宣称身份盲审。请人工检查并建立有记录的新数据版本。")


def create_packet(dataset, packet_dir, *, seed=0, task_ids=None, output_root=OUTPUT_ROOT):
    packet_dir = safe_path(packet_dir, output_root)
    if packet_dir.exists():
        raise ValueError("标注包目录已存在；请使用新的版本目录。")
    if not isinstance(dataset, dict) or dataset.get("schema_version") != 1 or not isinstance(dataset.get("tasks"), list):
        raise ValueError("输入需要 schema_version=1 的 normalized tasks 数据集。")
    wanted = set(task_ids or [])
    tasks = [task for task in dataset["tasks"] if not wanted or task.get("id") in wanted]
    if wanted and wanted != {task.get("id") for task in tasks}:
        raise ValueError("请求的任务编号未全部出现在数据集中。")
    if not tasks:
        raise ValueError("没有待标注任务。")
    packet_id = "reference-" + uuid.uuid4().hex[:16]
    rng = random.Random(seed)
    reviewer_tasks, materials, task_maps = [], [], []
    seen_tasks = set()
    for index, task in enumerate(tasks, 1):
        task_id = task.get("id")
        if not isinstance(task_id, str) or not task_id or task_id in seen_tasks:
            raise ValueError("任务编号必须非空且不重复。")
        seen_tasks.add(task_id)
        provenance = task.get("provenance", dataset.get("provenance", {}))
        if not isinstance(provenance, dict) or provenance.get("kind") != "public":
            raise ValueError("独立研究标注包只接受明确标记为 public 的数据，不接受 fixture 或未核验导入。")
        if task.get("split") not in {"dev", "test"}:
            raise ValueError("公共研究任务必须显式划分为 dev 或 test。")
        if not isinstance(task.get("goal"), str) or not isinstance(task.get("policy"), str) or not task["policy"].strip():
            raise ValueError("任务必须有可见目标与非空政策。")
        if not isinstance(task.get("tools"), list):
            raise ValueError("任务工具说明必须是列表。")
        task_alias = f"T{index:03d}"
        context = {"task_alias": task_alias, "goal": task["goal"], "policy": task["policy"],
                   "tools": [visible_tool(tool) for tool in task["tools"]]}
        queries = [trajectory for trajectory in task.get("trajectories", []) if trajectory.get("role") == "query"]
        if not queries:
            raise ValueError("每个标注任务至少需要一条独立 Query。")
        rng.shuffle(queries)
        query_views, query_maps, seen_queries = [], [], set()
        for query_index, query in enumerate(queries, 1):
            query_id = query.get("id")
            if not isinstance(query_id, str) or not query_id or query_id in seen_queries:
                raise ValueError("同一任务的 Query 编号必须非空且唯一。")
            seen_queries.add(query_id)
            query_alias = f"Q{query_index:03d}"
            steps, step_map, seen_steps = [], {}, set()
            if not isinstance(query.get("steps"), list) or not query["steps"]:
                raise ValueError("Query 必须包含完整可见日志。")
            for step_index, step in enumerate(query["steps"], 1):
                original_id = step.get("id") if isinstance(step, dict) else None
                if not isinstance(original_id, str) or not original_id or original_id in seen_steps:
                    raise ValueError("Query 事件编号必须非空且唯一。")
                seen_steps.add(original_id)
                event_alias = f"E{step_index:04d}"
                event = {"id": event_alias, **{key: copy.deepcopy(step[key]) for key in VISIBLE_STEP_FIELDS if key in step}}
                if event.get("role") not in {"user", "assistant", "tool", "system", "environment"}:
                    raise ValueError("Query 事件需要规范角色。")
                steps.append(event)
                step_map[event_alias] = original_id
            query_views.append({"query_alias": query_alias, "steps": steps})
            query_maps.append({"query_alias": query_alias, "trajectory_id": query_id, "events": step_map})
        material = {**context, "queries": query_views}
        _identity_check(material, [query.get("model") for query in queries])
        reviewer_tasks.append({**context, "requirements": []})
        materials.append(material)
        task_maps.append({"task_alias": task_alias, "task_id": task_id, "split": task["split"],
                          "queries": query_maps, "visible_material_digest": digest(material)})
    manifest = {"schema_version": 1, "packet_id": packet_id, "packet_kind": "organizer_manifest",
                "created_at": datetime.now(timezone.utc).isoformat(), "source_digest": digest(dataset),
                "blind_order_seed": seed, "tasks": task_maps,
                "restriction": "Organizer only. Do not give to annotators or import into the application."}
    packet = {"schema_version": 1, "packet_id": packet_id, "packet_kind": "requirements_authoring_draft",
              "provenance": draft_provenance("human_reference"), "instructions": INSTRUCTIONS,
              "tasks": reviewer_tasks}
    write_new(packet_dir / "organizer" / "manifest.json", manifest, output_root)
    write_new(packet_dir / "organizer" / "blind_material.json", {"packet_id": packet_id, "tasks": materials}, output_root)
    write_new(packet_dir / "reviewer" / "requirements.json", packet, output_root)
    return {"packet_id": packet_id, "requirements_file": str(packet_dir / "reviewer" / "requirements.json"),
            "task_count": len(tasks), "query_count": sum(len(item["queries"]) for item in task_maps)}


def load_packet(packet_dir, output_root=OUTPUT_ROOT):
    packet_dir = safe_path(packet_dir, output_root)
    manifest = read_json(packet_dir / "organizer" / "manifest.json")
    material = read_json(packet_dir / "organizer" / "blind_material.json")
    if manifest.get("packet_kind") != "organizer_manifest" or manifest.get("packet_id") != material.get("packet_id"):
        raise ValueError("标注包标识不一致。")
    index = {task["task_alias"]: task for task in material["tasks"]}
    if set(index) != {task["task_alias"] for task in manifest["tasks"]}:
        raise ValueError("标注包任务范围不一致。")
    if any(digest(index[task["task_alias"]]) != task["visible_material_digest"] for task in manifest["tasks"]):
        raise ValueError("冻结的可见日志已变化，请建立新标注包。")
    return packet_dir, manifest, material


def validate_requirements(authored, manifest, material):
    if authored.get("packet_id") != manifest["packet_id"]:
        raise ValueError("参考要求不属于当前标注包。")
    provenance = require_human(authored.get("provenance"), "human_reference")
    original = {task["task_alias"]: task for task in material["tasks"]}
    output, seen = [], set()
    for task in authored.get("tasks", []):
        alias = task.get("task_alias")
        if alias not in original or alias in seen:
            raise ValueError("参考要求任务范围缺失、重复或不匹配。")
        seen.add(alias)
        requirements = task.get("requirements")
        if not isinstance(requirements, list) or not requirements:
            raise ValueError("必须由人工为每个任务确定至少一项独立参考要求。")
        source_text = original[alias]["goal"] + "\n" + original[alias]["policy"] + "\n" + json.dumps(original[alias]["tools"], ensure_ascii=False)
        rows, ids = [], set()
        for item in requirements:
            fields = ("reference_id", "text", "source", "condition", "evidence_needed")
            if not isinstance(item, dict) or any(not isinstance(item.get(key), str) or not item[key].strip() for key in fields):
                raise ValueError("人工参考项需要 reference_id、text、source、condition、evidence_needed。")
            if item["reference_id"] in ids or item["source"] not in source_text:
                raise ValueError("参考要求编号重复或规范引文无法在可见任务上下文定位。")
            ids.add(item["reference_id"])
            rows.append({key: item[key] for key in fields})
        output.append({"task_alias": alias, "requirements": rows})
    if seen != set(original):
        raise ValueError("人工参考要求必须覆盖已声明的全部任务。")
    return {"packet_id": manifest["packet_id"], "provenance": provenance, "tasks": output}


def make_labels(packet_dir, authored, output_path, *, output_root=OUTPUT_ROOT):
    packet_dir, manifest, material = load_packet(packet_dir, output_root)
    requirements = validate_requirements(authored, manifest, material)
    frozen_path = packet_dir / "organizer" / "frozen_requirements.json"
    if frozen_path.exists():
        if read_json(frozen_path) != requirements:
            raise ValueError("参考要求已冻结且发生变化；不能用新要求覆盖已标注分母，请建立新包。")
    else:
        write_new(frozen_path, requirements, output_root)
    reference_by_task = {task["task_alias"]: task["requirements"] for task in requirements["tasks"]}
    tasks, items = [], []
    for task in material["tasks"]:
        alias = task["task_alias"]
        tasks.append({**copy.deepcopy(task), "requirements": copy.deepcopy(reference_by_task[alias])})
        for query in task["queries"]:
            for requirement in reference_by_task[alias]:
                items.append({"task_alias": alias, "query_alias": query["query_alias"], "reference_id": requirement["reference_id"],
                              "state": None, "evidence": [], "reason": "", "label_source": None})
    result = {"schema_version": 1, "packet_id": manifest["packet_id"], "packet_kind": "query_labeling_draft",
              "requirements_digest": digest(requirements), "requirements_provenance": requirements["provenance"],
              "provenance": draft_provenance("human_reference"), "instructions": INSTRUCTIONS,
              "tasks": tasks, "items": items}
    write_new(output_path, result, output_root)
    return {"output": str(Path(output_path)), "items": len(items), "status": "blank_human_labels_required"}


def validate_labels(labels, manifest, material, requirements):
    if labels.get("packet_id") != manifest["packet_id"] or labels.get("requirements_digest") != digest(requirements):
        raise ValueError("标签包与冻结参考要求或数据版本不一致。")
    provenance = require_human(labels.get("provenance"), "human_reference")
    references = {task["task_alias"]: {req["reference_id"] for req in task["requirements"]} for task in requirements["tasks"]}
    query_steps = {(task["task_alias"], query["query_alias"]): {step["id"] for step in query["steps"]}
                   for task in material["tasks"] for query in task["queries"]}
    expected = {(task, query, rid) for task, query in query_steps for rid in references[task]}
    seen, items = set(), []
    for item in labels.get("items", []):
        key = (item.get("task_alias"), item.get("query_alias"), item.get("reference_id"))
        if key not in expected or key in seen:
            raise ValueError("标签格重复或超出预先冻结的任务 × Query × 要求范围。")
        seen.add(key)
        if item.get("state") not in STATES:
            raise ValueError("所有 state 必须由人工显式填写四态标签；null、空值或缺项不能替代 unknown。")
        if item.get("label_source") != "human":
            raise ValueError("标签必须声明实际来源为 human，不能使用模型或规则生成标签。")
        evidence = item.get("evidence")
        if (not isinstance(evidence, list) or any(not isinstance(event, str) or event not in query_steps[key[:2]] for event in evidence)
                or len(set(evidence)) != len(evidence)):
            raise ValueError("标签证据必须是本 Query 中不重复的匿名事件编号。")
        if item["state"] in {"satisfied", "violated"} and not evidence:
            raise ValueError("满足或违反标签必须引用可见证据。")
        if not isinstance(item.get("reason"), str) or not item["reason"].strip():
            raise ValueError("每个人工标签都需要理由，包括不适用和证据不足。")
        items.append({key: copy.deepcopy(item[key]) for key in ("task_alias", "query_alias", "reference_id", "state", "evidence", "reason", "label_source")})
    if seen != expected:
        raise ValueError("固定参考分母中存在缺标，不能删除未完成的格。")
    return {"provenance": provenance, "items": items}


def normalize_rubrics(value):
    rubrics = value.get("rubrics") if isinstance(value, dict) else value
    if not isinstance(rubrics, list) or not rubrics:
        raise ValueError("映射输入需要非空 rubrics 列表，或含 rubrics 的实验导出对象。")
    return rubrics


def make_mapping(packet_dir, labels, rubrics_input, output_path, *, seed=0, output_root=OUTPUT_ROOT):
    packet_dir, manifest, material = load_packet(packet_dir, output_root)
    requirements = read_json(packet_dir / "organizer" / "frozen_requirements.json")
    completed = validate_labels(labels, manifest, material, requirements)
    rubrics = copy.deepcopy(normalize_rubrics(rubrics_input))
    random.Random(seed).shuffle(rubrics)
    task_aliases = {task["task_id"]: task["task_alias"] for task in manifest["tasks"]}
    views, maps, items, seen = [], [], [], set()
    for index, rubric in enumerate(rubrics, 1):
        if rubric.get("task_id") not in task_aliases:
            continue
        if rubric.get("mode") != "live" or rubric.get("simulated") or rubric.get("frozen") is not True:
            raise ValueError("映射仅接受已冻结的真实 live 准则，不能将人工示例作为研究结果。")
        rid = rubric.get("id")
        if not isinstance(rid, str) or not rid or rid in seen:
            raise ValueError("准则编号必须非空且唯一。")
        seen.add(rid)
        alias, task_alias = f"B{index:03d}", task_aliases[rubric["task_id"]]
        criteria, criterion_map, seen_criteria = [], {}, set()
        if not isinstance(rubric.get("criteria"), list) or not rubric["criteria"]:
            raise ValueError("映射准则需要非空条目列表。")
        for criterion_index, criterion in enumerate(rubric["criteria"], 1):
            cid = criterion.get("id")
            if not isinstance(cid, str) or not cid or cid in seen_criteria:
                raise ValueError("准则条目编号必须非空且唯一。")
            seen_criteria.add(cid)
            ca = f"C{criterion_index:03d}"
            fields = ("text", "source", "condition", "evidence_needed", "decision_rules")
            view = {"criterion_alias": ca, **{key: copy.deepcopy(criterion[key]) for key in fields if key in criterion}}
            if not isinstance(view.get("text"), str) or not view["text"].strip():
                raise ValueError("准则条目需要可读文本。")
            criteria.append(view)
            criterion_map[ca] = cid
            items.append({"task_alias": task_alias, "rubric_alias": alias, "criterion_alias": ca,
                          "decision": None, "reference_id": None, "reason": ""})
        _identity_check(criteria, [rubric.get("model")])
        views.append({"task_alias": task_alias, "rubric_alias": alias, "criteria": criteria})
        maps.append({"task_alias": task_alias, "task_id": rubric["task_id"], "rubric_alias": alias,
                     "rubric_id": rid, "criteria": criterion_map, "rubric_digest": digest(rubric)})
    if not views:
        raise ValueError("当前标注任务范围没有可映射的准则。")
    mapping_id = "mapping-" + uuid.uuid4().hex[:16]
    organizer = {"packet_id": manifest["packet_id"], "mapping_id": mapping_id,
                 "requirements_digest": digest(requirements), "labels_digest": digest(completed), "rubrics": maps}
    result = {"schema_version": 1, "packet_id": manifest["packet_id"], "mapping_id": mapping_id,
              "packet_kind": "criterion_mapping_draft", "requirements_digest": digest(requirements),
              "provenance": draft_provenance("human_reviewed"),
              "instructions": ["先冻结独立参考要求与标签，再由映射审阅者查看此包。", "模型、方法、来源编号与评分结论已移除。",
                               "逐条填写 decision=mapped 或 unmatched。mapped 必须指定一个独立 reference_id；不自动按名称或编号相似匹配。",
                               "当前指标要求每个 rubric 内一对一。多对一、一对多或无法裁决的含义需另定协议，不能强行凑映射。"],
              "requirements": requirements["tasks"], "rubrics": views, "items": items}
    write_new(packet_dir / "organizer" / (mapping_id + ".json"), organizer, output_root)
    write_new(output_path, result, output_root)
    return {"output": str(Path(output_path)), "mapping_items": len(items), "mapping_id": mapping_id}


def assemble_reference(packet_dir, labels, mapping, output_path, *, output_root=OUTPUT_ROOT):
    packet_dir, manifest, material = load_packet(packet_dir, output_root)
    requirements = read_json(packet_dir / "organizer" / "frozen_requirements.json")
    completed = validate_labels(labels, manifest, material, requirements)
    mapping_provenance = require_human(mapping.get("provenance"), "human_reviewed")
    mapping_id = mapping.get("mapping_id")
    if not isinstance(mapping_id, str) or not mapping_id.startswith("mapping-") or not mapping_id.removeprefix("mapping-").isalnum():
        raise ValueError("映射包编号无效。")
    organizer = read_json(packet_dir / "organizer" / (mapping_id + ".json"))
    if (mapping.get("packet_id") != manifest["packet_id"] or organizer.get("packet_id") != manifest["packet_id"]
            or mapping.get("requirements_digest") != digest(requirements) or organizer.get("labels_digest") != digest(completed)):
        raise ValueError("映射包、冻结要求或已完成人工标签的版本不一致。")
    task_map = {task["task_alias"]: task for task in manifest["tasks"]}
    refs = {task["task_alias"]: {req["reference_id"] for req in task["requirements"]} for task in requirements["tasks"]}
    rubric_map = {rubric["rubric_alias"]: rubric for rubric in organizer["rubrics"]}
    expected = {(rubric["task_alias"], rubric["rubric_alias"], cid) for rubric in organizer["rubrics"] for cid in rubric["criteria"]}
    seen, inverse, mappings, unmatched = set(), set(), [], []
    for item in mapping.get("items", []):
        key = (item.get("task_alias"), item.get("rubric_alias"), item.get("criterion_alias"))
        if key not in expected or key in seen:
            raise ValueError("映射条目重复或超出声明准则范围。")
        seen.add(key)
        if item.get("decision") not in {"mapped", "unmatched"} or not isinstance(item.get("reason"), str) or not item["reason"].strip():
            raise ValueError("所有准则条目需要人工明确映射/未匹配决策及理由；不能留下待定项。")
        rubric = rubric_map[key[1]]
        record = {"task_id": rubric["task_id"], "rubric_id": rubric["rubric_id"], "criterion_id": rubric["criteria"][key[2]],
                  "reason": item["reason"]}
        if item["decision"] == "unmatched":
            if item.get("reference_id") is not None:
                raise ValueError("未匹配条目的 reference_id 必须为 null。")
            unmatched.append(record)
            continue
        reference_id = item.get("reference_id")
        if reference_id not in refs[key[0]] or (key[1], reference_id) in inverse:
            raise ValueError("人工映射必须指向当前任务独立参考项，且在同一准则内保持一对一。")
        inverse.add((key[1], reference_id))
        mappings.append({**record, "reference_id": reference_id})
    if seen != expected:
        raise ValueError("映射尚未覆盖全部生成准则条目，不能省略难以判断的项。")
    converted_requirements = []
    for task in requirements["tasks"]:
        for requirement in task["requirements"]:
            converted_requirements.append({"task_id": task_map[task["task_alias"]]["task_id"], **copy.deepcopy(requirement)})
    queries, lookup = [], {}
    for task_alias, task in task_map.items():
        for query in task["queries"]:
            queries.append({"task_id": task["task_id"], "trajectory_id": query["trajectory_id"]})
            lookup[(task_alias, query["query_alias"])] = (task["task_id"], query)
    items = []
    for item in completed["items"]:
        task_id, query = lookup[(item["task_alias"], item["query_alias"])]
        items.append({"task_id": task_id, "trajectory_id": query["trajectory_id"], "reference_id": item["reference_id"],
                      "state": item["state"], "evidence": [query["events"][event] for event in item["evidence"]],
                      "reason": item["reason"], "label_source": "human"})
    result = {"schema_version": 1, "provenance": completed["provenance"], "mapping_provenance": mapping_provenance,
              "requirements_provenance": requirements["provenance"], "requirements": converted_requirements,
              "query_trajectories": queries, "items": items, "criterion_mappings": mappings,
              "annotation_audit": {"packet_id": manifest["packet_id"], "source_digest": manifest["source_digest"],
                                   "requirements_digest": digest(requirements), "labels_digest": digest(completed),
                                   "mapping_id": mapping_id, "unmatched_criteria": unmatched,
                                   "rubric_digests": {r["rubric_id"]: r["rubric_digest"] for r in organizer["rubrics"]},
                                   "independence_verified_by_software": False},
              "restriction": "Reference-only. Never import this file into /api/import or any generation/selection/evaluation prompt."}
    write_new(output_path, result, output_root)
    return {"output": str(Path(output_path)), "reference_items": len(items), "criterion_mappings": len(mappings),
            "unmatched_criteria": len(unmatched), "status": "human_declared_reference_for_metrics_only"}


def main(argv=None):
    parser = argparse.ArgumentParser(description="离线生成独立人工参考标注材料；不调用模型、不自动填写参考答案。")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create", help="先准备独立参考要求编写材料，暂不展示 Query")
    create.add_argument("--dataset", required=True)
    create.add_argument("--packet", required=True)
    create.add_argument("--seed", type=int, default=0)
    create.add_argument("--task-id", action="append")
    labels = commands.add_parser("labels", help="人工要求完成后，生成匿名 Query 与空标签表")
    labels.add_argument("--packet", required=True)
    labels.add_argument("--requirements", required=True)
    labels.add_argument("--out", required=True)
    mapping = commands.add_parser("mapping", help="标签完成后，生成人工准则映射材料")
    mapping.add_argument("--packet", required=True)
    mapping.add_argument("--labels", required=True)
    mapping.add_argument("--rubrics", required=True)
    mapping.add_argument("--out", required=True)
    mapping.add_argument("--seed", type=int, default=0)
    assemble = commands.add_parser("assemble", help="校验实际人工工作并转换到 metrics 参考格式")
    assemble.add_argument("--packet", required=True)
    assemble.add_argument("--labels", required=True)
    assemble.add_argument("--mapping", required=True)
    assemble.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "create":
            result = create_packet(read_json(args.dataset), args.packet, seed=args.seed, task_ids=args.task_id)
        elif args.command == "labels":
            result = make_labels(args.packet, read_json(args.requirements), args.out)
        elif args.command == "mapping":
            result = make_mapping(args.packet, read_json(args.labels), read_json(args.rubrics), args.out, seed=args.seed)
        else:
            result = assemble_reference(args.packet, read_json(args.labels), read_json(args.mapping), args.out)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, TypeError, KeyError, OSError) as exc:
        print("未生成可用人工参考：" + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
