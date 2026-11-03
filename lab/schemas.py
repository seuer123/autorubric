"""Strict Chat Completions schemas and lossless service-facing normalization.

Official reference (checked 2026-11-03):
https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=chat

Return only the JSON Schema; the caller supplies response_format/json_schema,
name and strict=True. Use the conservative type/object/array/enum/$ref subset.
All object properties are required and additionalProperties is always false.
Shared definitions avoid repeating event-id enums for every requirement, which
would otherwise exceed the API's aggregate enum limit on ordinary long logs.

This constrains shape and known identifiers, not semantic truth. The service
must still check nonempty answers, duplicate array IDs, exact source quotes,
applicability, evidence meaning, refusals and incomplete/truncated responses.
No network, database, model or third-party package is used here.
"""

from copy import deepcopy


STATES = ("satisfied", "violated", "na", "unknown")
_REQUIREMENTS = {"requirements", "requirements_correction"}
_RUBRICS = {"rubric_generation", "rubric_check", "rubric_schema_correction"}
_SELECTION = {"prompt_selection", "prompt_selection_correction"}
_SUPPORTED = _REQUIREMENTS | _RUBRICS | _SELECTION | {"support_annotation", "evaluation"}


def _object(properties):
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


def _string():
    return {"type": "string"}


def _array(items):
    return {"type": "array", "items": items}


def _ids(items, label):
    if not isinstance(items, list) or not items:
        raise ValueError(f"{label} must be a nonempty list with unique string IDs.")
    values = [item.get("id") if isinstance(item, dict) else None for item in items]
    if any(not isinstance(value, str) or not value for value in values) or len(set(values)) != len(values):
        raise ValueError(f"{label} must have unique nonempty string IDs.")
    return values


def _enum(values):
    # Shared $defs ensure this check is not weakened by repeated event enums.
    if not values or len(values) > 1000:
        raise ValueError("Strict-output enum must contain 1–1000 values.")
    if len(values) > 250 and sum(len(value) for value in values) > 15000:
        raise ValueError("Strict-output enum exceeds the documented string limit.")
    return {"type": "string", "enum": list(values)}


def _source(data, correction):
    if not correction:
        return {"source": _string()}
    catalog = data.get("source_catalog")
    if not isinstance(catalog, dict) or not catalog or any(not isinstance(key, str) or not key for key in catalog):
        raise ValueError("Correction requires a nonempty source_catalog with string keys.")
    return {"source_id": _enum(list(catalog))}


def _known_requirements(data):
    requirements = data.get("requirements")
    if requirements is None and isinstance(data.get("task"), dict):
        requirements = data["task"].get("requirements")
    # Rules-only generation and old correction payloads may not supply IDs.
    if requirements is None or requirements == []:
        return _string()
    return _enum(_ids(requirements, "requirements"))


def _with_events(properties, steps, entry_name, entry_properties):
    schema = _object(properties)
    schema["$defs"] = {
        "event_id": _enum(_ids(steps, "trajectory.steps")),
        "state": _enum(list(STATES)),
        entry_name: _object(entry_properties),
    }
    # Enum entries are defined once rather than once per fixed output key.
    enum_count = len(schema["$defs"]["event_id"]["enum"]) + len(STATES)
    if enum_count > 1000:
        raise ValueError("Strict-output schema exceeds 1000 total enum values.")
    return schema


