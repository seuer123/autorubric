"""Revalidate existing score attempts against exact public nested call addresses."""

from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path

from analyze import ARMS, EXP, HERE, evaluate, read, references, require, seal, sha, stats

STATES = {"satisfied", "violated", "unknown", "not_applicable"}


def freeze():
    paths = (Path(__file__), HERE / "analysis_design.lock.json", HERE / "score_inputs.lock.json")
    seal(HERE / "call_address_correction_design.lock.json", {
        "files": {str(p.relative_to(EXP.parent)): sha(p) for p in paths},
        "reason": "Legacy checker knew only top-level evidence IDs while the registered CRM prompt supplied nested native call addresses.",
        "rule": "Accept only exact top-level or uniquely disclosed nested call addresses in the current Query. All arms use the first protocol-valid paid raw response in attempt order. Reconsider rejected attempts only when their sole recorded error was unknown event ID, usage exists, and no tools were run. Keep strict outputs and all costs separately.",
    })


def input_addresses(view):
    addresses = set()
    for event, role, body in view["events"]:
        require(event not in addresses, "Duplicate top-level address")
        addresses.add(event)
        if role == "assistant" and isinstance(body, dict):
            for i, call in enumerate(body.get("calls", []), 1):
                aid = call["id"]
                require(aid == f"{event}.c{i}" and aid not in addresses, "Nonunique action address")
                addresses.add(aid)
    return addresses


def validated(raw, packet):
    text = raw.strip()
    fence = chr(96) * 3
    if text.startswith(fence) and text.endswith(fence):
        text = text.split("\n", 1)[1].rsplit(fence, 1)[0].strip()
    obj = json.loads(text)
    view, = packet["queries"]
    targets = {(view["id"], e) for e in packet["input"]["endpoints"]}
    rows = obj["judgments"]
    require(isinstance(rows, list) and len(rows) == len(targets)
            and {(r["query"], r["endpoint"]) for r in rows} == targets, "Wrong current Query or endpoint grid")
    addresses = input_addresses(view)
    for r in rows:
        require(r["state"] in STATES and isinstance(r["reason"], str) and r["reason"]
                and isinstance(r["evidence"], list) and set(r["evidence"]) <= addresses, "Invalid state or source address")
    return rows


def accepted(identity):
    if identity is None:
        return None, None, None
    packet = read(HERE / "score_inputs" / f"{identity}.json")
    old_path = HERE / "score_outputs" / f"{identity}.json"
    old = read(old_path) if old_path.exists() else None
    directory = HERE / "attempts" / "score" / identity
    for p in sorted(directory.glob("*.json")):
        info = read(p)
        original = info["status"] == "ok" and old is not None and old["attempt"] == int(p.stem)
        recoverable = info["status"] == "failed" and str(info.get("error", "")).startswith("unknown event ID ")
        if not (original or recoverable) or not info.get("usage") or info.get("tool_events"):
            continue
        raw = old["raw"] if original else info.get("raw_answer", "")
        try:
            return validated(raw, packet), str(p.relative_to(HERE)), original
        except (ValueError, TypeError, KeyError, AttributeError, IndexError):
            continue
    return None, None, None


def main():
    phase = HERE / "call_address_correction_design.lock.json"
    primary = HERE / "analysis.lock.json"
    predictions_lock = HERE / "predictions.lock.json"
    strict_score_lock = HERE / "score_inputs.lock.json"
    for path in (phase, primary, predictions_lock, strict_score_lock):
        stats.check_lock(path, EXP.parent)
    registration = read(HERE / "registration.json")
    q = {r["task"]: r for r in read(HERE / "query_material/manifest.json")["rows"]}
    refs, _ = references(registration, q)
    strict = read(HERE / "predictions.json")
    cache = {identity: accepted(identity) for identity in {r["score_id"] for r in strict}}
    corrected, changed, audits = [], [], Counter()
    for r in strict:
        scored, attempt_path, original = cache[r["score_id"]]
        valid = next((x for x in (scored or ()) if x["endpoint"] == r["endpoint"]), None)
        entry = {**r, "validated_paid_receipt": attempt_path, "strict_validated_same_attempt": original}
        if valid:
            entry.update(state=valid["state"], evidence=valid["evidence"], reason=valid["reason"], missing_reason=None)
        if r["state"] != entry["state"]:
            changed.append({"task": r["task"], "arm": r["arm"], "endpoint": r["endpoint"],
                            "strict": r["state"], "validated": entry["state"]})
        audits["strict_missing"] += r["state"] is None
        audits["address_validated_missing"] += entry["state"] is None
        corrected.append(entry)
    pred = {((r["task"], r["query"], r["endpoint"]), r["arm"]): r for r in corrected}
    require(set(pred) == {(k, arm) for k in refs for arm in ARMS}, "Correction lost a registered position")
    direct = {k: r["state"] if r["strength"] == "direct" else "unknown" for k, r in refs.items()}
    strata = {int(t): row["stratum"] for t, row in registration["tasks"].items()}
    views = {
        "direct": direct,
        "direct_D": {k: v for k, v in direct.items() if k[2] == "D"},
        "direct_R": {k: v for k, v in direct.items() if k[2] == "R"},
        "direct_satisfied_only": {k: v if v != "not_applicable" else "unknown" for k, v in direct.items()},
        "execution_evidence": {k: r.get("execution_only_alternate_state") if r.get("execution_only_alternate_state") in STATES
                               else direct[k] for k, r in refs.items()},
    }
    reports = {name: evaluate(pred, ref, strata, f"address_validated_{name}") for name, ref in views.items()}
    recovered = sum(v[2] is False for v in cache.values())
    delta = reports["direct"]["stats"]["contrasts"]["candidate_vs_coverage"]
    uncertainty = reports["direct"]["paired_uncertainty"]["candidate_vs_coverage"]
    u = uncertainty["extra_false_penalty"]["task"]
    top = u["upper_one_sided95"] if u["nondegenerate"] else u.get("zero_discordance_exact_upper_probability")
    doc = {
        "scope": "Validator-aligned sensitivity on already paid responses. Original strict results remain sealed.",
        "additional_model_calls": 0, "recovered_or_earlier_validated_request_count": recovered,
        "technical_missing": dict(audits), "changes": changed,
        "strict_main_miss_reduction": read(HERE / "results.json")["task_paired_miss_reduction"],
        "address_validated_miss_reduction": delta["miss_reduction"]["point"],
        "address_validated_false_penalty_increase": delta["extra_false_penalty"]["point"],
        "address_validated_false_penalty_upper_bound": top, "reports": reports, "rows": corrected,
    }
    out = HERE / "call_address_correction.json"
    seal(out, doc)
    seal(HERE / "call_address_correction.lock.json", {"files": {str(p.relative_to(EXP.parent)): sha(p) for p in
                                                              (out, phase, primary, predictions_lock)}})
    print("Exact embedded-call reconstruction", dict(audits), "reused rejected packets", recovered,
          "direct reduction", doc["address_validated_miss_reduction"],
          "harm", doc["address_validated_false_penalty_increase"], flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("freeze", "analyze"))
    args = parser.parse_args()
    freeze() if args.stage == "freeze" else main()
