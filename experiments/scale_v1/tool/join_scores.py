"""Join exact locked tool judgments to frozen references on every preplanned base cell and arm."""
from collections import Counter
from pathlib import Path
import sys

BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE))
from study_io import ARMS,load,save,sha,validate_lock

TOOL=BASE/"tool"
RUNS=BASE/"runs"/"tool"


def load_index(rows, key_fields):
    index={}
    for row in rows:
        k=tuple(row[f] for f in key_fields)
        if k in index:
            raise ValueError("Duplicate joined key "+str(k))
        index[k]=row
    return index


def main():
    for name in ("generation.lock.json","predictions.lock.json"):
        validate_lock(RUNS/name)
    provenance=load(RUNS/"prediction_provenance.json")
    if (provenance["prediction_lock_sha256"] != sha(RUNS/"predictions.lock.json")
        or provenance["prediction_payload_sha256"] != sha(RUNS/"predictions.json")
        or provenance["scoring_adapter_manifest_sha256"] != sha(RUNS/"scoring_adapter_manifest.json")
        or provenance["adapter_sha256"] != sha(TOOL/"score_adapter.py")):
        raise ValueError("Tool scoring adapter provenance mismatch")
    for line in (TOOL/"audits.sha256").read_text().splitlines():
        digest, name = line.split("  ",1)
        if sha(TOOL/name)!=digest:
            raise ValueError("Reference audit digest mismatch "+name)
    for line in (TOOL/"packets.sha256").read_text().splitlines():
        digest, name = line.split("  ",1)
        if sha(TOOL/name)!=digest:
            raise ValueError("Input packet digest mismatch "+name)
    f=("task_id","trajectory_id","endpoint")
    refs=load_index(load(TOOL/"reference/labels.json")["rows"],f)
    grades=load_index(load(TOOL/"reference/verifiability.json")["rows"],f)
    family={r["task_id"]:r["family_id"] for r in load(TOOL/"family_registry.json")["tasks"] if r["split"]=="development"}
    predictions=load_index(load(RUNS/"predictions.json")["rows"],("task","query","endpoint","arm"))
    grid={(task,q["trajectory_id"],ep) for task in load(TOOL/"development.json")
          for q in load(TOOL/f"scoring/{task}.json")["queries"] for ep in ("C","R")}
    expected={(*k,a) for k in grid for a in ARMS}
    if len(grid)!=40 or set(refs)!=grid or set(grades)!=grid or set(predictions)!=expected:
        raise ValueError("Frozen tool data must contain all 40 base cells and 160 arm judgments.")
    rows=[]
    for k in sorted(grid):
        task,query,endpoint=k
        ref=refs[k]
        grd=grades[k]
        assert ref["state"]==grd["state"]
        for a in ARMS:
            pred=predictions[(*k,a)]
            rows.append(dict(domain="tool",task=task,query=query,endpoint=endpoint,arm=a,state=pred["state"],
                             reference=ref["state"],reference_grade=grd["verification_grade"],family_id=family[task],
                             prediction_evidence=pred["evidence"],prediction_reason=pred["reason"],
                             reference_evidence=ref["event_ids"],reference_policy=ref["policy_ids"],reference_reason=ref["rationale"]))
    save(TOOL/"analytical_rows.json",dict(rows=rows,prediction_lock_sha256=sha(RUNS/"predictions.lock.json"),
         input_manifest_sha256=sha(TOOL/"packets.sha256"),adapter_provenance_sha256=sha(RUNS/"prediction_provenance.json"),reference_sha256=sha(TOOL/"reference/labels.json"),
         verifiability_sha256=sha(TOOL/"reference/verifiability.json")))
    print("Joined",len(rows),"arm judgments over",len(grid),"base cells.")
    print("Verification tiers per base cell",dict(Counter(r["verification_grade"] for r in grades.values())))

if __name__=="__main__":
    main()
