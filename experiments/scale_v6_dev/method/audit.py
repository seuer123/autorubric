"""Independent field-path and provenance checks over published generation examples."""
from collections import Counter
from decimal import Decimal
import re
from pathlib import Path
import sys

RUN=Path(__file__).resolve().parent;EXP=RUN.parents[1];REPO=EXP.parent
sys.path.insert(0,str(EXP/'scale_v1'))
from study_io import key,load,packed,save,sha

def need(ok,tag):
    if not ok:raise ValueError(tag)

def read_path(event,path):
    parts=re.findall(r'(?:^|\.)([A-Za-z][A-Za-z0-9_]*)|\[(\d+)\]',path)
    spelling='';root=event
    for name,index in parts:
        if name:
            spelling+=('.' if spelling else '')+name;root=root[name]
        else:
            spelling+='['+index+']';root=root[int(index)]
    need(spelling==path,'invalid field syntax')
    return root

def narrow(value,limit=70):
    if isinstance(value,list):return {'count':len(value),'first_values':[narrow(x,45)for x in value[:3]]}
    s=str(value);return s if len(s)<=limit else s[:limit]+' […]'

def audit():
    for tag in ('method','design','generation','evaluation_inputs','predictions'):
        for filename,h in load(RUN/(tag+'.lock.json'))['files'].items():need(sha(REPO/filename)==h,'frozen file changed')
    gens=load(RUN/'gen_index.json');selected=load(RUN/'selection.json');out=Counter();sizes=[]
    for t,grid in gens.items():
        cp=load(RUN/'gen_inputs'/(grid['reconcile_evidence']+'.json'))
        direct=load(RUN/'gen_inputs'/(grid['reconcile_direct']+'.json'))
        need(cp['support']==direct['support'] and cp['input']==direct['input'],'same pair and scope')
        raw=load(EXP/'scale_v3_dev/next_cohort/generation'/(t+'.json'))
        by={s['trajectory_id']:s for s in raw['support_pool']};pairs=selected[t]['selection']['selected']
        srows={e['id']:{projected[0]:original for projected,original in zip(e['events'],by[actual]['events'])}
               for e,actual in zip(cp['support'],pairs)}
        sections={p['id']:p['text']for p in raw['policy']}
        out['tasks']+=1;out['strict_pair_changes']+=selected[t]['selection']['strict_gain']
        out['pool_executions']+=selected[t]['pool_executions'];out['candidate_pairs']+=selected[t]['selection']['pair_count']
        out['anchored_writes_all_support']+=sum(selected[t]['selection']['write_receipts_by_trace'].values())
        blocks=cp.get('reconciliation_examples',[])
        out['tasks_with_index']+=bool(blocks);out['index_blocks']+=len(blocks)
        if not blocks:need(key(cp)==key(direct),'empty evidence fallback')
        sizes.append(len(packed(cp).encode())-len(packed(direct).encode()))
        for b in blocks:
            rows=srows[b['example']];call=rows[b['anchors']['call']];ret=rows[b['anchors']['receipt']]
            need(call['role']=='assistant' and ret['role']=='tool' and call['tool']==ret['tool']==b['operation'],'receipt linkage')
            obj=b['object'];need(str(ret['result'][obj['field']])==obj['value'],'receipt object')
            if obj['basis']=='argument_and_result':need(str(call['arguments'][obj['field']])==obj['value'],'argument object')
            for s in b['call_scope']:need(narrow(read_path(call,s['path']))==s['value'],'argument path')
            need(len(b['receipt_fields'])<=5 and len(b['call_scope'])<=4,'bounds')
            for f in b['receipt_fields']:
                raw_value=read_path(ret,f['path'])
                if f['facet']=='monetary_entry':
                    out['indexed_money_paths']+=1;need(Decimal(str(raw_value))==Decimal(f['value']),'decimal source')
                    for k in ('currency','direction','instrument'):
                        sub=f[k]
                        if sub:
                            need(read_path(ret,sub['path'])==sub['value'] and sub['path'].rsplit('.',1)[0]==f['path'].rsplit('.',1)[0],'money qualifier')
                            out['money_with_'+k]+=1
                else:need(narrow(raw_value)==f['value'],'state path')
                prior=f.get('prior')
                if prior:
                    e=rows[prior['event']];pr=read_path(e,prior['path'])
                    need(e['role']=='tool' and str(e['result'][obj['field']])==obj['value'],'same-entity prior snapshot')
                    need((Decimal(str(pr))==Decimal(prior['value'])) if f['facet']=='monetary_entry' else narrow(pr)==prior['value'],'prior path value')
                    out['previous_source_paths']+=1
            for k in ('prior_user','earlier_assistant','next_public_assistant'):
                v=b[k]
                if v:
                    ev=rows[v['event']];need(not ev.get('tool') and ev['role']==('user' if k=='prior_user' else 'assistant') and ev['text'].startswith(v['excerpt']),'speech source')
                    out[k+'_anchors']+=1
            for v in b['policy_candidates']:
                need(sections[v['id']].startswith(v['clause_excerpt']),'cited clause')
                out['verified_policy_excerpts']+=1
    forecasts=load(RUN/'predictions.json')['rows']
    by=Counter(r['arm'] for r in forecasts)
    need(len(by)==4 and set(by.values())=={72},'output grid')
    summary={'counts':dict(out),'candidate_minus_direct_serialized_bytes':{'min':min(sizes),'max':max(sizes),'total':sum(sizes)},
             'forecast_count_by_arm':dict(by),'missing_count_by_arm':dict(Counter(r['arm']for r in forecasts if r['state'] is None)),
             'hashes':{p:sha(RUN/p) for p in ('method.lock.json','predictions.lock.json','costs.json','audit.py')},
             'limits':'A matching call and return, matching source field, and neighboring ordinary speech do not prove permission, settlement or correctness. Repeated historic payment entries remain observable rows. Decimal comparisons do not infer currency or direction. Source roles, simulator and selected histories limit transfer; the old 18 tasks were previously studied.'}
    save(RUN/'execution_audit.json',summary);print('Verified all indexed fields, policy excerpts and four 72-cell forecast grids.')
if __name__=='__main__':audit()
