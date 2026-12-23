"""Recompute every old-18 pair on Support data; independently replay the winning evidence."""
from collections import Counter,defaultdict
from hashlib import sha256
from pathlib import Path
from itertools import combinations
import json
import sys
sys.dont_write_bytecode=True
from selector import select_pair
HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
GEN=EXP/'scale_v3_dev/next_cohort/generation'
INDEX=EXP/'scale_v9_dev/conditional/selection.json'
def load(p):return json.loads(p.read_bytes())
def h(p):return sha256(p.read_bytes()).hexdigest()
def txt(v):return json.dumps(v,indent=2,ensure_ascii=False)+'\n'
def value(e,path):
    for k in path:e=e[k]
    return e
def validate_anchor(events,anchor):
    e=events[anchor['event']][1];actual=value(e,anchor['path'])
    if 'value' in anchor:assert type(actual)==type(anchor['value']) and actual==anchor['value']
    elif 'length' in anchor:assert len(actual)==anchor['length']
    else:assert e['role']==anchor['speaker'] and not e.get('tool') and anchor['quote'] in actual
def validate_witness(material,w):
    l,r=w['left'],w['right'];assert [l[k]for k in ('endpoint','clause','workflow','axis')]==[r[k]for k in ('endpoint','clause','workflow','axis')]
    assert l['branch']!=r['branch'] and l['support']!=r['support']
    assert w['object_shared_between_histories']==(l['object_field']==r['object_field'] and l['object']==r['object'])
    total=0
    for a in (l,r):
        assert any((p['id'],p['text'])==(a['clause']['id'],a['clause']['text']) for p in material['policy'])
        events=next(s['events']for s in material['support_pool']if s['trajectory_id']==a['support'])
        ev={e['id']:(i,e) for i,e in enumerate(events)}
        i,act=ev[a['attempt']];j,rec=ev[a['receipt']];assert j==i+1 and act['role']=='assistant' and rec['role']=='tool' and act['tool']==rec['tool']
        k=a['object_field'];oid=a['object'];assert act['arguments'][k]==oid
        if isinstance(rec['result'],dict):assert rec['result'][k]==oid
        else:assert isinstance(rec['result'],str) and rec['result'].lower().startswith('error:')
        for f in a['facts']:validate_anchor(ev,f);total+=1
        if a['outward_workflow_mention']:
            validate_anchor(ev,a['outward_workflow_mention']);assert a['outward_workflow_mention']['speaker']=='assistant'
        # Separate predicate reconstruction for all empirical winners. Every state must come from an
        # atomic object snapshot and be as-of the action (or its read reply).
        evidence={f['path'][-1]:f for f in a['facts'] if len(f['path'])==2 and f['path'][0]=='result'}
        def prior(field):
            f=evidence[field];z,source=ev[f['event']]
            assert source['result'][k]==oid and source['role']=='tool'
            assert z<i or (a['mode']=='contextual_read' and z==j)
            call=events[z-1];assert call['role']=='assistant' and call['tool']==source['tool'] and call['arguments'][k]==oid
            return source['result'][field]
        if a['axis']=='business_cabin_exception':
            assert a['workflow']=='cancel_flight' and 'business flights can always be cancelled' in a['clause']['text']
            assert a['branch']==('business' if prior('cabin')=='business' else 'nonbusiness')
        elif a['axis']=='insurance_premise_nonbusiness':
            assert a['workflow']=='cancel_flight' and prior('cabin') in ('economy','basic_economy','basic economy')
            assert 'only if travel insurance is bought' in a['clause']['text'] and a['branch']==prior('insurance')
        elif a['axis']=='required_pre_action_status':
            status=prior('status');required={'return_items':'delivered','modify_address':'pending'}[a['workflow']]
            assert required in a['clause']['text'] and a['branch']==('matches' if status==required else 'does_not_match')
        else:raise AssertionError('additional empirical winner needs transparent replay predicate')
    return total

def run():
    # The parent-authorized input is an 8S selection-only registry; import coverage IDs only.
    coverage={k:v['coverage'] for k,v in load(INDEX).items()}
    plan=load(HERE/'plan.json');lock=load(HERE/'mechanism.lock.json')
    for n,s in lock['files'].items():assert h(HERE/n)==s
    for n,s in plan['inputs'].items():assert h(EXP/n)==s
    rows=[];by_pair_count=0;anchor_count=0
    for f in sorted(GEN.glob('*.json')):
        m=load(f);task=m['task_id'];ids=sorted(s['trajectory_id']for s in m['support_pool']);assert len(ids)==8
        actual=select_pair(m,coverage[task])
        asserts=0
        for w in actual['witnesses']:asserts+=validate_witness(m,w)
        anchor_count+=asserts
        pairs=list(combinations(ids,2));matrix=[]
        for a,b in pairs:
            replay=select_pair(m,[a,b]);assert replay['rank']==actual['rank']
            changed=replay['selected']!=[a,b]
            assert changed==(replay['rank']>replay['coverage_rank']) and (not changed or replay['rank'][0]>0)
            matrix.append({'pair':[a,b],'rank':replay['coverage_rank']})
        by_pair_count+=len(matrix)
        perm=dict(m,support_pool=list(reversed(m['support_pool'])))
        assert select_pair(perm,coverage[task])==actual
        rows.append({'task':task,'generation_sha256':h(f),'trace_ids':ids,'coverage_pair':coverage[task],
                     'actual_result':actual,'full_input_pair_scores':matrix,
                     'pairs_with_contrast':sum(v['rank'][0]>0 for v in matrix),'replayed_source_anchors':asserts})
    assert len(rows)==len(coverage)==18
    changes={r['task'] for r in rows if r['actual_result']['changed']}
    assert changes=={'tau-airline-34','tau-airline-47','tau-retail-101'}
    summary={'old_generation_packets':len(rows),'support_histories':sum(len(r['trace_ids'])for r in rows),'pair_scores':by_pair_count,
             'total_positive_pairs':sum(r['pairs_with_contrast']for r in rows),
             'tasks_with_contrast':sum(bool(r['actual_result']['rank'][0]) for r in rows),
             'actual_coverage_replacements':len(changes),'coverage_kept_with_equal_evidence':sum(not r['actual_result']['changed'] and bool(r['actual_result']['rank'][0]) for r in rows),
             'coverage_kept_without_contrast':sum(not r['actual_result']['rank'][0]for r in rows),
             'cross_object_replacements':sum(r['actual_result']['changed'] and all(not w['object_shared_between_histories']for w in r['actual_result']['witnesses']) for r in rows),
             'replayed_source_anchors_in_actual_winners':anchor_count,'outcome_reference_prediction_query_reads':0,
             'coverage_id_registry_sha256':h(INDEX),'query_or_endpoint_scores':0}
    return rows,summary
if __name__=='__main__':
    rows,summary=run()
    for fn,v in [('audit_rows.json',rows),('audit_summary.json',summary)]:
        if '--verify' in sys.argv:assert (HERE/fn).read_text()==txt(v)
        else:(HERE/fn).write_text(txt(v))
    print(json.dumps(summary))
