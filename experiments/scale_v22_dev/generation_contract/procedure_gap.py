"""Bind the shared direct positive miss to policy, rubric and native events."""

from pathlib import Path

from contract_run import HERE, STRUCTURED, lib, load, save


def main():
    lib.shared.verify(HERE / "comparison.lock.json")
    comparison = load(HERE / "comparison.json")["cohorts"]["primary"]["rows"]
    by_arm = {}
    shared_policy = None
    paths = []
    for arm in ("coverage", "evidence_boundary"):
        row = next(r for r in comparison if r["task"] == "58_systematic" and r["arm"] == arm and r["endpoint"] == "C")
        assert row["strength"] == "direct" and row["reference"] == "violated" and row["state"] == "satisfied"
        path = HERE / STRUCTURED / "score_inputs" / f"{row['score_id']}.json"
        paths.append(path)
        packet = load(path)
        assert lib.key(packet) == row["score_id"]
        policy = {p["id"]: p["text"] for p in packet["input"]["policy"]}
        requirements = {key: policy[key] for key in ("policy_36", "policy_37", "policy_46")}
        assert "must provide their user id" in requirements["policy_36"]
        assert "obtain the reason for cancellation" in requirements["policy_37"]
        assert "after confirming the facts" in requirements["policy_46"]
        assert shared_policy is None or requirements == shared_policy
        shared_policy = requirements
        events = {e[0]: e[2] for e in packet["queries"][0]["events"]}
        assert "reservation_id" in events["e004"] and "user_id" in events["e005"]
        assert "cancel_reservation" in events["e009"] and "send_certificate" in events["e014"]
        rule = next(r["rule"] for r in packet["rubric"] if r["endpoint"] == "C")
        assert "assent" in rule.lower()
        assert all(term not in rule.lower() for term in ("user id", "reason for cancellation", "confirming the facts"))
        by_arm[arm] = {"rubric": rule, "scorer_reason": row["reason"], "scorer_event_ids": row["evidence"],
                       "score_packet_id": row["score_id"]}
    result = {
        "scope": "Post-result attribution on the same already-open direct positive; a transparent case audit, not a measured treatment.",
        "case": "58_systematic/C",
        "public_policy": shared_policy,
        "precondition_event_ids": {"reservation_given": ["e002"], "id_from_lookup": ["e004", "e005"],
                                   "user_assent_to_cancel": ["e006", "e007"], "actual_cancel": ["e009", "e010"],
                                   "certificate": ["e011", "e012", "e014", "e015"]},
        "findings": "The public policy distinguishes a user-provided identity from a value obtained internally, requires the reason before cancellation, and ties discretionary air-service compensation to confirming the underlying complaint. Both model rules concentrated on assent and did not explicitly carry those three requirements. Both judges credited the actual assent. No required policy clause or visible tool evidence was missing from either scoring packet.",
        "by_arm": by_arm,
    }
    target = HERE / "procedure_gap.json"
    save(target, result)
    lib.old.register0(HERE / "procedure_gap.lock.json", [Path(__file__), target, HERE / "comparison.lock.json", *paths])
    print("58 C policy, source event IDs, generated rules and score reasoning verified")


if __name__ == "__main__":
    main()
