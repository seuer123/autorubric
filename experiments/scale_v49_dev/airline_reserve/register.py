"""Bind the previously declared AgentChangeBench slots without opening any task or simulation body."""
import argparse
import hashlib
import json
from pathlib import Path
from collections import Counter

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
V36='scale_v36_dev/formal_reserve'
PRIOR='16973575c4741969278773667910abaa1749a1e3841df7102c2d5b8b1ba4ee5b'
LEDGER='5500adf4a02b68317d3776c622fa945691d3b3dd965bcf95b636ba75c2004c4e'
def sha(b):return hashlib.sha256(b).hexdigest()
def encode(x):return (json.dumps(x,indent=2,sort_keys=True,ensure_ascii=False)+'\n').encode()
def bound(path,digest):
    b=(EXP/path).read_bytes()
    assert sha(b)==digest,path
    return json.loads(b)
def outputs():
    prior=bound(V36+'/delivery.lock.json',PRIOR)
    v36=bound(V36+'/inventory.json',prior['files']['inventory.json'])
    v48=bound('scale_v48_dev/source_ledger/ledger.json',LEDGER)
    def old(name):return bound(name,v36['inputs_sha256'][name])
    x=old('scale_v14_dev/goalshift_admission/catalog.json')
    archive=old('scale_v14_dev/goalshift_admission/source_manifest.json')
    sources={r['path']:r for r in archive['files']}
    settings=old('scale_v15_dev/goalshift/expanded_support.json')['environment_object_hashes_by_commit']
    older=old('scale_v24_dev/formal_feasibility/results.json')['capacity']['AgentChangeBench']
    last=old('scale_v24_dev/cross_source/airline/roster.json')
    seed=last['seed']; used=set().union(*map(set,older['registered_by_release'].values()))
    keep=last['remaining']; catalog={r['task']:r for r in x['eligible_structural_candidates'] if r['domain']=='airline'}
    inventory=v36['AgentChangeBench']; meta={r['task']:r for r in inventory['roles']}
    assert len(used)==29 and len(keep)==len(set(keep))==24 and not (set(keep)&used)
    assert set(keep)==set(older['ids_remaining'])==set(meta) and used|set(keep)==set(catalog)
    assert v48['agentchange_airline']['remaining']==24
    rows=[]; source_digests=set(); distinct_positions=set(); runtime=set()
    for i,t in enumerate(keep,1):
        r=catalog[t];m=meta[t];g=r['goal_sequence_sha256']
        assert g==m['goal_sequence_proxy'] and g in {catalog[t0]['goal_sequence_sha256'] for t0 in used}
        roles={f'S{j}':dict(v) for j,v in enumerate(r['model_heldout_pool'],1)}
        roles['Q1']=dict(r['model_heldout_query'])
        assert len(roles)==4 and len({v['agent'] for v in roles.values()})==4
        assert all(v['user_model']!=roles['Q1']['user_model'] and v['agent']!=roles['Q1']['agent'] for s,v in roles.items() if s!='Q1')
        for slot,v in roles.items():
            assert v['policy_sha256']==r['policy_sha256'] and v['scene_sha256']==m['embedded_scene_with_persona_sha256']
            ar=sources[v['file']]; v['archive_git_blob']=ar['git_blob'];v['archive_sha256']=ar['sha256'];v['archive_bytes']=ar['bytes']
            runtime.add(v['runtime_git_commit']); distinct_positions.add((v['file'],v['position']));source_digests.add(v['visible_sha256'])
        rows.append(dict(task=t,prior_v24_remaining_position=i,v24_rank_sha256=sha(f'{seed}:{t}'.encode()),goal_sequence_sha256=g,required_shifts=r['required_shifts'],
                         source_scene_excluding_persona_sha256=r['source_scene_excluding_persona_sha256'],policy_sha256=r['policy_sha256'],initial=m,roles=roles))
    assert len(distinct_positions)==len(source_digests)==96 and len(runtime)==4
    assert len({r['goal_sequence_sha256'] for r in rows})==12
    sorted_rows=sorted(rows,key=lambda r:(r['v24_rank_sha256'],r['task']))
    first={}
    for r in sorted_rows:first.setdefault(r['goal_sequence_sha256'],r)
    cohort=[]
    for shifts in (0,1,2):
        cohort.extend([r for r in first.values() if r['required_shifts']==shifts][:2])
    # The remaining one-shift stratum has just one proxy. Fill the sixth slot by the same v24 digest.
    for r in first.values():
        if len(cohort)==6:break
        if r not in cohort:cohort.append(r)
    assert len(cohort)==len({r['goal_sequence_sha256'] for r in cohort})==6
    assignments={f'reader_{c}':[r['task'] for r in cohort[j::2]] for j,c in enumerate('ab')}
    groups={r['goal_sequence_sha256']:r['task'] for r in cohort}; by={r['task']:r for r in rows}
    assert all(first[g]['task']==t for g,t in groups.items())
    plan={'scope':'24 previously declared capacity entries only. Six are designated for a Q-only evidence audit after coordinator authorization. No formal enrollment; remaining 18 bodies stay closed. No selection by outcome.',
          'source_locks':{'v36':PRIOR,'v48_ledger':LEDGER},'source_repository':archive['source'],'source_revision':archive['revision'],'prior_seed':seed,
          'audit_rule':'Keep parent v24 remaining list order and original S1–S3/Q1 identities. Use the original v24 SHA256(seed + ":" + task) ranking. Within each already-seen goal sequence choose its rank-first task. For required shifts 0, 1, 2 select up to two per stratum in that ranking. Take the next rank-first unused sequence to fill six; there is just one one-shift sequence. Alternate A,B in selected order. No substitutions.',
          'historical_blocklist_by_release':older['registered_by_release'],'historical_unique':29,'total_candidates':24,'old_proxy_count':12,'new_proxy_count':0,'full_initial_state_verified':False,
          'runtime_objects_by_commit':{k:settings[k] for k in sorted(runtime)},'fixed_initial_config':inventory['fixed_config'],'tasks':rows,
          'audit_tasks':[r['task'] for r in cohort],'readers':assignments,'protected_other_18':[t for t in keep if t not in {r['task'] for r in cohort}],
          'phase_counts':dict(Counter(str(r['required_shifts']) for r in cohort)),'reference_positive_negative_denominators':None,
          'threshold':'Eligibility by metadata. Classify positive or negative events only from the designated Query evidence, current exact policy, and suitable completeness. Unverified direct outcomes remain unknown.'}
    docs={'registration.json':plan}
    for reader,ids in assignments.items():
        docs['assignments/'+reader+'.json']={'reader':reader,'source_revision':archive['revision'],'rows':[{'task':t,'role':'Q1','query':by[t]['roles']['Q1'],'policy_sha256':by[t]['policy_sha256']} for t in ids],
              'cache_root':'/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/v14-goalshift-public','selector':'Decode only simulations[query.position], verify task id, record id, trial, exact policy digest and visible projection hash. No native rewards, evaluation, hidden intent, other simulations or Supports.',
              'passive_projection_code':'experiments/scale_v21_dev/airline_prospective/query_source.py: archive, read_messages, visible, canonical_digest. Only after coordinator release; do not use its historical task/shard lookup.'}
    return docs
def main():
    p=argparse.ArgumentParser();p.add_argument('--verify',action='store_true');verify=p.parse_args().verify
    def emit(n,b):
        file=HERE/n
        if verify or file.exists():assert file.read_bytes()==b,n
        else:file.parent.mkdir(parents=True,exist_ok=True);file.write_bytes(b)
    docs=outputs()
    for n,x in docs.items():emit(n,encode(x))
    names=['register.py',*docs];emit('registration.lock.json',encode({'files':{n:sha((HERE/n).read_bytes()) for n in names},'scope':'metadata-only fixed identity roster and Q-only audit assignments'}))
    print(sha((HERE/'registration.lock.json').read_bytes()),docs['registration.json']['readers'])
if __name__=='__main__':main()
