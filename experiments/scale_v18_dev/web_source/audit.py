"""Recount published run metadata offline, or rebuild from pinned static source files."""
import argparse
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODEL = ['fara15_9b','guiowl15_8b_think','molmoweb_8b','uitars15_7b']
HF = 'a1988309ad184ba2f6760e374edddc7c16414904'
GH = '5a7896738c10bfb8b9edccce6bb0e0411f8ae569'
KEY = 'Allrecipes--0'

def digest(b):
    return sha256(b).hexdigest()

def dump(obj):
    return (json.dumps(obj,sort_keys=True,ensure_ascii=False,indent=2)+'\n').encode()

def count(rows):
    groups=defaultdict(dict)
    for row in rows:
        bench,task,model,steps,photos,term=row
        assert model not in groups[bench,task]
        groups[bench,task][model]=(steps>0 and photos>0 and term in ('answer','max_iter'))
    samples={}
    for scope in ('om2w','webvoyager','Allrecipes'):
        matching={k:v for k,v in groups.items() if k[0]==scope or (scope=='Allrecipes' and k[0]=='webvoyager' and k[1].startswith('Allrecipes--'))}
        assert all(set(d)==set(MODEL) for d in matching.values())
        samples[scope]={'task_ids':len(matching),'indexed_runs':4*len(matching),'usable_models_per_task':dict(sorted(Counter(str(sum(v.values())) for v in matching.values()).items()))}
    return samples

def rebuild(src):
    read=lambda fn:(src/fn).read_bytes()
    manifest=read('hybridweb-manifest-v18.jsonl')
    sums={file:hash_ for hash_,file in (l.split() for l in (HERE/'publisher-checksums.txt').read_text().splitlines())}
    assert digest(manifest)==sums['manifest.jsonl']
    rows=sorted([r[k] for k in ('benchmark','task_id','model','steps','n_screenshots','termination')] for r in map(json.loads,manifest.splitlines()))
    (HERE/'manifest_metadata.json.gz').write_bytes(gzip.compress(dump(rows),mtime=0))
    samples={}
    goals=set()
    for model in MODEL:
        b=read('v18-hybrid-'+model+'.json')
        item=json.loads(b)
        native=[r for r in rows if r[:3]==['webvoyager',KEY,model]]
        assert len(native)==1 and item['task_id']==KEY and item['model']==model
        assert len(item['actions'])==native[0][3] and len(item['screenshots'])==item['n_screenshots']
        assert item['termination']==native[0][5] and all(a['action'] for a in item['actions'])
        goals.add((item['task'],item['start_url']))
        samples[model]={'source_sha256':digest(b),'bytes':len(b),'summary':'summaries/'+item['path']+'.json','actions':len(item['actions']),'manifest_screenshots':native[0][4],'ordered_screenshot_pointers':len(item['screenshots']),'action_fields':sorted(set().union(*(a for a in item['actions']))),'action_sequence_sha256':digest(dump([a['action'] for a in item['actions']])),'termination':item['termination']}
    assert len(goals)==1 and len(set(r['action_sequence_sha256'] for r in samples.values()))==4
    question=read('v18-wv-WebVoyager_data.jsonl')
    official=next(r for r in map(json.loads,question.splitlines()) if r['id']==KEY)
    assert goals=={(official['ques'],official['web'])}
    ref_file=read('v18-wv-reference_answer.json')
    group=json.loads(ref_file)['Allrecipes']
    ref=next(r for r in group['answers'] if r['id']==0)
    metadata=json.loads(read('hybridweb-meta-v18.json'))
    assert metadata['sha']==HF
    tars=json.loads(read('v18-hybrid-tars.json'))
    archives={}
    for f in tars:
        assert sums[f['path']]==f['lfs']['oid']
        archives[f['path']]={'bytes':f['size'],'sha256':sums[f['path']]}
    assert len(archives)==8
    result={'source':{'publisher':'KailaiChen/hybridwebagent-baseline-trajectories','revision':HF,'manifest_sha256':digest(manifest),'manifest_bytes':len(manifest),'archives':archives,'license_in_dataset_card':metadata.get('cardData',{}).get('license'),'upstream_benchmark':'MinorJerry/WebVoyager','upstream_revision':GH,'tasks_file_sha256':digest(question),'reference_answer_file_sha256':digest(ref_file)},'metadata_counts':count(rows),'case':{'id':KEY,'goal':official['ques'],'start_url':official['web'],'records':samples,'possible_reference':{'type':ref['type'],'answer_sha256':digest(ref['ans'].encode()),'notice':group['notice'].strip(),'mentions_servings_8':'servings 8' in ref['ans'].lower()},'role_example':{'support_pool':MODEL[:3],'query':MODEL[3],'selected_support_k':2,'selectable_pairs':3,'qualification':'illustrative source capacity; no assessor or selection was run'}}}
    (HERE/'source_audit.json').write_bytes(dump(result))

def verify():
    rows=json.loads(gzip.decompress((HERE/'manifest_metadata.json.gz').read_bytes()))
    report=json.loads((HERE/'source_audit.json').read_bytes())
    assert count(rows)==report['metadata_counts']
    r=report['case']
    for m,s in r['records'].items():
        match=[v for v in rows if v[:3]==['webvoyager',r['id'],m]]
        assert len(match)==1 and match[0][3:]==[s['actions'],s['manifest_screenshots'],s['termination']]
    assert report['source']['revision']==HF and set(r['records'])==set(MODEL)
    print('Verified',len(rows),'model/task keys;',json.dumps(report['metadata_counts']))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--rebuild-from',type=Path,help='directory containing the fetched pinned source files')
    a=p.parse_args()
    if a.rebuild_from: rebuild(a.rebuild_from)
    verify()
