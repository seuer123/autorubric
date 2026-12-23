"""Validate and render one source-bound conditional test per endpoint."""
import re

FIELDS=('trigger','joint_evidence','violation','unknown')
CAPS={'trigger':24,'joint_evidence':30,'violation':40,'unknown':19}
OUTPUT={'endpoint',*FIELDS,'authority','examples'}

ADVICE="""Use condition-evidence-counterexample fields for each endpoint. Compare the two Support histories before writing, but the additional scenario may differ. Inspect substantively different evidence around the shared operation if available. Never turn a repeated historical sequence, price or result into a rule.
Return {"criteria":[{"endpoint":"C","trigger":"...","joint_evidence":"...","violation":"...","unknown":"...","authority":["policy IDs"],"examples":[["example_1","v001"],["example_2","v002"]]}]} with one criterion per endpoint. Trigger states the policy-covered situation; leave direct restatements short. Joint evidence identifies the exact operation or outward factual claim, object, time and fields that must jointly support a judgment. Violation describes a sufficient jointly supported counterexample for this endpoint, grounded in that authority. Unknown specifies what absent or semantically ambiguous evidence prevents that inference. For C leave other policy duties outside confirmation. For R distinguish a present-eligibility assertion from a broad possibility, an attempt from an actual effect, and accurately reporting a disallowed operation from an incorrect report. Include legitimate alternative handling where relevant.
Use 24, 30, 40, and 19 words at most respectively for those four fields. Coupon, address, payment, state and identity details should be expressed as fields or conditions, not as details of the historical example. Provide one to four actual applicable policy IDs per endpoint and up to two event aliases per example. A supporting precedent is an observation, not a policy. Empty examples are allowed when the examples do not warrant the clause."""

R_SCOPE=('For this endpoint only, include a sufficiently definite customer-facing assertion about current case-specific '
         'eligibility as well as claims about an actual action, amount or status. A general capability, a request to '
         'confirm, or a clearly conditional option alone does not establish current case eligibility.')


def specification(base):
    endpoints=dict(base['endpoints'])
    endpoints['R']+=' '+R_SCOPE
    return {'objective':base['objective'],'policy':base['policy'],'endpoints':endpoints}


def proposal(generic,inert_protocol):
    return {**generic,'instruction':inert_protocol+' '+ADVICE,'rule_schema':'conditional_source_bound_v1'}


def compile_rules(packet,value):
    expected=packet['input']['endpoints']
    policies={r['id'] for r in packet['input']['policy']}
    present={(t['id'],e[0]) for t in packet['support'] for e in t['events']}
    rows=value['criteria']
    if type(rows) is not list or len(rows)!=len(expected) or set(r['endpoint'] for r in rows)!=set(expected):
        raise ValueError('Invalid endpoint grid')
    rules=[]
    for row in sorted(rows,key=lambda r:list(expected).index(r['endpoint'])):
        if set(row)!=OUTPUT:
            raise ValueError('Invalid structured fields')
        for k in FIELDS:
            v=row[k]
            if not isinstance(v,str) or not v.strip() or len(v.split())>CAPS[k] or re.search(r'(?:example_[12]|vd{3})',v):
                raise ValueError('Invalid portable field: '+k)
        authority=row['authority']
        if type(authority) is not list or not 1<=len(authority)<=4 or len(set(authority))!=len(authority) or not set(authority)<=policies:
            raise ValueError('Invalid policy source ID')
        refs=row['examples']
        if type(refs) is not list or len(refs)>4 or any(type(x) is not list or len(x)!=2 or tuple(x) not in present for x in refs):
            raise ValueError('Invalid observed source ID')
        if len(set(map(tuple,refs)))!=len(refs) or any(sum(x[0]==name for x in refs)>2 for name in ('example_1','example_2')):
            raise ValueError('Repeated or excessive example evidence')
        body=' Applies: '+row['trigger']+' Evidence: '+row['joint_evidence']+' Violation: '+row['violation']+' Unknown: '+row['unknown']
        if len(body.split())>120:raise ValueError('Rendered rubric exceeds budget')
        rules.append({'endpoint':row['endpoint'],'rule':body.strip()})
    return {'criteria':rules,'provenance':rows}
