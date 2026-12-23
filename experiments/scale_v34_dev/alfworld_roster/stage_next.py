"""Preregister a six-class ALFWorld native-evidence admission check without opening any trajectory."""

from hashlib import sha256
from pathlib import Path

from reserve import HERE, digest, put, read

SEED = "alfworld-v34-six-class-admission"


def main():
    original = read(HERE / "delivery.lock.json")
    for f, h in original["files"].items():
        assert digest(HERE / f) == h, f
    candidates = read(HERE / "role_reservations.json")["eligible_identity_records"]
    unseen = [r for r in candidates if r["game"].endswith("Unseen")]
    classes = sorted({r["game"] for r in unseen})
    assert len(unseen) == 30 and len(classes) == 6
    def key(r):
        return sha256(f"{SEED}:{r['game']}:{r['seed']}".encode()).hexdigest()
    pick = [min((r for r in unseen if r["game"] == game), key=key) for game in classes]
    selected = {(r["game"], r["seed"]) for r in pick}
    protected = [{"game": r["game"], "seed": r["seed"]} for r in candidates if (r["game"], r["seed"]) not in selected]
    assert len(protected) == 53
    plan = {"phase": "Metadata-only preregistration for a future development source-admission check. No body or reference of any rostered case was opened in this stage.",
            "selection": "Minimum fixed salted SHA-256 within each official Unseen task class, selected independently of observations and scores. Identical agent_type within each case; same-task Support k=2 different named models from the reserved common pool. Keep Query model and publisher-family label separate as an additional design choice for this source.",
            "seed": SEED, "admission_candidates": pick, "protected": protected,
            "visible_scope": "Only native public user task, actions, and environment responses. Suppress hidden state, coarse score, reward, annotations, and thinking at source. Distinguish task init, assistant attempt, and native confirmed state change. Verify exact start and goal within case from the public archive and bind source instances; source environment class and seed are structural proxies until destination/object and initialization are checked.",
            "reference_question": "Did native events establish that the requested persistent object/location/property holds at the end of this execution? Reconstruct a candidate successful event using exact object and destination and verify no subsequent undo. A native explicitly wrong or explicitly unchanged configuration can establish a material failure when the required state is known. An absence of success evidence alone yields unknown. Freeze evidence and scope-sensitive alternatives before model scoring.",
            "eligibility_note": "These six are an admission tranche, not a formal test. Count directly referenceable positives and negatives, terminal completeness and same-instance equality before final conclusions. Family grouping for formal inference requires its own task-shape and fixture check."}
    out = HERE / "next_admission.json"
    put(out, plan)
    put(HERE / "next_admission.lock.json", {"preceding_roles_sha256": digest(HERE / "delivery.lock.json"),
                                           "analysis_sha256": digest(Path(__file__)), "admission_sha256": digest(out)})
    print("six ALFWorld classes sealed for admission; 53 other reserved role records; no bodies opened")


if __name__ == "__main__":
    main()
