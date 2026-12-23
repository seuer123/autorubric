"""Replay more policy witnesses than the v9 old-cohort checker implemented."""

from pathlib import Path
import runpy
import sys


HERE = Path(__file__).resolve().parent


def anchor_replay(material, witness):
    left, right = witness["left"], witness["right"]
    common = ("endpoint", "clause", "workflow", "axis")
    assert all(left[k] == right[k] for k in common)
    assert left["support"] != right["support"] and left["branch"] != right["branch"]
    assert witness["object_shared_between_histories"] == all(left[k] == right[k] for k in ("object_field", "object"))
    supports = {row["trajectory_id"]: row["events"] for row in material["support_pool"]}
    checks = 0
    for side in (left, right):
        assert any(all(clause[k] == side["clause"][k] for k in ("id", "text"))
                   for clause in material["policy"])
        events = supports[side["support"]]
        by_id = {ev["id"]: (index, ev) for index, ev in enumerate(events)}
        i, call = by_id[side["attempt"]]
        j, receipt = by_id[side["receipt"]]
        key = side["object_field"]
        assert j == i + 1 and call["role"] == "assistant" and receipt["role"] == "tool"
        assert call["tool"] == receipt["tool"]
        if call.get("tool_call_id") or receipt.get("tool_call_id"):
            assert call.get("tool_call_id") == receipt.get("tool_call_id")
        assert call["arguments"][key] == side["object"]
        result = receipt["result"]
        assert (result[key] == side["object"] if isinstance(result, dict) else result.lower().startswith("error:"))
        facts = side["facts"]
        mentions = [side["outward_workflow_mention"]] if side["outward_workflow_mention"] else []
        for fact in [*facts, *mentions]:
            _, source = by_id[fact["event"]]
            observed = source
            for name in fact["path"]:
                observed = observed[name]
            if "value" in fact:
                assert type(observed) is type(fact["value"]) and observed == fact["value"]
            elif "length" in fact:
                assert len(observed) == fact["length"]
            else:
                assert source["role"] == fact["speaker"] and not source.get("tool") and fact["quote"] in observed
            checks += 1
        if side["axis"] == "required_pre_action_status":
            verify_status(side, by_id, i, j, result)
    return checks


def verify_status(side, by_id, action, reply, error):
    required = {"return_items": "delivered", "exchange_items": "delivered", "cancel_order": "pending",
                "modify_address": "pending", "modify_items": "pending", "modify_payment": "pending"}[side["workflow"]]
    assert required in side["clause"]["text"].lower()
    states = [f for f in side["facts"] if f["path"] == ["result", "status"]]
    if not states:
        assert isinstance(error, str) and f"non-{required} order" in error.lower()
        assert side["branch"] == "does_not_match"
        return
    state, = states
    index, observation = by_id[state["event"]]
    assert index < action or (index == reply and side["mode"] == "contextual_read")
    assert observation["role"] == "tool" and observation["result"][side["object_field"]] == side["object"]
    assert side["branch"] == ("matches" if state["value"].lower() == required else "does_not_match")


def main():
    sys.path.insert(0, str(HERE))
    program = runpy.run_path(str(HERE / "audit.py"))
    context = program["run"].__globals__
    context["validate_witness"] = anchor_replay
    original_manifest = context["manifest"]
    context["manifest"] = lambda paths: original_manifest([Path(__file__), *paths])
    program["run"]()


if __name__ == "__main__":
    main()
