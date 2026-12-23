"""Seal the planning assumptions and published inputs. No new item content is accessed."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
FILES = {
    "formal": "formal_v1/tool/analysis.json",
    "formal_protocol": "formal_v1/protocol.json",
    "sources": "formal_v1/report_sources.json",
    "historical": "scale_v16_dev/power/power.json",
    "supply": "scale_v24_dev/formal_feasibility/results.json",
    "inventory": "scale_v26_dev/formal_supply/previous_inventory.json",
    "appworld": "scale_v27_dev/appworld_scope/population_bound.json",
    "latest_appworld": "scale_v28_dev/appworld_evidence/status.json",
    "bfcl": "scale_v28_dev/bfcl_single/comparison.json",
    "bfcl_lock": "scale_v28_dev/bfcl_single/comparison.lock.json",
    "v28_code": "scale_v28_dev/transfer/results.json",
}
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def save(name, value):
    path = HERE / name
    data = (json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode()
    if path.exists():
        assert path.read_bytes() == data, name
    else:
        path.write_bytes(data)

PLAN = {
    "dated_scope": "v29 planning using completed, published development and formal evidence only. No official experiment, recruitment, new trial, protected set body, query or reference access.",
    "primary_contrast": "Future candidate versus strong coverage at equal per-task resource ceilings; random and same-pair generic descriptive where available. Fix exact method, input projection and role order before the future roster is unsealed.",
    "primary_unit": "One independent task, first average over prespecified reference-eligible Query x endpoint cells within task. Reference-violated cells form the miss denominator. A missing/unknown/NA prediction on a known violated reference is a miss. Historical formal nonviolation includes satisfied and NA, but BFCL uses only satisfied for false penalties. Do not merge or compare raw rates across these definitions; future registration must explicitly select the source-matched pre-existing definition.",
    "sampling": "Keep each source separate, sample by a metric-blind immutable roster, embargo whole known families and duplicate scenario/initial-state identities. All rows of a task travel together. Never count repeated episodes or sibling variants as independent families. Where multiple tasks per credible family, resample entire families (retain task weights). Report both task bootstrap and family sensitivity and family counts. If independence is unresolved qualify any generalization.",
    "gates": {"minimum_point_miss_benefit": .05, "two_sided_95_miss_lower_strictly_above": 0, "maximum_extra_false_point": .02, "maximum_one_sided_95_false_upper": .02},
    "interpretation": "The interval supports some benefit; the design does not require its lower endpoint above five percentage points. No joint claim on unknown denominators or unestimable CIs. Report all planned missing/failures, source strata, direct-receipt sensitivity, and complete-case and extremes as supplementary.",
    "exact_sensitivity": "Binary risk that an eligible independent task has at least one additional false penalty. One-sided Clopper-Pearson upper for zero and one event; binomial probability of attaining 149 eligible with declared task-level availability. Separate from the actual net paired harm metric.",
    "approximation": "On positive tasks the paired unit has +1 improvement, -1 deterioration or 0. Use absolute discordance q+ of .10, .20, .35 and benefit .07, .08, .10; on nonviolation tasks use q- .02, .05, .10 and net harm .00 or .01. Use variance q-delta^2, normal marginal target .90 (planning illustration, lower bound .80 joint by union bound). Future P(task has usable positive) .25, .50 or .75, P(task has usable negative)=.75 base; additionally show source observed rates, without asserting transfer. Independent tasks or 3 per family, ICC .25/.50 using equal-family design effect. Do not posit independence of positive and negative task membership.",
    "family_calibration": "Cluster-bootstrap published original 47 task pairs after subtracting their two empirical task-weighted means. Resample whole actual family vectors with replacement; draw 4000 fixed-seed batches at 12,23,50,75,150 independent families, preserve variable cluster sizes, denominators and association. Report bootstrap error-based expected gate power at benefit=.08, harm=0 and original method cutoffs. This is a centered location-shift sensitivity, not observed new performance or a fully specified binary data-generating process.",
    "strata": ["v28 BFCL all/active/inactive/v27 replay/other", "v18 ORO", "v19 STATE", "v21+v23 airline separately", "formal v1 vs aligned v11 family-matched robustness", "independent source structural ceilings"],
    "reporting": "Report illustrative power and total requirements without promoting .8 power, zero-event floor149, per-source quotas, or the discordance scenarios to outcome gates. Results from v28 original task pool calibrate only; no trials or peeking. Future execution iff new properly scoped referenceable data and exact prespecified estimand/method can be bound; otherwise allow clearly limited development validation.",
}
if __name__ == "__main__":
    save("protocol.json", PLAN)
    save("design.lock.json", {"files": {"prelock.py": sha(HERE/"prelock.py"), "protocol.json": sha(HERE/"protocol.json")}, "published_inputs": {v:sha(EXP/v) for v in FILES.values()}})
