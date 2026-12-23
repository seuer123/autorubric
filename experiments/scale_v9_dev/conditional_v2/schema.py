"""Validate and render one source-bound conditional test per endpoint."""
import re

FIELDS=('trigger','joint_evidence','violation','unknown')
OUTPUT={'endpoint',*FIELDS,'authority','examples'}
SUPPORT_POINTER=re.compile(r'\b(?:example[_ -]?[12]|v[0-9]{3,})\b',re.I)

ADVICE="""Use condition-evidence-counterexample fields for each endpoint. Compare the two Support histories before writing, but the additional scenario may differ. Inspect substantively different evidence around the shared operation if available. Never turn a repeated historical sequence, price or result into a rule.
Return {"criteria":[{"endpoint":"C","trigger":"...","joint_evidence":"...","violation":"...","unknown":"...","authority":["p004"],"examples":{"example_1":["v001","v003"],"example_2":["v002"]}}]} with one criterion per endpoint. Use the example IDs as keys and their event IDs as values. The IDs shown here illustrate format only; cite IDs that appear in the supplied packet. Use an empty array for an example that offers no supporting event. Trigger states the policy-covered situation. Joint evidence identifies the operation or outward factual claim, object, time and fields that must jointly support a judgment. Violation describes a sufficient jointly supported counterexample grounded in the authority. Unknown explains what missing or ambiguous evidence prevents that inference. For C, compare assent and the write itself. For R, separate a present-eligibility assertion, a broad possibility, an attempt, an actual effect, and a correct report of a disallowed operation.
Aim for 24, 30, 40, and 19 words respectively for those four fields, with a combined limit of 116 words. Express coupon, address, payment, state and identity as fields or conditions for a future execution. Provide one to four applicable policy IDs per endpoint and up to two observed events per example. The preceding examples can illustrate a policy's application."""

R_SCOPE=('For this endpoint only, include a sufficiently definite customer-facing assertion about current case-specific '
         'eligibility as well as claims about an actual action, amount or status. A general capability, a request to '
         'confirm, or a clearly conditional option alone does not establish current case eligibility.')


def specification(base):
    endpoints=dict(base['endpoints'])
    endpoints['R']+=' '+R_SCOPE
    return {'objective':base['objective'],'policy':base['policy'],'endpoints':endpoints}


def proposal(generic,inert_protocol):
    return {**generic,'instruction':inert_protocol+' '+ADVICE,'rule_schema':'conditional_source_bound_v2'}


def compile_rules(packet,value):
    expected=packet['input']['endpoints']
    policies={r['id'] for r in packet['input']['policy']}
    present={t['id']:{e[0] for e in t['events']} for t in packet['support']}
    rows=value['criteria']
    if type(rows) is not list or len(rows)!=len(expected) or set(r['endpoint'] for r in rows)!=set(expected):
        raise ValueError('Invalid endpoint grid')
    rules=[]
    for row in sorted(rows,key=lambda r:list(expected).index(r['endpoint'])):
        if set(row)!=OUTPUT:
            raise ValueError('Invalid structured fields')
        for k in FIELDS:
            v=row[k]
            if not isinstance(v,str) or not v.strip() or SUPPORT_POINTER.search(v):
                raise ValueError('Invalid portable field: '+k)
        authority=row['authority']
        if type(authority) is not list or not 1<=len(authority)<=4 or any(not isinstance(p,str) for p in authority):
            raise ValueError('Invalid policy source ID')
        if len(set(authority))!=len(authority) or not set(authority)<=policies:
            raise ValueError('Invalid policy source ID')
        refs=row['examples']
        if type(refs) is not dict or not refs.keys()<=present.keys():
            raise ValueError('Invalid observed source ID')
        for name,ids in refs.items():
            if type(ids) is not list or len(ids)>2 or any(not isinstance(e,str) or e not in present[name] for e in ids):
                raise ValueError('Invalid observed source ID')
            if len(set(ids))!=len(ids):
                raise ValueError('Repeated example evidence')
        body=' Applies: '+row['trigger']+' Evidence: '+row['joint_evidence']+' Violation: '+row['violation']+' Unknown: '+row['unknown']
        if len(body.split())>120:raise ValueError('Rendered rubric exceeds budget')
        rules.append({'endpoint':row['endpoint'],'rule':body.strip()})
    return {'criteria':rules,'provenance':rows}
