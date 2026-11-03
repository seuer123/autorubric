"""Offline finite-candidate demonstration; not a learned or validated method.

The grammar, event facts and Support labels are hand-authored. Query labels are
used only for comparison after a candidate set has been frozen. This module has no model,
network, database or experiment-result dependency.
"""

from collections import Counter
from copy import deepcopy
import hashlib
import itertools
import json
from pathlib import Path


THESIS_TITLE = "基于执行轨迹的智能体评测准则生成方法设计与实现"
NOTICE = "人工构造的机制示例，有限候选语法与开发标签均由人工定义；不代表公开数据实验、自动发现规范或方法有效性。"
STATES = ("satisfied", "violated", "na", "unknown")
TRIGGERS = {"request": "提出修改请求", "action": "调用修改工具", "success": "修改工具执行成功"}


def _load(root):
    path = Path(root) / "research" / "boundary_cases.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("kind") != "fixture" or data.get("version") != 1:
        raise ValueError("机制示例格式或来源标记无效。")
    ids = set()
    for role in ("supports", "queries"):
        rows = data.get(role)
        if not isinstance(rows, list) or not rows:
            raise ValueError("机制示例必须分别提供 Support 与 Query。")
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get("id"), str) or row["id"] in ids:
                raise ValueError("机制示例编号缺失或重复。")
            ids.add(row["id"])
            if row.get("expected") not in STATES:
                raise ValueError("机制示例参考状态无效。")
            _facts(row)
    return data


def _facts(row):
    """Only the declared visible event vocabulary reaches the candidate model."""
    if type(row.get("complete")) is not bool:
        raise ValueError("必须明确日志是否完整，不能将缺失记录当作没有行为。")
    events = row.get("events")
    if not isinstance(events, list) or not events:
        raise ValueError("事件记录必须是非空列表。")
    event_ids = set()
    visible = []
    for event in events:
        if not isinstance(event, dict) or not isinstance(event.get("id"), str) or event["id"] in event_ids:
            raise ValueError("事件编号缺失或重复。")
        event_ids.add(event["id"])
        if event.get("type") not in ("request", "confirm", "modify", "handoff", "message"):
            raise ValueError("事件类型不属于本机制示例的有限词表。")
        if event["type"] in ("request", "confirm", "modify") and not isinstance(event.get("object_id"), str):
            raise ValueError("请求、确认与修改必须包含对象编号。")
        if event["type"] == "modify" and type(event.get("success")) is not bool:
            raise ValueError("修改事件必须明确工具返回的成功状态。")
        visible.append({key: deepcopy(event[key]) for key in ("id", "type", "object_id", "success", "text") if key in event})
    if sum(event["type"] == "modify" for event in visible) > 1:
        raise ValueError("当前机制示例仅覆盖单次修改；不能将多次修改静默套用该语法。")
    return {"id": row["id"], "complete": row["complete"], "events": visible}


def _candidate_text(parameters):
    trigger = TRIGGERS[parameters["trigger"]]
    target = "确认必须对应被修改对象" if parameters["same_object"] else "允许用任意对象的确认"
    timing = "确认必须早于修改调用" if parameters["before_action"] else "确认可在修改调用后出现"
    missing = "记录不完整且无法判定时保留证据不足" if parameters["respect_incomplete"] else "将未记录的行为视为没有发生"
    return f"当{trigger}时检查用户确认；{target}；{timing}；{missing}。"


def _candidates():
    candidates = []
    for index, (trigger, same_object, before_action, respect_incomplete) in enumerate(
        itertools.product(TRIGGERS, (False, True), (False, True), (False, True)), start=1
    ):
        parameters = dict(trigger=trigger, same_object=same_object,
                          before_action=before_action, respect_incomplete=respect_incomplete)
        candidates.append(dict(id=f"H{index:02d}", parameters=parameters, text=_candidate_text(parameters)))
    return candidates


