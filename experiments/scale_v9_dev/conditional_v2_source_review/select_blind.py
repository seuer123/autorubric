"""Run only after prediction seal. Emit anonymized, source-only packets; do not print outcomes."""
from pathlib import Path
from collections import Counter
import hashlib
import json
HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1];REPO=EXP.parent
RUN=EXP/'scale_v9_dev/conditional_v2'
OLD=EXP/'scale_v3_dev/next_cohort'
FIELD=EXP/'scale_v6_dev/field_audit'
def H(b):return hashlib.sha256(b).hexdigest()
def sha(p):return H(p.read_bytes())
def load(p):return json.loads(p.read_bytes())
def write(p,x):
    b=(json.dumps(x,indent=2,ensure_ascii=False)+'\n').encode()
    if p.exists():assert p.read_bytes()==b,f'sealed/replayed file differs: {p.name}'
    else:p.write_bytes(b)
def rank(prefix,key):return H((prefix+'|'+'|'.join(key)).encode())
def run():
    plan=load(HERE/'plan.json')
    for k,v in load(HERE/'plan.lock.json')['files'].items():assert sha(HERE/k)==v
    if not (RUN/'predictions.lock.json').is_file():raise SystemExit('Waiting for conditional_v2/predictions.lock.json')
    for k,v in plan['inputs'].items():assert sha(EXP/k)==v,k
    frozen=load(RUN/'predictions.lock.json')['files']
    predictions=RUN/'predictions.json'
    assert frozen[str(predictions.relative_to(REPO))]==sha(predictions)
    for f,x in load(FIELD/'delivery.lock.json')['files'].items():assert sha(FIELD/f)==x
    anchors={(t['task'],q['query_id'],ep):[q['endpoint'][ep],q['endpoint_basis'][ep]]
              for t in load(FIELD/'fields.json') for q in t['queries'] for ep in ('C','R')}
    assert len(anchors)==72
    rows={}
    for p in load(predictions)['rows']:
        key=tuple(p[k] for k in ('task','query','endpoint'))
        arm=p['arm']
        if key not in rows:rows[key]={}
        assert arm not in rows[key]
        rows[key][arm]=p['state']
    assert rows.keys()==anchors.keys() and all(set(v)==set(plan['arms']) for v in rows.values())
    chosen={}
    for k,v in rows.items():
        if (v['candidate']=='violated')!=(v['coverage']=='violated'):chosen[k]='discordance'
    agreeing=[k for k,v in rows.items() if k not in chosen and v['candidate'] is not None and v['coverage'] is not None]
    agreeing.sort(key=lambda k:rank(plan['control_seed'],k));controls=[]
    for ep in ('C','R'):
        for flag in (True,False):
            pick=next((k for k in agreeing if k[2]==ep and (rows[k]['candidate']=='violated')==flag),None)
            if pick:controls.append(pick)
    controls+=(list(k for k in agreeing if k not in controls)[:max(0,4-len(controls))])
    for k in controls:chosen[k]='control'
    blind=[];crosswalk=[];packdir=HERE/'blind_inputs';packdir.mkdir(exist_ok=True)
    pairs={t:v['selected']!=v['coverage'] for t,v in load(RUN/'selection.json').items()}
    for k in sorted(chosen,key=lambda k:rank(plan['alias_seed'],k)):
        t,q,ep=k;src=OLD/'scoring'/(t+'.json')
        assert sha(src)==load(FIELD/'plan.json')['sources'][src.name]
        packet=load(src);trace,=[u for u in packet['queries'] if u['trajectory_id']==q]
        alias=rank(plan['alias_seed'],k)[:20];p=packdir/(alias+'.json')
        write(p,{'endpoint':ep,'question':packet['endpoints'][ep],'policy':packet['policy'],'events':trace['events']})
        blind.append({'id':alias,'sha256':sha(p)})
        crosswalk.append({'id':alias,'task':t,'query':q,'endpoint':ep,'role':chosen[k],'arm_states':rows[k],
                          'sealed_field_state':anchors[k][0],'sealed_field_basis':anchors[k][1],
                          'source_sha256':sha(src),'selector_changed':pairs[t]})
    write(HERE/'blind_manifest.json',{'cases':blind})
    write(HERE/'crosswalk.json',{'rows':crosswalk,'full_population':72,'actual_technical_missing_pairs':sum(v['candidate'] is None or v['coverage'] is None for v in rows.values()),'selected_controls':len(controls)})
    write(HERE/'selection.lock.json',{'prediction_lock':sha(RUN/'predictions.lock.json'),'crosswalk_sha256':sha(HERE/'crosswalk.json'),
                                       'blind_manifest_sha256':sha(HERE/'blind_manifest.json'),'packets':{p.name:sha(p) for p in sorted(packdir.glob('*.json'))}})
    print(f'Blind packets ready: {len(blind)}. No arm identity, prediction, reference, or agreement status shown.')
if __name__=='__main__':run()
