"""Recompute generation-only diagnostics. No link or reader for scores or references."""
from collections import Counter
import hashlib
from itertools import combinations
import json
from pathlib import Path
import re
import sys

OUT=Path(__file__).resolve().parent
STUDY=OUT.parent/'study'
REPO=OUT.parents[3]
P=json.loads((OUT/'scope.json').read_text());ARMS=P['arms'];EPS=P['endpoints']
def get(p):return json.loads(p.read_bytes())
def hashbytes(b):return hashlib.sha256(b).hexdigest()
def sha(p):return hashbytes(p.read_bytes())
def compact(x):return json.dumps(x,ensure_ascii=False,separators=(',',':')).encode()
def word_summary(xs):
    xs=sorted(xs)
    return {'min':min(xs),'median':(xs[(len(xs)-1)//2]+xs[len(xs)//2])/2,'max':max(xs),'exceed_120':sum(x>120 for x in xs)}
def costs(series):
    a=[r for records in series for r in records];u=Counter()
    for r in a:u.update({k:v for k,v in r.get('usage',{}).items() if isinstance(v,int)})
    return {'attempts':len(a),'ok':sum(r['status']=='ok' for r in a),'failed':sum(r['status']=='failed' for r in a),
            'missing_usage':sum(not bool(r.get('usage')) for r in a),'usage':dict(u),
            'uncached_input_tokens':u['input_tokens']-u['cached_input_tokens']}
def compute():
    lock=STUDY/'generation.lock.json'
    if not lock.is_file():raise RuntimeError('Awaiting generation lock')
    generated=get(lock)['files'];design_path=STUDY/'design.lock.json'
    assert sha(design_path)==generated[str(design_path.relative_to(REPO))]
    design=get(design_path)['files']
    def locked(p,expected):
        assert sha(p)==expected[str(p.relative_to(REPO))]
        return get(p)
    index=locked(STUDY/'gen_index.json',design);selection=locked(STUDY/'selection.json',design)
    assert len(index)==18
    evidence={};receipts={};rows=[]
    for task,by_arm in sorted(index.items()):
        assert set(ARMS)<=set(by_arm)
        for arm in ARMS:
            h=by_arm[arm]
            if h not in evidence:
                inp=locked(STUDY/'gen_inputs'/(h+'.json'),design)
                out=locked(STUDY/'gen_outputs'/(h+'.json'),generated)
                assert hashbytes(compact(inp))==out['packet_sha256']==h and not out['tool_events']
                refs={x['id'].lower() for x in inp['input']['policy']}
                assert refs
                checked={}
                for obj in out['output']['criteria']:
                    rule=obj['rule'];ep=obj['endpoint'];assert ep in EPS
                    handles=sorted(set(s.lower() for s in re.findall(r'(?<![A-Za-z0-9_])p\d+(?![A-Za-z0-9_])',rule,re.I)))
                    checked[ep]={'rule':rule,'rule_sha256':hashbytes(rule.encode()),'words':len(rule.split()),
                                 'explicit_policy_ids':handles,'valid_ids':sorted(set(handles)&refs),'invalid_ids':sorted(set(handles)-refs)}
                assert set(checked)==set(EPS)
                evidence[h]={'rule':checked,'policy_count':len(refs),'input':inp}
                rec=sorted((STUDY/'attempts/gen'/h).glob('*.json'));receipts[h]=[locked(p,generated) for p in rec]
                assert receipts[h] and receipts[h][-1]['status']=='ok'
            rows.append({'task':task,'arm':arm,'input_sha256':h,'criteria':{ep:{k:v for k,v in x.items() if k!='rule'} for ep,x in evidence[h]['rule'].items()}})
    comparisons={}
    for a,b in combinations(ARMS,2):
        detail=[]
        for t,by_arm in sorted(index.items()):
            ha,hb=by_arm[a],by_arm[b];ra=evidence[ha]['rule'];rb=evidence[hb]['rule']
            pa,pb=evidence[ha]['input'],evidence[hb]['input']
            detail.append({'task':t,'exact_same_input':ha==hb,'same_objective_policy_endpoints':pa['input']==pb['input'],
                           'same_selected_support_bytes':pa.get('support')==pb.get('support'),
                           'same_instruction':pa['instruction']==pb['instruction'],'same_observation_index':pa.get('observation_index')==pb.get('observation_index'),
                           'exact_same_C':ra['C']['rule']==rb['C']['rule'],'exact_same_R':ra['R']['rule']==rb['R']['rule']})
        comparisons[a+'__'+b]={'per_task':detail,'totals':{k:sum(r[k] for r in detail) for k in detail[0] if k!='task'}}
    stats={}
    for arm in ARMS:
        stats[arm]={}
        for ep in EPS:
            take=[r['criteria'][ep] for r in rows if r['arm']==arm]
            stats[arm][ep]={'rubrics':len(take),'words':word_summary([x['words'] for x in take]),
                            'with_explicit_valid_id':sum(bool(x['valid_ids']) for x in take),
                            'with_invalid_id':sum(bool(x['invalid_ids']) for x in take),
                            'valid_distinct_id_mentions_summed_per_rule':sum(len(x['valid_ids']) for x in take)}
    report={'generation_lock_sha256':sha(lock),'design_lock_sha256':sha(design_path),'generation_index_sha256':sha(STUDY/'gen_index.json'),
            'selection_metadata_sha256':sha(STUDY/'selection.json'),'selected_arms':ARMS,'tasks':len(index),'logical_generation_positions':len(rows),
            'distinct_inputs':len(evidence),'selection_reason_counts':dict(Counter(r['reason'] for r in selection.values())),
            'observation_index_attached':{a:sum('observation_index' in evidence[v[a]]['input'] for v in index.values()) for a in ARMS},
            'distinct_exact_rules':{ep:len({x['rule'][ep]['rule'] for x in evidence.values()}) for ep in EPS},
            'comparisons':comparisons,'word_and_reference_audit':stats,'per_position':rows,'physical_cost_union_of_three_arms':costs(receipts.values()),
            'virtual_cost_per_arm':{arm:costs([receipts[v[arm]] for v in index.values()]) for arm in ARMS}}
    return report,evidence
if __name__=='__main__':
    d,_=compute();text=json.dumps(d,ensure_ascii=False,indent=2)+'\n';p=OUT/'report.json'
    if '--check' in sys.argv:assert p.read_text()==text;print('Verified frozen generation inputs, accepted rubrics, selections, and known attempt usage.')
    else:p.write_text(text)
