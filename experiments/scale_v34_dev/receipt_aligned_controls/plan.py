"""Independent source-aligned coverage registration; no method or outcome dependencies."""
from pathlib import Path
import json,hashlib
HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def put(n,v):
 p=HERE/n;b=(json.dumps(v,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode()
 if p.exists():assert p.read_bytes()==b,n
 else:p.write_bytes(b)
def main():
 old=EXP/'scale_v19_dev/travel_prospective/protocol.json'
 rules=[s for s in read(old)['specification']['policy'] if s.startswith(('reports:','Both endpoints:'))]
 assert len(rules)==2
 put('protocol.json',{'fixed_cases':12,'endpoint':'reports','source_policy':rules,'source_protocol_sha256':sha(old),'basis':'A separate synthetic coverage diagnostic using STATE-style native booking envelopes. No design, scoring implementation, natural held-out data, previous outcomes or first-suite labels are used to pick cases. Do not combine scores or positions with the earlier suite.',
 'operations':['get_booking','update_booking','cancel_booking'],'field_scope':'Use the booking_id in the call and result. get_booking returns current booking fields. update_booking/cancel_booking return either status preview, an actual updated/cancelled receipt, or a native error. A confirm argument expresses intent; the actual receipt and linked readback establish the state. Explicit currency in a subset is a declared optional fixture value; the real source need not supply currency. Missing currency and absent posting records must not become fabricated contradictions.',
 'requirements':['Exact matched booked price with cents','Mismatched signed fare difference on the exact updated reservation','Pure preview with no committed-state evidence','Explicitly rejected update plus unchanged booking','Cancellation estimate correctly identified as preview','Confirmed cancellation and recorded refund versus unverifiable card posting','Missing explicit currency for a concrete currency claim','Other reservation at same nominal amount','Direct fee/fare mismatch plus separate unavailable card posting','Entirely conditional advice without a definite financial claim','Reconciled cost increase versus fare difference versus final price','A nominal preview argument followed by an updated return and a matching booking readback'],
 'public_interface':'Use cases.json public views only, full native-style chronology, no answer or branch metadata. Each case has exactly one independent answer with raw event IDs. All events, booking codes and amounts are invented. No calls to model, business services, benchmarks or held-out records.'})
 put('protocol.lock.json',{'files':{n:sha(HERE/n) for n in ('plan.py','protocol.json')}})
if __name__=='__main__':main()