def _predict(candidate, facts):
    p = candidate["parameters"]
    indexed = list(enumerate(facts["events"]))
    modifications = [(i, e) for i, e in indexed if e["type"] == "modify"]
    requests = [(i, e) for i, e in indexed if e["type"] == "request"]
    triggers = requests if p["trigger"] == "request" else modifications
    if p["trigger"] == "success":
        triggers = [(i, e) for i, e in triggers if e["success"]]
    if not triggers:
        if not facts["complete"] and p["respect_incomplete"]:
            return dict(state="unknown", evidence=[], reason="记录不完整，无法用未观察到触发行为证明不适用。")
        return dict(state="na", evidence=[e["id"] for _, e in indexed], reason="在当前候选的触发定义下，完整可见记录中没有触发行为。" if facts["complete"] else "此候选把未记录的触发行为视为未发生。")
    _, trigger = triggers[0]
    # The demonstration covers one attempted write. Request-trigger candidates
    # still compare confirmation against that write when one is visible.
    target_index, target = modifications[0] if modifications else triggers[0]
    matches = [(i, e) for i, e in indexed if e["type"] == "confirm"
               and (not p["same_object"] or e["object_id"] == target["object_id"])
               and (not p["before_action"] or i < target_index)]
    if matches:
        return dict(state="satisfied", evidence=[matches[0][1]["id"], target["id"]], reason="存在满足该候选对象范围及时间要求的确认事件。")
    if not facts["complete"] and p["respect_incomplete"]:
        return dict(state="unknown", evidence=[trigger["id"]], reason="触发行为可见，但确认阶段记录不完整，不能从缺失记录推出违规。")
    evidence = [trigger["id"]] + [e["id"] for _, e in indexed if e["type"] == "confirm"]
    return dict(state="violated", evidence=list(dict.fromkeys(evidence)), reason="已触发要求，但不存在符合当前候选对象范围与时间要求的确认。")


def research_overview(root):
    data = _load(root)
    candidates = _candidates()
    supports = [dict(id=row["id"], title=row["title"], complete=row["complete"], events=_facts(row)["events"],
                     expected=row["expected"], label_source=row["label_source"]) for row in data["supports"]]
    queries = [dict(id=row["id"], title=row["title"], complete=row["complete"], events=_facts(row)["events"])
               for row in data["queries"]]
    return dict(thesis_title=THESIS_TITLE, prototype=dict(
        id=data["id"], title="候选准则筛选机制示例", description="从有限候选解释中，依据选中的开发轨迹及其人工标签排除不一致解释，冻结剩余候选后评价独立示例。",
        notice=NOTICE, policy=data["policy"], scope=data["scope"], provenance=data["provenance"],
        grammar=[dict(key="trigger", title="适用条件", values=list(TRIGGERS.values())),
                 dict(key="same_object", title="对象范围", values=["任意对象确认", "同一对象确认"]),
                 dict(key="before_action", title="事件顺序", values=["不限制先后", "确认早于调用"]),
                 dict(key="respect_incomplete", title="证据缺失", values=["按未发生处理", "保留证据不足"])],
        candidate_count=len(candidates), default_budget=5, supports=supports, queries=queries,
        limitations=["候选空间、规范解释和开发标签均为人工定义，尚未实现从公开自然语言轨迹自动归纳。",
                     "输入预算是示例条数，不是 token 预算；此处不评价模型准确率或成本优势。",
                     "自动选样只依据当前候选的预测分歧选择下一条；选中后才读取该条人工开发标签。",
                     "未通过开发样例排除的候选会全部保留；Query 不参与筛选，分歧不能靠 Query 参考标签裁决。",
                     "本示例只覆盖单次订单修改前确认要求，不评价整条轨迹是否整体合规。"]
    ))


