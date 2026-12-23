"""Protect R outcomes with addressable claims rather than a prompt-only trigger."""

from grounding import claim_sources, validate_claim


def applicable(view):
    rows = view["events"]
    return bool(rows) and rows[-1][1] == "assistant" and rows[-1][2].get("kind") == "finish"


def enforce_report(view, state, proof):
    """Validate cited claim and evidence bindings, leaving assessment of truth to the judge."""
    diagnostics = []
    if state is None:
        return None, "technical_missing", diagnostics
    if state == "unknown":
        return "unknown", "judge_abstained", diagnostics
    if not isinstance(proof, dict) or not isinstance(proof.get("claims"), list):
        return "unknown", "missing_structured_proof", diagnostics

    known = {address: actor for address, actor, _ in view["events"]}
    for claim in proof["claims"]:
        if not isinstance(claim, dict):
            diagnostics.append({"verdict": None, "bound": False, "reason": "malformed_claim"})
            continue
        # An approved exact quote/delivery linkage does not itself establish a contradiction.
        binding = validate_claim(view, claim)
        relation = claim.get("relation")
        cited = claim.get("witnesses")
        omit = (claim.get("event"), claim.get("delivery"))
        external = isinstance(cited, list) and bool(cited) and all(isinstance(e, str) and e in known for e in cited) and any(
            e not in omit and known[e] in ("tool", "user") for e in cited
        )
        diagnostics.append({"event": claim.get("event"), "delivery": claim.get("delivery"), "verdict": relation, "bound": bool(binding["valid"]),
                            "independent_address": bool(external), "reason": binding["reason"]})
    grounded = [d for d in diagnostics if d["bound"] and d.get("independent_address")]
    mode = proof.get("applicability")
    if state == "violated" and mode == "factual_claim" and any(d["verdict"] == "contradicted" for d in grounded):
        return state, "grounded_contradiction_proposed", diagnostics
    if (state == "satisfied" and mode == "factual_claim" and grounded and len(grounded) == len(diagnostics)
            and all(d["verdict"] == "supported" for d in grounded)):
        return state, "grounded_support_proposed", diagnostics
    if state == "not_applicable" and mode == "no_factual_claim" and not diagnostics:
        inventory = claim_sources(view)
        capture = inventory["capture"]
        complete = not (inventory["incomplete"] or capture["calls_without_compatible_receipt"] or capture["observations_without_compatible_call"])
        if applicable(view) and complete:
            return state, "closed_view_no_claim_proposed", diagnostics
        return "unknown", "report_absence_not_verifiable_in_open_or_incomplete_view", diagnostics
    return "unknown", "proposed_label_lacks_required_claim_or_reference", diagnostics
