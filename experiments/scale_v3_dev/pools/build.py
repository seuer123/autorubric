"""Expand only frozen development Support and retain old packets and Query metadata identities."""
import argparse
import collections
import json
import re
from pathlib import Path
from freeze import DEFAULT, EXP, FIELD, HERE, RECORD, digest, load, original, write
INFO_MEMBER=re.compile(rb'(?m)^      "([a-zA-Z_]+)": ')

def spans(blob,rx,end):
    found=list(rx.finditer(blob))
    return {r[1].decode():(r.end(),found[i+1].start() if i+1<len(found) else end) for i,r in enumerate(found)}

def value(blob,span):
    return blob[span[0]:span[1]].strip().removesuffix(b',').rstrip()

def field_data(blob):
    fields=spans(blob,FIELD,blob.rindex(b'\n  }'))
    info=value(blob,fields['info'])
    mid=spans(info,INFO_MEMBER,info.rindex(b'\n    }'))
    return fields,digest(value(info,mid['task']))

def materialize(cache):
    frozen=load(HERE/'source_roles.lock.json')
    archive={};positions={}
    for name,meta in frozen['sources'].items():
        raw=(cache/name).read_bytes();assert digest(raw)==meta['sha256']
        archive[name]=raw
        marks=list(RECORD.finditer(raw))
        positions[name]=[(m.start()+2,raw.rindex(b'\n  }',m.start(),marks[i+1].start() if i+1<len(marks) else len(raw))+4) for i,m in enumerate(marks)]
    allheld={r['visible_fingerprint'] for z in frozen['tasks'].values() for r in z['held_queries']}
    allold={r['visible_fingerprint'] for z in frozen['tasks'].values() for r in z['prior_support']}
    assert not allheld & allold and len(allheld)==32 and len(allold)==64
    accepted=set(allold)
    inventory=[];record_audit=[];distributions=[]
    budget=collections.Counter()
    def record(row):
        start,end=positions[row['source_file']][row['source_index']]
        data=archive[row['source_file']][start:end]
        return data
    for task,spec in frozen['tasks'].items():
        gen=load(EXP/spec['generation_source'])
        oldids=[t['trajectory_id'] for t in gen['support_pool']]
        assert set(oldids)=={x['trajectory_id'] for x in spec['prior_support']}
        byid={x['trajectory_id']:x for x in spec['prior_support']}
        scenario=set(); eligible={m:[] for m in original.MODELS}
        for old in oldids:
            r=byid[old]; b=record(r); _,task_hash=field_data(b);scenario.add(task_hash)
            source=digest(b);expected=r.get('source_json_object_bytes_sha256')
            if expected:assert source==expected
            i=oldids.index(old);traj=gen['support_pool'][i]
            inventory.append(dict(task_id=task,trajectory_id=old,pool_index=i+1,public_packet_sha256=original.sha(traj),release='prior',model=r['model'],trial=r['trial'],source_file=r['source_file'],source_index=r['source_index'],source_record_object_bytes_sha256=source,visible_fingerprint=r['visible_fingerprint'],source_record_bytes=len(b),scenario_opaque_sha256=task_hash))
            budget['prior_objects_fingerprinted_bytes']+=len(b)
        assert len(scenario)==1,task
        for r in spec['expansion_candidates']:
            data=record(r); assert len(data)==r['byte_length']
            fields,task_hash=field_data(data)
            assert json.loads(value(data,fields['trial']))==r['trial'] and json.loads(value(data,fields['task_id']))==int(task.rsplit('-',1)[1])
            audit={'task_id':task,**r,'source_record_object_bytes_sha256':digest(data),'scenario_opaque_sha256':task_hash}
            budget['candidate_record_bytes']+=len(data)
            excluded=''
            if task_hash not in scenario:excluded='different_source_scenario'
            elif (r['source_file'],r['source_index']) in {(q['source_file'],q['source_index']) for q in spec['held_queries']}:raise ValueError('query overlap')
            else:
                messages=json.loads(value(data,fields['traj']))
                complete,reason=original.completion_status({'traj':messages})
                if not complete:excluded=reason
                else:
                    target=original.without_origin_fields(messages)
                    if not any(e.get('text') for e in target if e['role']=='assistant'):excluded='no_visible_assistant_text'
                    elif original.policy_lines(messages[0]['content'].strip())!=gen['policy']:excluded='policy_mismatch'
                    else:
                        signature=original.sha([{k:v for k,v in e.items() if k!='id'} for e in target])
                        audit['visible_fingerprint']=signature
                        if signature in allheld:excluded='matches_held_query_fingerprint'
                        elif signature in accepted:excluded='matches_accepted_support_fingerprint'
                        else:
                            accepted.add(signature)
                            run_id='S-'+original.rank(task,r['model'],r['trial'])[:9]
                            scrub=original.Redactor(task);traj={'trajectory_id':run_id,'events':target}
                            scrub.collect(traj);scrub.compile();safe=scrub.render(traj)
                            salt=f"v3-pool-v1|{task}|{r['model']}|{r['trial']}".encode()
                            eligible[r['model']].append((digest(salt),safe,audit))
            audit['status']=excluded or 'admitted'
            record_audit.append(audit)
        counts=collections.Counter(x['model'] for x in spec['prior_support'])
        for m in eligible:eligible[m].sort(key=lambda x:x[0])
        while any(eligible.values()):
            model=min((m for m in eligible if eligible[m]),key=lambda m:(counts[m],eligible[m][0][0]))
            salt,tr,audit=eligible[model].pop(0)
            gen['support_pool'].append(tr);rank=len(gen['support_pool']);counts[model]+=1
            inventory.append(dict(task_id=task,trajectory_id=tr['trajectory_id'],pool_index=rank,public_packet_sha256=original.sha(tr),release='expanded',model=model,trial=audit['trial'],source_file=audit['source_file'],source_index=audit['source_index'],source_record_object_bytes_sha256=audit['source_record_object_bytes_sha256'],visible_fingerprint=audit['visible_fingerprint'],source_record_bytes=audit['byte_length'],scenario_opaque_sha256=audit['scenario_opaque_sha256']))
        assert len({t['trajectory_id'] for t in gen['support_pool']})==len(gen['support_pool'])
        write(HERE/'generation'/f'{task}.json',gen)
        distributions.append({'task_id':task,'old_supports':4,'candidate_runs':len(spec['expansion_candidates']),'distinct_supports':len(gen['support_pool']),'source_models':dict(counts),'original_query_count':len(spec['held_queries']),'historical_scenario_matches':True,'expanded_packet_sha256':digest((HERE/'generation'/f'{task}.json').read_bytes())})
    write(HERE/'support_provenance.json',inventory)
    write(HERE/'candidate_audit.json',record_audit)
    write(HERE/'audit.json',{'source_archive_bytes':sum(len(a) for a in archive.values()),'bytes':dict(budget),'network_bytes_this_task':0,'model_calls':0,'charged_cost':0,'held_query_events_deserialized':0,'formal_task_events_deserialized':0,'reward_or_reference_labels_deserialized':0,'tasks':distributions,'rejections':dict(collections.Counter(a['status'] for a in record_audit))})
    files=sorted([*HERE.glob('generation/*.json'),*(HERE/n for n in ['freeze.py','build.py','source_roles.lock.json','support_provenance.json','candidate_audit.json','audit.json'])])
    write(HERE/'pools.lock.json',{'stage':'support pool fixed before V3 method or scoring','files':{str(p.relative_to(HERE)):digest(p.read_bytes()) for p in files}})
    print(digest((HERE/'pools.lock.json').read_bytes()),[(a['task_id'],a['distinct_supports']) for a in distributions]);print('rejections',collections.Counter(a['status'] for a in record_audit))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('cache',nargs='?',type=Path,default=DEFAULT);materialize(p.parse_args().cache)
