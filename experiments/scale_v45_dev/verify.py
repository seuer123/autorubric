"""Audit the matched request context and deterministic report validation offline."""

from collections import defaultdict
import importlib.util
from pathlib import Path

from decision import enforce_report


_spec = importlib.util.spec_from_file_location("office_claim_comparison", Path(__file__).with_name("study.py"))
study = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(study)
HERE, V44, lib = study.HERE, study.V44, study.lib
read, require = study.read, study.require


def packets():
    by_pair, limits = defaultdict(dict), defaultdict(list)
    for row in read(HERE / "index.json"):
        role = row["mode"]
        identity = row["score_id"]
        packet = read(HERE / "score_inputs" / f"{identity}.json")
        actual = packet["instruction"] + "\n<protocol_data>\n" + lib.packed({k: v for k, v in packet.items() if k != "instruction"}) + "\n</protocol_data>"
        receipt = read(HERE / "preflight" / "score" / f"{identity}.json")
        size = len(actual.encode())
        require(size == row["request_bytes"] == receipt["prompt_utf8_bytes"] <= 160000, "Input size changed")
        require(lib.key(packet) == identity and "support" not in packet, "Scoring input or role isolation changed")
        by_pair[row["task"], row["source_arm"]][role] = packet
        limits[role].append(size)
        if role == "direct":
            original = read(V44 / "score_inputs" / f"{row['original_score_id']}.json")
            require(packet == original, "Ordinary replay differs from the source packet")
    require(len(by_pair) == 16, "Wrong matched pair count")
    for pair in by_pair.values():
        left, right = pair["direct"], pair["proof"]
        require(right["instruction"] == left["instruction"] + study.CLAIM_INSTRUCTIONS, "Unregistered proof prompt difference")
        require({k: v for k, v in right.items() if k != "instruction"} == {k: v for k, v in left.items() if k != "instruction"}, "Common Query, rubric or scope changed")
    return {role: [min(v), max(v)] for role, v in limits.items()}


def verify():
    study.validate_prior()
    study.activate()
    for phase in ("design", "raw_predictions", "analysis"):
        lib.verify(phase)
    limits = packets()
    base = {(r["task"], r["arm"], r["endpoint"]): r for r in read(HERE / "raw_predictions.json")}
    ledgers = {(r["task"], r["arm"]): r["proposed_proof"] for r in read(HERE / "proposed_proofs.json")}
    results = read(HERE / "development_results.json")
    rows = results["rows"]
    require(len(rows) == len(base) == 64 and len(ledgers) == 16, "Forecast, ledger or result slots changed")
    for row in rows:
        task, arm, endpoint = row["task"], row["arm"], row["endpoint"]
        initial = base[task, arm, endpoint]
        require(initial["state"] == row["model_state"] and initial["reason"] == row["reason"], "Joining altered the sealed model forecast")
        if row["mode"] == "proof" and endpoint == "R":
            view, = read(HERE / "score_inputs" / f"{row['score_id']}.json")["queries"]
            expected, reason, _ = enforce_report(view, row["model_state"], ledgers[task, arm])
            require((expected, reason) == (row["state"], row["proof_gate"]), "Deterministic R validation changed")
        else:
            require(row["state"] == row["model_state"], "Enforcement touched C or the ordinary scorer")
    print("Verified eight matched tasks, 64 endpoint positions, 16 structured R proposals, unchanged C and ordinary labels.")
    print("Scoring prompt byte ranges", limits)


if __name__ == "__main__":
    verify()
