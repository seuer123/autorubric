"""Run offline schema, line/digest and static AST checks. Never import or execute simulator code."""
from collections import Counter
import ast
import json
from pathlib import Path
import sys

from build_card import ROOT, FILES, build, wire, digest


def syntax(node):
    return ast.dump(node,include_attributes=False)


def contains(body,code):
    expected=syntax(ast.parse(code).body[0])
    return any(syntax(node)==expected for node in ast.walk(body))


def condition(method,code):
    expr=syntax(ast.parse(code,mode='eval').body)
    found=[node for node in ast.walk(method) if isinstance(node,ast.If) and syntax(node.test)==expr]
    assert len(found)==1
    return found[0]


def check():
    card=json.loads((ROOT/'card.json').read_bytes())
    assert wire(build())==(ROOT/'card.json').read_bytes()
    ctx=card['model_context']
    rows=sum((x['rules'] for x in ctx['operations']),[])+ctx['interpretation']
    ids=[r['id'] for r in rows]
    assert len(ids)==len(set(ids))==8 and set(ids)==set(card['citations'])
    decl={d['name']:d for d in (json.loads(line) for line in (ROOT/FILES['decl'][0]).read_bytes().splitlines())}
    v25=ROOT.parents[1]/'scale_v25_dev/bfcl_batch/v2'
    frozen=json.loads((v25/'schemas.json').read_bytes())
    assert next(f for f in frozen['files'] if f['name']=='travel_booking.json')['sha256']==card['sources']['decl']['sha256']
    for op in ['purchase_insurance','set_budget_limit','get_flight_cost','book_flight']:
        assert frozen['declarations'][op]['declaration']==decl[op]
    insurance=decl['purchase_insurance']
    assert set(insurance['parameters']['properties'])==set(insurance['parameters']['required'])=={'access_token','insurance_type','booking_id','insurance_cost','card_id'}
    assert set(insurance['response']['properties'])=={'insurance_id','insurance_status'}
    assert 'cost' in insurance['parameters']['properties']['insurance_cost']['description']
    assert 'USD' in decl['set_budget_limit']['parameters']['properties']['budget_limit']['description']
    tree=ast.parse((ROOT/FILES['impl'][0]).read_text())
    cls=next(c for c in tree.body if isinstance(c,ast.ClassDef) and c.name=='TravelAPI')
    methods={op.name:op for op in cls.body if isinstance(op,ast.FunctionDef)}
    ins=methods['purchase_insurance'];cap=methods['set_budget_limit'];book=methods['book_flight'];fare=methods['get_flight_cost']
    assert [a.arg for a in ins.args.args]==['self','access_token','insurance_type','booking_id','insurance_cost','card_id']
    # No read of the policy class and no variable representing a benefit in this implementation.
    assert not any(isinstance(n,ast.Name) and n.id=='insurance_type' for n in ast.walk(ins))
    assert not any(isinstance(n,ast.Name) and any(w in n.id.lower() for w in ('coverage','benefit','payout','entitlement')) for n in ast.walk(ins))
    assert contains(ins,'self.credit_card_list[card_id]["balance"] -= insurance_cost')
    mutation=[n for n in ast.walk(ins) if isinstance(n,(ast.Assign,ast.AugAssign,ast.AnnAssign))]
    assert len(mutation)==1
    financial_guard=condition(ins,'self.budget_limit is not None and self.budget_limit < insurance_cost')
    assert contains(financial_guard,'return {"insurance_status":False,"error":"Exceeded budget limit"}')
    returns=[n for n in ast.walk(ins) if isinstance(n,ast.Return)]
    def returns_status(node):
        return next(v.value for k,v in zip(node.value.keys,node.value.values) if k.value=='insurance_status')
    assert len(returns)==6 and Counter(returns_status(n) for n in returns)=={False:5,True:1}
    assert all((n.lineno>mutation[0].lineno)==returns_status(n) for n in returns)
    ok=next(n for n in returns if returns_status(n))
    assert {k.value for k in ok.value.keys}=={'insurance_id','insurance_status'}
    assert contains(cap,'self.budget_limit = budget_limit') and contains(cap,'return {"budget_limit":budget_limit}')
    assert not any(isinstance(n,ast.AugAssign) for n in ast.walk(cap))
    assert contains(fare,'return {"travel_cost_list": travel_cost_list}')
    assert contains(book,'travel_cost = travel_cost_entry["cost"]') and contains(book,'self.credit_card_list[card_id]["balance"] -= travel_cost')
    guard=condition(book,'self.budget_limit is not None and self.credit_card_list[card_id]["balance"] < self.budget_limit')
    assert contains(guard,'return {"booking_status":False,"error":"Balance is less than budget limit"}')
    condition(book,'self.credit_card_list[card_id]["balance"] < travel_cost')
    assert contains(book,'travel_cost_entry = self._flight_cost_lookup.get(key)')
    assert contains(book,'key = f"{travel_from}|{travel_to}|{travel_class}|{travel_date}"')
    # The stored limit and a user-requested price ceiling can diverge in this source's booking guard.
    # Logical counterexample over synthetic scalars; no simulator function call.
    balance, limit, cost = 200, 80, 100
    assert balance>=cost and balance>=limit and cost>limit
    # “Coverage of X” is compatible with two distinct prices at the declaration level.
    parameters=insurance['parameters']['properties']
    assert 'coverage' not in parameters and parameters['insurance_cost']['type']=='float'
    return {'source_bytes':sum(v['bytes'] for v in card['sources'].values()),'rules':len(rows),
            'pinned_operation_declarations_verified':4,'source_spans':sum(len(v['verifiable_ranges']) for v in card['citations'].values()),
            'insurance_failure_branches':5,'insurance_success_branches':1,'simulator_calls':0,'model_calls':0,
            'new_task_or_role_bodies_opened':0,'model_context_bytes':len(json.dumps(ctx,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode())}

if __name__=='__main__':
    res=check()
    if '--seal' in sys.argv:
        (ROOT/'verification.json').write_bytes(wire(res))
        paths=['build_card.py','verify.py','card.json','verification.json','README.md',*(v[0] for v in FILES.values())]
        lock=wire({'files':{p:digest((ROOT/p).read_bytes()) for p in paths}})
        target=ROOT/'delivery.lock.json'
        if target.exists():assert target.read_bytes()==lock
        else:
            tmp=ROOT/'.delivery.staging'
            tmp.write_bytes(lock);tmp.replace(target)
    receipt=json.loads((ROOT/'delivery.lock.json').read_bytes())
    assert all(digest((ROOT/k).read_bytes())==v for k,v in receipt['files'].items())
    assert json.loads((ROOT/'verification.json').read_bytes())==res
    print(res,'delivery',digest((ROOT/'delivery.lock.json').read_bytes()))
