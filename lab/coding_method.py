"""Pure, offline candidate filtering for an auditable coding pilot.

This is a small reproducible baseline mechanism, not a claim of novelty or
efficacy. It reads no files, environment variables, Query data, or network.
The caller must supply only visible sources and declared Support inputs. A
``checked_verified`` flag is a trust boundary: the caller, not a model, must
have produced it with an independent program and retain that program's audit.

Task schema: {task_id, sources: {source_id: text}, groups: [{requirement_id,
candidates: [{id, text, source_spans: [{source_id, quote, start?, end?}],
predictions: {support_id: state}, hard_invalid_reasons: [{rule_id,
checked_verified, constraint_type?, reason?}], constraints: {object_version:
bool, event_order: bool}}]}]}. Other fields are never consumed or frozen.

States are satisfied / violated / na / unknown. Source matching verifies
literal attribution only; it does NOT verify that a quoted norm entails the
candidate. Silver labels can rank candidates but cannot delete them.
"""

from collections.abc import Mapping
from copy import deepcopy
import hashlib
import json
import math
import random


VERSION = "coding-candidate-filter-v1"
STATES = ("satisfied", "violated", "na", "unknown")
ABLATIONS = ("object_version", "event_order")


def freeze_fingerprint(payload):
    """Hash JSON-serializable, finite data without consulting external state."""
    serialized = json.dumps(payload, sort_keys=True, ensure_ascii=False,
                            separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _ids(values, name):
    if not isinstance(values, (list, tuple)):
        raise ValueError(f"{name} 必须为编号列表。")
    if any(not isinstance(value, str) or not value.strip() for value in values):
        raise ValueError(f"{name} 包含空编号或非字符串编号。")
    if len(values) != len(set(values)):
        raise ValueError(f"{name} 不能有重复编号。")
    return list(values)


def _confidence(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("参考置信度必须是 0 到 1 的有限数值。")
    if not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError("参考置信度必须是 0 到 1 的有限数值。")
    return float(value)


def _source_check(spans, sources):
    reasons, checked = [], []
    if not isinstance(spans, list) or not spans:
        return ["来源无效：候选没有非空 source_spans。"], []
    for index, span in enumerate(spans):
        if not isinstance(span, Mapping):
            reasons.append(f"来源无效：第 {index + 1} 个引用不是结构化记录。")
            continue
        source_id, quote = span.get("source_id"), span.get("quote")
        item = {key: deepcopy(span[key]) for key in ("source_id", "quote", "start", "end") if key in span}
        valid = (isinstance(source_id, str) and source_id in sources
                 and isinstance(quote, str) and bool(quote.strip()))
        has_offset = "start" in span or "end" in span
        if valid and has_offset:
            start, end = span.get("start"), span.get("end")
            valid = (type(start) is int and type(end) is int
                     and 0 <= start < end <= len(sources[source_id])
                     and sources[source_id][start:end] == quote)
        elif valid:
            valid = quote in sources[source_id]
        item["exact_match"] = bool(valid)
        checked.append(item)
        if not valid:
            reasons.append(f"来源无效：第 {index + 1} 个引用缺失、偏移不合法或无法逐字匹配可见来源。")
    return reasons, checked


def _hard_records(records, support_ids):
    if not isinstance(records, list):
        raise ValueError("hard_invalid_reasons 必须为列表。")
    normalized = []
    for row in records:
        # Unscoped program checks concern task/source validity. A check
        # derived from a particular rollout must declare support_id so that
        # an unselected rollout cannot silently constrain generation.
        if isinstance(row, Mapping) and "support_id" in row and row["support_id"] not in support_ids:
            continue
        if not isinstance(row, Mapping):
            normalized.append({"checked_verified": False, "reason": str(row), "rule_id": ""})
        else:
            normalized.append({key: deepcopy(row[key]) for key in (
                "rule_id", "checked_verified", "constraint_type", "reason", "provenance", "support_id"
            ) if key in row})
    return normalized


def _groups(task, support_ids):
    groups = task.get("groups")
    if not isinstance(groups, list) or not groups:
        raise ValueError("必须提供非空候选组。")
    requirement_ids, output = set(), []
    for group in groups:
        if not isinstance(group, Mapping):
            raise ValueError("候选组必须是结构化记录。")
        rid = group.get("requirement_id")
        if not isinstance(rid, str) or not rid.strip() or rid in requirement_ids:
            raise ValueError("要求编号缺失或重复。")
        requirement_ids.add(rid)
        rows = group.get("candidates")
        if not isinstance(rows, list):
            raise ValueError("candidates 必须为列表。")
        candidate_ids, candidates = set(), []
        for row in rows:
            if not isinstance(row, Mapping):
                raise ValueError("候选必须是结构化记录。")
            cid, text = row.get("id"), row.get("text")
            if not isinstance(cid, str) or not cid.strip() or cid in candidate_ids:
                raise ValueError("同一要求中的候选编号缺失或重复。")
            if not isinstance(text, str) or not text.strip():
                raise ValueError("候选文本不能为空。")
            candidate_ids.add(cid)
            predictions = row.get("predictions", {})
            if not isinstance(predictions, Mapping):
                raise ValueError("候选预测必须为 Support 编号到四态的映射。")
            visible_predictions = {}
            for sid in support_ids:
                if sid in predictions:
                    if predictions[sid] not in STATES:
                        raise ValueError("所选 Support 的候选预测不是合法四态。")
                    visible_predictions[sid] = predictions[sid]
            constraints = row.get("constraints", {})
            if not isinstance(constraints, Mapping) or any(
                key in constraints and type(constraints[key]) is not bool for key in ABLATIONS
            ):
                raise ValueError("候选 constraints 中对象和顺序字段必须是布尔值。")
            candidates.append(dict(
                id=cid, text=text, source_spans=deepcopy(row.get("source_spans", [])),
                predictions=visible_predictions,
                hard_invalid_reasons=_hard_records(row.get("hard_invalid_reasons", []), support_ids),
                constraints={key: constraints[key] for key in ABLATIONS if key in constraints},
            ))
        output.append(dict(requirement_id=rid, candidates=candidates))
    return output


def _references(rows, support_ids, requirement_ids):
    if not isinstance(rows, list):
        raise ValueError("support_reference 必须为列表。")
    result, keys = [], set()
    for row in rows:
        if not isinstance(row, Mapping):
            raise ValueError("参考记录必须是结构化记录。")
        # Do not inspect even state/confidence on unselected Support records.
        if row.get("support_id") not in support_ids:
            continue
        rid = row.get("requirement_id")
        if rid not in requirement_ids:
            raise ValueError("所选 Support 的参考指向未知要求。")
        key = (row["support_id"], rid)
        if key in keys:
            raise ValueError("同一 Support 与要求组合有重复参考，须在输入前解决分歧。")
        keys.add(key)
        if row.get("state") not in STATES or row.get("kind") not in ("model_silver", "verified"):
            raise ValueError("参考状态或来源种类不合法。")
        item = {key: deepcopy(row[key]) for key in (
            "support_id", "requirement_id", "state", "kind", "verification_rule_id",
            "provenance", "constraint_type"
        ) if key in row}
        item["confidence"] = _confidence(row.get("confidence"))
        result.append(item)
    return sorted(result, key=lambda row: (row["requirement_id"], row["support_id"]))


def filter_candidates(task, support_reference, support_ids, *, disabled_constraints=()):
    """Filter on literal sources / independently checked constraints, then rank.

    All hard survivors are returned, including soft losers. ``recommended``
    preserves every minimum-penalty tie and is NOT a claim of identified truth.
    A verified reference may hard-reject only with confidence 1, a nonempty
    verification_rule_id, nonempty provenance, and a state other than unknown.
    Missing / unknown predictions also receive only soft penalties. Unknown
    and na remain separate; missing predictions remain missing.
    """
    if not isinstance(task, Mapping):
        raise ValueError("task 必须为结构化记录。")
    selected = _ids(support_ids, "support_ids")
    disabled = _ids(list(disabled_constraints), "disabled_constraints")
    if set(disabled) - set(ABLATIONS):
        raise ValueError("只允许移除 object_version 或 event_order 类型的已验证约束。")
    sources = task.get("sources")
    if not isinstance(sources, Mapping) or any(
        not isinstance(key, str) or not isinstance(value, str) for key, value in sources.items()
    ):
        raise ValueError("sources 必须为来源编号到可见原文的映射。")
    groups = _groups(task, selected)
    refs = _references(support_reference, set(selected), {group["requirement_id"] for group in groups})
    outputs = []
    for group in groups:
        group_refs = [row for row in refs if row["requirement_id"] == group["requirement_id"]]
        candidates = []
        for candidate in group["candidates"]:
            hard_reasons, source_checks = _source_check(candidate["source_spans"], sources)
            reasons, ignored, penalties, feedback = [], [], [], []
            for record in candidate["hard_invalid_reasons"]:
                rule = record.get("rule_id")
                verified = record.get("checked_verified") is True and isinstance(rule, str) and bool(rule.strip())
                kind = record.get("constraint_type", "other")
                if not verified:
                    reasons.append("未硬排除：无独立程序核验标记或规则编号的非法声明不能当作真值。")
                elif kind in disabled:
                    ignored.append(dict(kind=kind, rule_id=rule, reason="消融关闭了此类型的已验证约束。"))
                else:
                    hard_reasons.append(f"已验证约束 {rule}：{record.get('reason') or '候选不满足独立程序检查。'}")
            for ref in group_refs:
                sid = ref["support_id"]
                prediction = candidate["predictions"].get(sid)
                rule = ref.get("verification_rule_id")
                provenance = ref.get("provenance")
                provenance_valid = (isinstance(provenance, str) and bool(provenance.strip())) or (
                    isinstance(provenance, Mapping) and bool(provenance)
                )
                verified_constraint = (ref["kind"] == "verified" and ref["confidence"] == 1
                                       and ref["state"] != "unknown" and isinstance(rule, str)
                                       and bool(rule.strip()) and provenance_valid)
                hard_eligible = verified_constraint and prediction is not None and prediction != "unknown"
                kind = ref.get("constraint_type", "other")
                item = dict(support_id=sid, predicted=prediction, reference=ref["state"],
                            kind=ref["kind"], confidence=ref["confidence"], missing_prediction=prediction is None)
                if verified_constraint and kind in disabled:
                    ignored.append(dict(kind=kind, rule_id=rule, support_id=sid,
                                        reason="消融关闭了此参考对应的已验证约束；不再转为软惩罚。"))
                    item.update(penalty=0.0, action="disabled_verified_constraint")
                else:
                    mismatch = prediction != ref["state"]
                    penalty = ref["confidence"] if mismatch else 0.0
                    penalties.append(penalty)
                    item.update(penalty=penalty, action="soft_penalty" if mismatch else "match")
                    if hard_eligible and mismatch:
                        hard_reasons.append(f"已验证参考 {rule}（{sid}）不一致：预测 {prediction or '缺失'}，参考 {ref['state']}。")
                        item["action"] = "hard_rejection"
                    elif mismatch:
                        reasons.append(f"仅软排序：{sid} 预测 {prediction or '缺失'} 与参考 {ref['state']} 不同，惩罚 {penalty:g}；不删除候选。")
                    if ref["kind"] == "verified" and not hard_eligible:
                        item["verification_note"] = "未达到硬约束条件：需完整程序来源、规则编号、置信度为 1，且预测与参考均非 unknown、非缺失。"
                feedback.append(item)
            candidates.append(dict(
                **deepcopy(candidate), source_checks=source_checks,
                hard_rejected=bool(hard_reasons), hard_reasons=hard_reasons,
                reasons=reasons, ignored_constraints=ignored, feedback=feedback,
                soft_score=round(math.fsum(penalties), 12),
            ))
        survivors = [row["id"] for row in candidates if not row["hard_rejected"]]
        soft_scores = {row["id"]: row["soft_score"] for row in candidates}
        best_score = min((soft_scores[cid] for cid in survivors), default=None)
        recommended = [cid for cid in survivors if soft_scores[cid] == best_score]
        outputs.append(dict(
            requirement_id=group["requirement_id"], survivors=survivors,
            recommended=recommended, soft_scores=soft_scores, candidates=candidates,
            ambiguity=len(survivors) != 1, soft_ranking_tie=len(recommended) > 1,
            status="failed" if not survivors else "ambiguous" if len(survivors) > 1 else "single_survivor",
            reason=("所有候选均因来源或已验证约束失败；不补选最优候选。" if not survivors else
                    "保留所有硬约束存活候选；软排序仅提供推荐，不证明唯一正确解释。"),
        ))
    material = dict(version=VERSION, task_id=task.get("task_id", ""), sources=dict(sources),
                    groups=groups, selected_support_ids=selected, support_reference=refs,
                    disabled_constraints=sorted(disabled))
    result = dict(
        version=VERSION, task_id=task.get("task_id", ""), groups=outputs,
        status="failed" if any(group["status"] == "failed" for group in outputs) else "ok",
        selected_support_ids=selected, disabled_constraints=sorted(disabled),
        metadata=dict(
            api_calls=0, external_reads=0, source_validation="literal_quote_match_only",
            semantic_verification=False, silver_labels_can_hard_reject=False,
            unselected_feedback_read=False, requires_caller_verified_program_provenance=True,
            uncertainty_notice="银标准排序不是人工真值；程序不验证调用方提供的核验来源真实性。",
            method_notice="有限离线筛选与排序原型，不宣称算法新颖性或已验证有效性。",
        ),
    )
    result["input_fingerprint"] = freeze_fingerprint(material)
    result["frozen_fingerprint"] = freeze_fingerprint(dict(input=material, result=result))
    return result


def select_support(support_pool, groups, *, method, count, seed=0):
    """Choose a fixed count without accepting or reading reference labels.

    Pool rows are {id, coverage_features: [str]}. Coverage and disagreement
    inspect pre-extracted features across the full declared pool; this cost is
    explicitly disclosed, not hidden inside a selected-trajectory budget.
    Disagreement is greedy coverage of distinct disagreeing candidate pairs.
    """
    if not isinstance(support_pool, list):
        raise ValueError("support_pool 必须为列表。")
    if any(not isinstance(row, Mapping) for row in support_pool):
        raise ValueError("Support 池必须由结构化记录组成。")
    ids = _ids([row.get("id") for row in support_pool], "support_pool")
    if type(count) is not int or not 0 <= count <= len(ids):
        raise ValueError("选择条数必须是 0 到 Support 池大小之间的整数。")
    if type(seed) is not int:
        raise ValueError("随机种子必须为整数。")
    if method not in ("random", "coverage", "disagreement"):
        raise ValueError("选择方法必须为 random、coverage 或 disagreement。")
    features = {}
    for row in support_pool:
        values = row.get("coverage_features", [])
        if not isinstance(values, list) or any(not isinstance(value, str) for value in values):
            raise ValueError("coverage_features 必须为字符串列表。")
        features[row["id"]] = set(values)
    # Project candidate inputs to declared Support IDs; unrelated predictions
    # (including Query-like fields) never affect selection or its fingerprint.
    candidate_predictions = []
    if method == "disagreement":
        if not isinstance(groups, list):
            raise ValueError("分歧选择必须提供候选组。")
        group_ids = set()
        for group in groups:
            if not isinstance(group, Mapping) or not isinstance(group.get("candidates"), list):
                raise ValueError("分歧选择的候选组格式无效。")
            rid = group.get("requirement_id")
            if not isinstance(rid, str) or not rid or rid in group_ids:
                raise ValueError("分歧选择的要求编号缺失或重复。")
            group_ids.add(rid)
            candidates, candidate_ids = [], set()
            for row in group["candidates"]:
                if not isinstance(row, Mapping) or not isinstance(row.get("predictions", {}), Mapping):
                    raise ValueError("分歧选择的候选预测格式无效。")
                cid = row.get("id")
                if not isinstance(cid, str) or not cid or cid in candidate_ids:
                    raise ValueError("分歧选择的候选编号缺失或重复。")
                candidate_ids.add(cid)
                predictions = {sid: row.get("predictions", {})[sid] for sid in ids if sid in row.get("predictions", {})}
                if any(state not in STATES for state in predictions.values()):
                    raise ValueError("Support 候选预测不是合法四态。")
                candidates.append(dict(id=cid, predictions=predictions))
            candidate_predictions.append(dict(requirement_id=rid, candidates=candidates))
    pair_features = {sid: set() for sid in ids}
    for group in candidate_predictions:
        rows = sorted(group["candidates"], key=lambda row: row["id"])
        for i, left in enumerate(rows):
            for right in rows[i + 1:]:
                for sid in ids:
                    a, b = left["predictions"].get(sid), right["predictions"].get(sid)
                    if a is not None and b is not None and a != b:
                        pair_features[sid].add((group["requirement_id"], left["id"], right["id"]))
    selected, steps = [], []
    if method == "random":
        selected = random.Random(seed).sample(sorted(ids), count)
        steps = [dict(step=i + 1, support_id=sid, reason="固定种子、按排序后编号均匀无放回抽样。") for i, sid in enumerate(selected)]
    else:
        covered = set()
        available_features = features if method == "coverage" else pair_features
        while len(selected) < count:
            remaining = [sid for sid in ids if sid not in selected]
            scores = {sid: len(available_features[sid] - covered) for sid in remaining}
            sid = min(remaining, key=lambda value: (-scores[value], value))
            selected.append(sid)
            covered.update(available_features[sid])
            steps.append(dict(step=len(selected), support_id=sid, marginal_gain=scores[sid],
                              reason="最大化新增覆盖；并列按编号排序，增益为零仍补足相同条数。"))
    material = dict(version=VERSION, method=method, count=count, seed=seed,
                    pool=[dict(id=sid, coverage_features=sorted(features[sid])) for sid in sorted(ids)],
                    candidate_predictions=candidate_predictions)
    result = dict(
        selected_ids=selected, method=method, requested_count=count, selected_count=len(selected),
        seed=seed, steps=steps,
        metadata=dict(reference_labels_used=False, external_reads=0, api_calls=0,
                      declared_pool_count=len(ids),
                      full_pool_features_inspected=method in ("coverage", "disagreement"),
                      feature_extraction_cost_included=False,
                      cost_notice="选择器可检查完整 Support 池的预抽取特征；特征抽取开销须由调用方另记并向对照开放，不能只计选中轨迹。",
                      disagreement_notice="分歧为不同候选对的预测差异覆盖；缺失预测不伪装为 unknown。"),
    )
    result["input_fingerprint"] = freeze_fingerprint(material)
    result["frozen_fingerprint"] = freeze_fingerprint(dict(input=material, result=result))
    return result
