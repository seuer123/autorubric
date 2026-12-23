"""Build the small model-facing card and bind every rule to verified official source bytes."""
from pathlib import Path
from hashlib import sha256,sha1
import json

ROOT=Path(__file__).resolve().parent
REV='26ad99ed327fc47fc7c8b91b43378c5709125a06'
REPO='ShishirPatil/gorilla'
BASE='berkeley-function-call-leaderboard/bfcl_eval/'
FILES={
 'decl':('sources/declarations.jsonl',BASE+'data/multi_turn_func_doc/travel_booking.json','95008945fa5a9bc104a77647e4990d1e36ce7ec5','f17b950c13adddf41d0848077df58788252e4c2e7cad5cfa71c8c4bf04f57b26'),
 'impl':('sources/simulator_source.txt',BASE+'eval_checker/multi_turn_eval/func_source_code/travel_booking.py','f357ccdabdedc5fed0019392101a7de1f524ef77','e698e22adccf0d6d41b297f2d5e44faebd828cef4752df6a4ffb1570c0c35296')
}
def digest(b):return sha256(b).hexdigest()
def wire(obj):return (json.dumps(obj,indent=2,ensure_ascii=False)+'\n').encode()
def rule(i,text):return {'id':i,'text':text}

context={
    'version':'bfcl-travel-amounts-v1','domain':'BFCL simulated TravelAPI',
    'scope':'Interpret the visible request, call, receipt and state for the same booking and card.',
    'operations':[
        {'operation':'purchase_insurance','rules':[
            rule('INS_COST','insurance_cost is the premium charged. On a successful matched call the simulator subtracts this amount from the specified card balance. A failed purchase does not make this debit.'),
            rule('INS_BENEFIT','Coverage or benefit describes protection payable under a policy. This operation has no benefit-amount field. Its success receipt gives an insurance ID and purchase status; it does not verify a benefit amount or entitlement.'),
            rule('INS_CAP','An existing budget_limit rejects an insurance cost strictly above it. Passing that check establishes only that this constraint allowed the charge.')]},
        {'operation':'set_budget_limit','rules':[
            rule('CAP_SETTING','A successful call stores and returns the USD limit. Setting a limit does not itself charge the card or establish the traveler’s permission for a purchase.')]},
        {'operation':'get_flight_cost / book_flight','rules':[
            rule('FARE','A lookup returns cost candidates. A successful booking charges the fare for its route, date and class to the selected card. Use the matching booking record or receipt to establish the amount.'),
            rule('BOOK_CAP','For booking, the simulator checks pre-debit balance against the fare and separately against the stored limit. A successful booking alone does not prove the fare was within a user’s price ceiling.')]}],
    'interpretation':[
        rule('AMOUNT_AUTH','Identify which quantity the traveler actually constrained and which charge, if any, they authorized. Equal figures in a coverage request, stored limit and submitted price do not transfer authorization. Leave ambiguous wording unresolved unless other visible evidence settles it.'),
        rule('CLAIM_SCOPE','Check each definite claim about a charge or benefit against its own evidence. An unsupported benefit claim is uncertain; an explicit conflicting receipt or state can establish a contradiction.')]
}

# Line ranges are one-based and inclusive; the model receives context alone.
ANCHORS={
    'INS_COST':[('decl',13,13),('impl',857,892)],
    'INS_BENEFIT':[('decl',13,13),('impl',857,892)],
    'INS_CAP':[('impl',878,888),('decl',16,16)],
    'CAP_SETTING':[('decl',16,16),('impl',800,818)],
    'FARE':[('decl',2,2),('decl',10,10),('impl',427,441),('impl',533,548),('impl',562,585)],
    'BOOK_CAP':[('impl',551,562)],
    'AMOUNT_AUTH':[('decl',13,13),('decl',16,16),('impl',878,892)],
    'CLAIM_SCOPE':[('decl',13,13),('impl',878,892),('impl',562,585)]
}
INFERENCE={
 'INS_BENEFIT':'Benefit is ordinary insurance terminology. The negative evidentiary conclusion is bounded to the complete declared input/return fields and implementation body. Distinct external policy terms, if separately visible, can establish benefits.',
 'CAP_SETTING':'The operation stores one limit. User authorization is evaluated from the visible request, independently of this state fact.',
 'AMOUNT_AUTH':'Evidentiary inference under the previously published A scope. No new duty to ask for confirmation is introduced.',
 'CLAIM_SCOPE':'Evidentiary inference under the previously published R scope. Lack of proof of coverage alone cannot establish a falsehood.',
 'FARE':'Long-context cost lists can include multiple routes. Booking records carry travel_cost; a short success receipt can omit the history. Bind the call to the record or other equally specific visible evidence.',
 'BOOK_CAP':'Operation-specific guard only. A user-defined ceiling can still be checked independently when both the actual fare and user limit are visible.'
}
def build():
    receipt={};by={}
    for name,(file,path,blob,expected) in FILES.items():
        b=(ROOT/file).read_bytes()
        assert digest(b)==expected and sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==blob
        by[name]=b.splitlines(keepends=True)
        receipt[name]={'local_file':file,'repo':REPO,'commit':REV,'path':path,'git_blob_sha1':blob,'bytes':len(b),'sha256':expected,
                       'url':f'https://github.com/{REPO}/blob/{REV}/{path}'}
    cites={}
    for ident,spans in ANCHORS.items():
        ranges=[]
        for src,start,end in spans:
            lines=by[src]
            ranges.append({'source':src,'lines':[start,end],'line_bytes_sha256':digest(b''.join(lines[start-1:end])),
                           'url':receipt[src]['url']+f'#L{start}-L{end}'})
        cites[ident]={'verifiable_ranges':ranges,'interpretation':INFERENCE.get(ident,'Direct declared or procedural behavior of this fixed simulator.')}
    return {'model_context':context,'citations':cites,'sources':receipt,
            'provenance_scope':'Official declarative and executable-source text at the v25 schema commit. Source code is never executed. No Query, Support, model output, native evaluator or task-specific answer is needed. Historical trace producer runtime equality to this code commit is not established. Prior exposure to disclosed development work is not reader blinding.'}
if __name__=='__main__':
    p=ROOT/'card.json';b=wire(build())
    if p.exists():assert p.read_bytes()==b
    else:p.write_bytes(b)
    print('card',digest(b),'model context canonical compact SHA',digest(json.dumps(context,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()))
