"""Register retained histories and isolate role packages before the independent expert join."""
from pathlib import Path
import os
from intake_v13 import HERE,OLD,EXP,sc,sha,save,load,verify,lock,module,CAP
from context_v13 import grade

def run():
    for name in ('context_protocol.lock.json','all_projections.lock.json'):verify(name)
    queue=load(HERE/'queue.json')['tasks']
    inv=load(HERE/'inventory.json')
    first={r['task']:r for r in load(HERE/'acquisition.json')['rows']}
    second={r['task']:r for r in load(HERE/'followup_acquisition.json')['rows']}
    ref=load(HERE/'reference_keys.json')['records']
    facts=module('facts')
    gates=load(HERE/'ordinary_scope.json')
    resolved=load(HERE/'pending_goal_review.json')['decisions']
    roles={x:{} for x in ('support','query')}
    rows=[]; hashes=set();paths=[]
    for q in queue:
        t=q['id'];status=second.get(t,first[t])['status']
        rec={'task':t,'rank':q['rank'],'template_id':q['template_id'],'first_screen':first[t]['status'],'followup_screen':t in second,'acquisition':status,'admitted':False,'tier':'excluded'}
        rows.append(rec)
        if status!='complete':
            rec['reason']=status
            continue
        docs,rt,delta,identity=facts.base(t)
        flags=identity['same_across_four']
        assert {d['goal'].strip() for d in docs.values()}=={inv['goals'][t]['goal'].strip()}
        assert all(d['source_raw_sha256'] not in hashes for d in rt)
        hashes.update(d['source_raw_sha256'] for d in rt)
        required=all(flags[k] for k in ('goal_sha256','seed_sha256','initial_url','initial_tabs','initial_title')) and all(identity[k] for k in ('raw_distinct','visible_distinct','source_model_distinct'))
        required=required and (gates[t]['allowed'] or t in resolved)
        scope=all(not d['external_hosts'] and not d['restricted_action_flag'] for d in rt)
        why,tier,proof=grade(t,docs,delta,identity)
        if not required:why,tier='cross_source_structure_invalid','excluded'
        if not scope:why,tier='external_destination_or_restricted_actions','excluded'
        admitted=tier!='excluded'
        rec.update(admitted=admitted,reason=why,tier=tier,identity=identity,role_evidence=rt,context_proof=proof)
        if not admitted:continue
        for kind,accepted in [('support',('S1','S2','S3')),('query',('Q1',))]:
            role_rows=[]
            for role in accepted:
                fixed,=[r for r in ref if r['task']==t and r['role']==role]
                original=HERE/'visible'/t/(role+'.json')
                path=HERE/kind/t/(role+'.json')
                path.parent.mkdir(exist_ok=True,parents=True)
                if not path.exists():os.link(original,path)
                assert sha(path)==sha(original)
                role_rows.append({'role':role,'path':str(path.relative_to(HERE)),'sha256':sha(path),'source_model':fixed['model']})
                paths.append(path)
            roles[kind][t]=role_rows
    assert len(rows)==len({q['template_id'] for q in queue})==6
    idx=[]
    for kind,tasks in roles.items():
        fn=HERE/kind/'materials.json'
        save(fn,{'role':kind,'tasks':tasks,'records':sum(len(v) for v in tasks.values()),'expert_values_included':False})
        idx.append(fn)
    assert set(roles['support'])==set(roles['query'])
    save(HERE/'eligibility.json',{'registered':len(rows),'complete':sum(r['acquisition']=='complete' for r in rows),'admitted':sum(r['admitted'] for r in rows),'distinct_native_files':len(hashes),'rows':rows,'expert_values_seen':0})
    lock('eligibility.lock.json',[HERE/n for n in ('admit_v13.py','context_protocol.lock.json','all_projections.lock.json','eligibility.json')]+idx+paths)
    return [(r['task'],r['tier'],r['reason']) for r in rows]

if __name__=='__main__':print(run())
