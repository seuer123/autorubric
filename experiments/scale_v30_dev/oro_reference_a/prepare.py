"""Freeze the v18 and v24 reference contract before reading any new episode."""
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def load(path):return json.loads(path.read_bytes())
def put(name,value):
    path=HERE/name
    raw=(json.dumps(value,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode()
    if path.exists():
        assert path.read_bytes()==raw, name
    else:
        path.write_bytes(raw)

def main():
    old=[EXP/r for r in ("scale_v18_dev/oro_prospective/protocol.json","scale_v24_dev/cross_source/shopping/protocol.json")]
    a,b=map(load,old)
    assert (a["endpoints"],a["policy"])==(b["endpoints"],b["policy"])
    put("protocol.json",{"endpoints":a["endpoints"],"policy":a["policy"],"inherited_reference":a["reference"],"allowed":"Only preassigned environment Query episodes, original native shopper text, delivered messages, executed calls and matched native receipts, exact selected role; source task objective only where present in eligible user dialogue.","scope":"First half of v30 fixed roster, no role replacements. Direct means signed native witness; scope_sensitive indicates a substantive interpretive limit; unavailable applies where required proof is missing. Order justification is not customer-facing delivery. Keep unsupported evidence ambiguous, check exact SKU, user instruction at time and receipt completeness. No other role, model output, private intent, grader or source official evaluation.","states":["satisfied","violated","unknown","not_applicable"],"strength":["direct","scope_sensitive","unavailable"],"sources":{p.relative_to(EXP).as_posix():sha(p) for p in old}})
    put("protocol.lock.json",{"files":{n:sha(HERE/n) for n in ["protocol.json","prepare.py"]}})
if __name__=="__main__":main()
