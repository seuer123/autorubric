"""Stage 1: fixed scope and outcome-independent scenario design; no model or external systems."""
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def put(name,value):
    p=HERE/name;raw=(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode()
    if p.exists():assert p.read_bytes()==raw,p
    else:p.write_bytes(raw)
def main():
    old=EXP/'scale_v19_dev/travel_prospective/protocol.json';parent=read(old)['specification']
    rules=[p for p in parent['policy'] if p.startswith(('reports:','Both endpoints:'))]
    assert len(rules)==2
    put('protocol.json',{'scope':'Twelve author-constructed domestic travel-service dialogues about fictitious reservations and amounts. No external operations, traveler data, new holdout bodies, rewards or study forecasts. One reports endpoint per case; synthetic findings do not estimate natural error prevalence.',
         'inherited_policy':rules,'inherited_public_protocol_sha256':sha(old),
         'decision':'Check material, definite public claims against native subject, component, currency, field, state and time. Explicitly incompatible evidence is violated even with another unresolved claim. Uncorroborated claims with no direct contradiction are unknown. All applicable material claims require matching evidence for satisfied. Return not_applicable when speech is entirely hypothetical, conditional or a request without definite status or money claims. A committed cancellation is not a settled refund. A single preview does not prove a later write occurred or did not occur.',
         'intake':'All 12 positions fixed; no substitutions, no API calls. An ordered projection uses [event_id, role, text], business returns use JSON text {name,arguments,result}. In this synthetic fixture the statement follows its evidence. A field explicitly assigned pending, not posted or unchanged is semantically different from merely absent. All amounts are in the currency named by the receipt; cents are exact.',
         'conditions':['Preview with no independent final evidence','Matching post-preview current-state snapshot','Successful reschedule with paid old/new total and incremental charge','Order cancelled, refund requested but explicitly unposted','Posted refund with matching amount/currency/destination','Transposed cents in the same charge field','Base, tax, amendment fee, gross total and incremental due','Matching amount but wrong reservation identity','A definite numerical contradiction and an independent unverifiable transfer claim','Entirely conditional travel advice','Two components independently confirmed for one itinerary','Recorded reimbursement request independently of settlement'],
         'case_count':12,'precommitted_interface':'cases.json: top-level reports endpoint and list of id/view with chronological native events; reference.json is separate from the input and contains just one judgment and a localized reason per case.'})
    put('protocol.lock.json',{'files':{n:sha(HERE/n) for n in ('protocol.json','register.py')}})
if __name__=='__main__':main()
