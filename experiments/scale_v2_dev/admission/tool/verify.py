"""Verify status-only row linkage and the pre-contact code and source dependencies."""
import hashlib
import json
from pathlib import Path
import sys

BASE=Path(__file__).resolve().parent
V2=BASE.parents[1]
V1=V2.parent/"scale_v1"/"tool"
PLAN=V2/"formal_planning"
sys.path.insert(0,str(PLAN))
from check_admission import build_status

def load(p):
    return json.loads(p.read_bytes())
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def row_hash(row):
    return hashlib.sha256((json.dumps(row,ensure_ascii=False,indent=2)+"\n").encode()).hexdigest()

def main():
    doc=load(BASE/"protocol_freeze.json")
    for fn,h in doc["procedure_sha256"].items(): assert sha(BASE/fn)==h
    paths={"v2_stream_decoder":V2/"materials/build_materials.py","v1_splitter":V1/"build_sample.py",
           "public_normalizer":V1.parents[2]/"scripts/import_tau.py","pinned_ladder":PLAN/"tool_candidate_ladder.json"}
    for k,h in doc["dependencies_sha256"].items(): assert sha(paths[k])==h
    structure=load(BASE/"structure.json"); published=load(BASE/"evidence_for_admission.json")["rows"]
    assert structure["protocol_freeze_sha256"]==sha(BASE/"protocol_freeze.json")
    assert len(structure["rows"])==len(published)==47
    for s,p in zip(structure["rows"],published):
        assert p["audit_sha256"]==row_hash(s) and s["id"]==p["id"]
        for role in ("support","query"):
            field=role+"_trace_hashes"
            assert p[field]==s[field]
    assert load(BASE/"admission_summary.json")["status"]==build_status(published)
    diag=load(BASE/"call_linkage_diagnostic.json")
    assert diag["primary_sha256"]==sha(BASE/"structure.json")
    assert diag["freeze_sha256"]==sha(BASE/"linkage_protocol_freeze_v2.json")
    assert [d["id"] for d in diag["rows"]]==[d["id"] for d in structure["rows"]]
    print("47 candidate status records match the ladder, pre-contact procedures and schema; no formal content accessed.")

if __name__=="__main__":
    main()
