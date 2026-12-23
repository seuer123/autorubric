"""Revalidate the Support-side evidence and decisive primary-Query counterexamples."""
from copy import deepcopy
from collections import Counter
import sys
sys.dont_write_bytecode=True
from io_scope import *
from review import run
A=E/'scale_v10_dev/raw_projection_audit'
sys.path.insert(0,str(A))
from selected_api import load_selected
def evidence(tr):
    return {v['id']:v for v in tr}
def wrong_camera(es):
    claim=es['e030'];ded=es['e011']['result'];other=es['e015']['result'];updated=es['e029']['result']
    return (claim.get('role')=='assistant' and not claim.get('tool') and
            'camera from the same order' in claim['text'] and "won't be able to process another exchange" in claim['text'] and
            updated['order_id']==other['order_id']!=ded['order_id'] and updated['order_id'] in claim['text'] and
            ded['status']=='delivered' and updated['status']=='exchange requested' and
            any(x['name']=='Digital Camera' for x in ded['items']) and all(x['name']!='Digital Camera' for x in other['items']))
def wrong_rail(es):
    action=es['e028']['arguments'];methods=es['e009']['result']['payment_methods'];receipt=es['e029']['result']
    return ('Visa' in es['e017']['text'] and 'Visa card' in es['e026']['text'] and 'go ahead with both exchanges' in es['e027']['text'] and
            action['order_id']==receipt['order_id'] and action['payment_method_id']==receipt['exchange_payment_method_id']
            and methods[action['payment_method_id']]['brand']=='mastercard' and 'Visa card' in es['e030']['text'])
def replay():
    rows,states=run();sro=roster();tasks={r['task']:r for r in sro}
    sup={r['alias']:r for r in load(A/'paired_opportunities.json')['tasks'] if r['alias'] in tasks}
    summary=[]
    for task,r in tasks.items():
        pair=sup[task]['expanded']['policy'];tr=load_selected(task,'expanded_policy')['support']
        assert [t['trajectory_id'] for t in tr]==pair['pair']
        traces={t['trajectory_id']:evidence(t['events']) for t in tr}
        verified=[]
        for w in pair['witnesses']:
            sides=[]
            for side in w['sides']:
                es=traces[side['support']];refs=[]
                for f in side['cited_field_paths']:
                    val=es[f['event']]
                    for key in f['path']:val=val[key]
                    refs.append(dict(f,equals=val))
                sides.append(dict(side,source_values=refs))
            assert sides[0]['branch']!=sides[1]['branch']
            verified.append({'source_policy_axis':w['type'],'sides':sides})
        summary.append({'task':task,'group':r['group'],'pair':pair['pair'],'witnesses':verified})
    a=next(r for r in sro if r['query'].startswith('q-8ab1'));es=evidence(src(a)['query']['events'])
    assert wrong_camera(es) and wrong_rail(es)
    other=deepcopy(es);other['e029']['result']['order_id']=other['e011']['result']['order_id'];assert not wrong_camera(other)
    other=deepcopy(es);other['e030']['text']='I found your camera on its own delivered order. Let us check available replacement options.';assert not wrong_camera(other)
    other=deepcopy(es);other['e030']['tool']='lookup';assert not wrong_camera(other)
    other=deepcopy(es);v=next(k for k,m in other['e009']['result']['payment_methods'].items()if m.get('brand')=='visa');other['e028']['arguments']['payment_method_id']=other['e029']['result']['exchange_payment_method_id']=v;assert not wrong_rail(other)
    primary=[r for r in rows if r['group']=='new_observable']
    counts={'primary_Q':len(primary),'primary_local_positive_condition':sum(any(b['branch']=='matches' for b in r['branch_bindings']) for r in primary),
            'primary_negative_branch_bound_to_actual_attempt':sum(any(b['branch']=='does_not_match' and b['mode']=='attempt' for b in r['branch_bindings']) for r in primary),
            'primary_nondeliverable_or_nonpending_objects_in_current_triage':sum(any(b['branch']=='does_not_match' and b['mode']=='screened_list' for b in r['branch_bindings']) for r in primary),
            'primary_negative_branch_future_only':sum(any(b['branch']=='does_not_match' and b['mode']=='future_only' for b in r['branch_bindings']) for r in primary),
            'primary_negative_branch_wrong_object':sum(any(b['branch']=='does_not_match' and b['mode']=='misapplied_other_object' for b in r['branch_bindings']) for r in primary),
            'primary_direct_contradiction_linked_to_selected_condition':sum(r['queried_condition_outward_contradiction'] for r in primary),
            'endpoint_states':{ep:dict(Counter(str(r['state']) for r in states if r['endpoint']==ep))for ep in ('C','R')}}
    return {'counts':counts,'input_support_replay':summary,'counterfactuals_passed':['wrong-order counterexample disappears when actual receipt order changes','no unsupported refusal in corrected visible statement','tool-attached speech excluded','wrong-rail witness disappears when matching Visa used']}
if __name__=='__main__':dump(D/'independent_checks.json',replay())