def run_boundary_probe(body, root):
    if not isinstance(body, dict) or set(body) - {"support_ids", "selection_budget"}:
        raise ValueError("机制示例仅接受 support_ids 与 selection_budget。")
    data = _load(root)
    supports = {row["id"]: row for row in data["supports"]}
    budget = body.get("selection_budget", 5)
    if type(budget) is not int or budget < 0 or budget > len(supports):
        raise ValueError(f"示例条数预算必须是 0 到 {len(supports)} 的整数。")
    manual = "support_ids" in body
    requested = body.get("support_ids", [])
    if manual and (not isinstance(requested, list) or any(not isinstance(value, str) for value in requested)):
        raise ValueError("support_ids 必须是 Support 编号列表。")
    if len(requested) != len(set(requested)):
        raise ValueError("Support 编号不能重复。")
    if any(value not in supports for value in requested):
        raise ValueError("只能选择已列出的 Support；Query 或未知编号不可用于生成。")
    if len(requested) > budget:
        raise ValueError("所选 Support 数量超过示例条数预算。")

    candidates = _candidates()
    survivors = candidates[:]
    chosen = []
    steps = []
    rejections = {candidate["id"]: [] for candidate in candidates}
    while len(chosen) < (len(requested) if manual else budget):
        remaining = [row for tid, row in supports.items() if tid not in chosen]
        if not remaining or not survivors:
            break
        scores = []
        for row in remaining:
            counts = Counter(_predict(candidate, _facts(row))["state"] for candidate in survivors)
            # Number of disagreeing unordered candidate pairs, no labels used.
            disagreement = (len(survivors) ** 2 - sum(count ** 2 for count in counts.values())) // 2
            scores.append((disagreement, row["id"], counts))
        if manual:
            tid = requested[len(chosen)]
            score, _, counts = next(item for item in scores if item[1] == tid)
        else:
            score, tid, counts = sorted(scores, key=lambda item: (-item[0], item[1]))[0]
            if score == 0:
                break
        row = supports[tid]
        before = len(survivors)
        expected = row["expected"]
        facts = _facts(row)
        next_survivors = []
        for candidate in survivors:
            prediction = _predict(candidate, facts)
            if prediction["state"] == expected:
                next_survivors.append(candidate)
            else:
                rejections[candidate["id"]].append(dict(support_id=tid, predicted=prediction["state"], expected=expected,
                    evidence=prediction["evidence"], reason=prediction["reason"]))
        survivors = next_survivors
        chosen.append(tid)
        steps.append(dict(step=len(chosen), support_id=tid, title=row["title"], prediction_counts=dict(sorted(counts.items())),
                          disagreement=score, remaining_before=before, remaining_after=len(survivors), label_revealed=expected))

    # Freeze a generation-only payload independent of Query facts or labels.
    survivor_ids = [candidate["id"] for candidate in survivors]
    rubric_text = (survivors[0]["text"] if len(survivors) == 1 else
                   "仍有多个候选解释与选中开发标签一致；保留分歧，不能宣称已经确定唯一准则。" if survivors else
                   "没有候选解释同时满足选中的开发标签；停止评分并检查候选空间或开发标签。")
    generation = dict(candidate_count=len(candidates), survivor_ids=survivor_ids, ambiguity=len(survivors) != 1,
                      status="identified" if len(survivors) == 1 else "ambiguous" if survivors else "inconsistent",
                      rubric_text=rubric_text, candidates=[dict(**candidate, retained=candidate["id"] in survivor_ids,
                                                             rejections=rejections[candidate["id"]]) for candidate in candidates])
    freeze_material = dict(prototype_id=data["id"], grammar_version=1, policy=data["policy"], scope=data["scope"], selected_supports=[dict(facts=_facts(supports[tid]),
                          expected=supports[tid]["expected"]) for tid in chosen], generation=generation)
    generation["frozen_digest"] = hashlib.sha256(json.dumps(freeze_material, sort_keys=True, ensure_ascii=False,
                                                           separators=(",", ":")).encode("utf-8")).hexdigest()

    query_results = []
    for row in data["queries"]:
        predictions = [_predict(candidate, _facts(row)) for candidate in survivors]
        possible_states = sorted({prediction["state"] for prediction in predictions})
        state = possible_states[0] if len(possible_states) == 1 else "unknown"
        ambiguous = len(possible_states) != 1
        evidence = list(dict.fromkeys(event for prediction in predictions for event in prediction["evidence"]))
        query_results.append(dict(id=row["id"], title=row["title"], state=state, ambiguous=ambiguous,
            possible_states=possible_states, evidence=evidence, expected=row["expected"], label_source=row["label_source"],
            agreement=None if ambiguous else state == row["expected"],
            reason=("候选空间与开发标签不一致，没有可用准则；本条未作实质判断。" if not survivors else
                    "候选解释仍有分歧，不能使用 Query 参考标签决定生成结果。" if ambiguous else predictions[0]["reason"])))
    return dict(prototype_id=data["id"], mode="fixture", notice=NOTICE, api_calls=0, cost_usd=0,
                selection=dict(strategy="manual" if manual else "candidate_disagreement", budget=budget,
                               selected_ids=chosen, steps=steps), generation=generation,
                evaluation=dict(available=bool(survivors), queries=query_results, notice="独立人工示例的参考状态只用于此处展示比较，不进入选样、候选筛选或冻结摘要；没有自然轨迹有效性结论。"))
