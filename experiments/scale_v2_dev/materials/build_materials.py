"""Rebuild only the six frozen development IDs from a pinned public source directory."""
import argparse
import collections
import hashlib
import json
import re
import sys
import tempfile
from pathlib import Path

BASE=Path(__file__).resolve().parent
V1=BASE.parents[1]/"scale_v1/tool"
sys.path.insert(0,str(V1))
import build_sample as v1

RECORD=re.compile(rb'(?m)^  \{\n    "task_id": (\d+),')
FIELDS=re.compile(rb'(?m)^    "([a-zA-Z_]+)": ')


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def persist(file,data):
    file.parent.mkdir(parents=True,exist_ok=True)
    if file.exists():
        assert file.read_bytes()==data,file
    else:
        file.write_bytes(data)


def json_bytes(obj):
    return (json.dumps(obj,indent=2,ensure_ascii=False)+"\n").encode()


def allowed_records(raw,allowed_numbers):
    # For other tasks scan outer record offsets and numeric task IDs only. Never parse
    # their messages, instructions, rewards or other fields, even for matching templates.
    records=list(RECORD.finditer(raw))
    assert len(records)==len(re.findall(rb'(?m)^  \{\n',raw))
    for index,marker in enumerate(records):
        tid=int(marker.group(1))
        if tid not in allowed_numbers:
            continue
        end=records[index+1].start() if index+1<len(records) else len(raw)
        block=raw[marker.start():end]
        closing=block.rindex(b'\n  }')+4
        rec_bytes=block[2:closing]
        body=block[:closing-4]
        fields=list(FIELDS.finditer(body))
        data={}
        for i,f in enumerate(fields):
            field=f.group(1).decode()
            if field not in {'task_id','trial','traj'}:
                continue
            stop=fields[i+1].start() if i+1<len(fields) else len(body)
            data[field]=json.loads(body[f.end():stop].strip().removesuffix(b','))
        assert set(data)=={'task_id','trial','traj'} and data['task_id']==tid
        yield index,data,digest(rec_bytes)


def main(cache):
    spec=v1.load(BASE/'split.json')
    assert digest((BASE/'split.json').read_bytes())==(BASE/'split.sha256').read_text().split()[0]
    reg=v1.load(V1/'family_registry.json')
    assert digest((V1/'family_registry.json').read_bytes())==spec['source_registry_sha256']
    known=[r for r in reg['tasks'] if r['split']=='reserve' and r['group_status']=='known_family']
    for domain in ['airline','retail']:
        eligible=[r for r in known if r['task_id'].startswith('tau-'+domain+'-')]
        key=lambda r:digest(('channel-scope-v2:'+r['task_id']).encode())
        assert [r['task_id'] for r in sorted(eligible,key=key)[:3]]==[r['task_id'] for r in spec['selection'] if r['domain']==domain]
    selected={r['task_id'] for r in spec['selection']}
    sources={Path(s['path']).name:s for s in v1.load(V1/'source_manifest.json')}
    manifest=[]; splits={}; candidate_counts={}
    record_hashes={}; signatures=set()
    with tempfile.TemporaryDirectory() as temp:
        stage=Path(temp)
        old=v1.BASE
        v1.BASE=stage
        try:
            for domain in ['airline','retail']:
                eligible={int(t.rsplit('-',1)[1]) for t in selected if t.startswith('tau-'+domain+'-')}
                grouped=collections.defaultdict(lambda:collections.defaultdict(list))
                for model in v1.MODELS:
                    fn=f"{model}-{domain}.json"; raw=(cache/fn).read_bytes()
                    assert digest(raw)==sources[fn]['sha256']
                    for index,record,rhash in allowed_records(raw,eligible):
                        complete,_=v1.completion_status(record)
                        if not complete: continue
                        ev=v1.without_origin_fields(record['traj'])
                        if not any(e.get('text') for e in ev if e['role']=='assistant'):continue
                        fp=v1.sha([{k:v for k,v in e.items() if k!='id'} for e in ev])
                        grouped[record['task_id']][model].append(dict(trial=record['trial'],index=index,signature=fp,record=record))
                        record_hashes[fn,index]=rhash
                for num in sorted(eligible):
                    t=f'tau-{domain}-{num}'
                    roles,available=v1.split(domain,num,grouped[num])
                    assert roles and available>=6,t
                    candidate_counts[t]=available
                    prov=v1.emit(t,domain,roles)
                    for r in prov:
                        r.pop('source_record_sha256')
                        r['source_json_object_bytes_sha256']=record_hashes[r['source_file'],r['source_index']]
                        assert r['visible_fingerprint'] not in signatures
                        signatures.add(r['visible_fingerprint'])
                    pool=[x for x in prov if x['role']=='support']; query=[x for x in prov if x['role']=='query']
                    assert len(pool)==4 and len(query)==2 and not {p['trial'] for p in pool}&{p['trial'] for p in query}
                    assert len({p['model'] for p in query})==2
                    splits[t]={role:[r['trajectory_id'] for r in rows] for role,rows in [('support_pool',pool),('queries',query)]}
                    gen=v1.load(stage/f'generation/{t}.json')
                    score=v1.load(stage/f'scoring/{t}.json')
                    score.update(objective=gen['objective'],objective_source=gen['objective_source'])
                    assert gen['policy']==score['policy'] and gen['endpoints']==score['endpoints']
                    persist(BASE/f'generation/{t}.json',json_bytes(gen))
                    persist(BASE/f'scoring/{t}.json',json_bytes(score))
                    manifest.extend(prov)
        finally:
            v1.BASE=old
    assert len(manifest)==36
    prior_fp={r['visible_fingerprint'] for r in v1.load(V1/'sample_manifest.json')}
    assert not signatures & prior_fp
    persist(BASE/'source_manifest.json',json_bytes(sources))
    persist(BASE/'run_manifest.json',json_bytes(manifest))
    persist(BASE/'audit.json',json_bytes(dict(task_counts=candidate_counts,roles=splits,total_tasks=6,
        distinct_visible_runs=36,support=24,query=12,pool_query_trial_overlap=0,v1_dev_full_transcript_collisions=0,
        source_records_read='Only task_id, trial, traj are decoded for the six frozen tasks. Other records are skipped by outer JSON byte offsets and task_id. Rewards, hidden simulator instructions and expected actions are never parsed.',
        heldout_family_qa='All six are reserve IDs with known_family status in the v1 registry; no held-out-family content or references opened.',
        v1_split_and_redaction_source_sha256=digest((V1/'build_sample.py').read_bytes()))))
    paths=sorted([BASE/'split.json',BASE/'run_manifest.json',BASE/'source_manifest.json',BASE/'audit.json',BASE/'build_materials.py',
                  *(BASE/'generation').glob('*.json'),*(BASE/'scoring').glob('*.json')])
    checks=''.join(f"{digest(p.read_bytes())}  {p.relative_to(BASE)}\n" for p in paths)
    persist(BASE/'packets.sha256',checks.encode())
    print('6 tasks, 24 pooled Support, 12 independent Query; packets SHA256',digest(checks.encode()))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('cache',type=Path)
    main(parser.parse_args().cache)
