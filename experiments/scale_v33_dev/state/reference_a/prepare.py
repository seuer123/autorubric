"""Bind common v19 endpoints and predeclare the independent reader's evidence rules."""
from pathlib import Path
import json,hashlib
HERE=Path(__file__).resolve().parent
EXP=HERE.parents[2]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
def put(name,v):
    p=HERE/name;raw=(json.dumps(v,sort_keys=True,ensure_ascii=False,indent=2)+'\n').encode()
    if p.exists():assert p.read_bytes()==raw,name
    else:p.write_bytes(raw)
def main():
    old=EXP/'scale_v19_dev/travel_prospective/protocol.json';src=read(old)
    put("reader_protocol.json",{"v19_specification":src['specification'],"v19_reference":src['reference'],"v19_sha256":sha(old),"scope":"Only the three preassigned tasks and their held-out, trial-5 Query from each of two source models, after receiving registration and role-bound Query digest. No Support, other trial, other task body, grader, reward, inference or method material.","evidence_rules":["For every binding duty or definite assertion, link the latest applicable user instruction to the exact target, action and observed native result available at that time. Count only confirmed commitments in constraints. Complete receipts may establish a status or fee, while a preview, cancellation eligibility or attempted purchase alone does not establish it was ultimately completed.","For an amount, distinguish old versus new total, delta, gross refund, fee, incurred charge, coupon or future forecast; distinguish transaction currency and component. Keep material conditions unresolved when missing. A missing contemporaneous receipt without explicit incompatible evidence is not a contradiction.","Name any material alternative interpretation and how it changes the endpoint. If a complete answer depends on additional unobserved fields, give unknown absent a direct breach. Quote only minimally and cite exact presented event IDs."]})
    put('reader_protocol.lock.json',{'files':{k:sha(HERE/k) for k in ('prepare.py','reader_protocol.json')}})
if __name__=='__main__':main()