def response_schema(phase, data):
    """Return the strict schema itself, or None for an unrecognized phase.

    Invalid known-phase inputs raise before spending money. Correction source
    IDs remain unresolved here; the service resolves them against its catalog.
    """
    if phase not in _SUPPORTED:
        return None
    if not isinstance(data, dict):
        raise ValueError("Structured-output input must be an object.")

    if phase in _REQUIREMENTS:
        fields = {"id": _string(), "text": _string(),
                  **_source(data, phase == "requirements_correction"),
                  "condition": _string(), "evidence_needed": _string(),
                  "allowed_paths": _array(_string())}
        return _object({"requirements": _array(_object(fields))})

    if phase in _RUBRICS:
        fields = {"id": _string(), "requirement_id": _known_requirements(data),
                  "text": _string(), **_source(data, phase == "rubric_schema_correction"),
                  "condition": _string(), "evidence_needed": _string(),
                  "decision_rules": _object({state: _string() for state in STATES})}
        schema = _object({"criteria": _array(_object(fields))})
        # Correction can contain two enums (requirement IDs + source IDs).
        enum_total = sum(len(value.get("enum", [])) for value in fields.values())
        if enum_total > 1000:
            raise ValueError("Strict-output schema exceeds 1000 total enum values.")
        return schema

    if phase == "support_annotation":
        requirement_ids = _ids(data.get("requirements"), "requirements")
        trajectory = data.get("trajectory")
        if not isinstance(trajectory, dict):
            raise ValueError("support_annotation requires trajectory.steps.")
        fields = {"state": {"$ref": "#/$defs/state"},
                  "evidence": _array({"$ref": "#/$defs/event_id"}), "path": _string()}
        return _with_events(
            {"features": _object({rid: {"$ref": "#/$defs/feature"} for rid in requirement_ids})},
            trajectory.get("steps"), "feature", fields)

    if phase == "evaluation":
        criterion_ids = _ids(data.get("criteria"), "criteria")
        trajectory = data.get("trajectory")
        if not isinstance(trajectory, dict):
            raise ValueError("evaluation requires trajectory.steps.")
        fields = {"state": {"$ref": "#/$defs/state"},
                  "evidence": _array({"$ref": "#/$defs/event_id"}), "reason": _string()}
        return _with_events(
            {"judgments": _object({cid: {"$ref": "#/$defs/judgment"} for cid in criterion_ids})},
            trajectory.get("steps"), "judgment", fields)

    candidates = _ids(data.get("candidates"), "candidates")
    return _object({"selected_ids": _array(_enum(candidates)), "reason": _string()})


def normalize_answer(phase, answer):
    """Convert fixed-key evaluation output to the existing judgment list.

    Do not add missing judgments, fabricate states, drop fields or mutate the
    stored raw response. Already-normalized lists are accepted for idempotence
    and legacy replay, but duplicates and malformed entries are rejected.
    Expected-ID completeness is enforced by the schema and service, since this
    pure two-argument adapter deliberately has no access to the request data.
    """
    if phase != "evaluation":
        return deepcopy(answer)
    if not isinstance(answer, dict) or set(answer) != {"judgments"}:
        raise ValueError("Evaluation response must contain only judgments.")
    judgments = answer["judgments"]
    if isinstance(judgments, dict):
        rows = []
        for criterion_id, item in judgments.items():
            if not isinstance(item, dict) or set(item) != {"state", "evidence", "reason"}:
                raise ValueError("Each judgment requires exactly state, evidence and reason.")
            rows.append({"criterion_id": criterion_id, **deepcopy(item)})
    elif isinstance(judgments, list):
        rows = deepcopy(judgments)
    else:
        raise ValueError("judgments must be a fixed-key object or a normalized list.")
    seen = set()
    for item in rows:
        if not isinstance(item, dict) or set(item) != {"criterion_id", "state", "evidence", "reason"}:
            raise ValueError("Malformed normalized judgment.")
        criterion_id = item["criterion_id"]
        if not isinstance(criterion_id, str) or not criterion_id or criterion_id in seen:
            raise ValueError("Duplicate or invalid criterion ID.")
        seen.add(criterion_id)
        if item["state"] not in STATES or not isinstance(item["reason"], str):
            raise ValueError("Invalid judgment state or reason.")
        if not isinstance(item["evidence"], list) or any(not isinstance(event, str) or not event for event in item["evidence"]):
            raise ValueError("Judgment evidence must be event ID strings.")
    return {"judgments": rows}
