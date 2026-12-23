"""Exact Q-only visible event projection. Run offline; no creation or reading of labels."""
import argparse
import hashlib
import json
import sys
from pathlib import Path
import time
from identity import view

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
EXP=HERE.parents[2]
REGISTER='163a02344882a704beb270bbc52cf7f7bd4d214803e8de2623b77ac7e8f6cfdf'
CODE='afb153d0c559cd51cd08ac05fdfc19d3437b00d54575acb0994685453fe059ae'
def sha(b):return hashlib.sha256(b).hexdigest()
def compact(obj):return json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
def encoded(obj):return (json.dumps(obj,sort_keys=True,ensure_ascii=False,indent=2)+'\n').encode()
def put(file,data,verify):
    if file.exists() or verify:assert file.read_bytes()==data,file
    else:file.parent.mkdir(parents=True,exist_ok=True);file.write_bytes(data)
def read(file,dig):
    b=file.read_bytes();assert sha(b)==dig,file
    return json.loads(b)
def run(verify):
    start=time.monotonic()
    bounds=read(ROOT/'registration.lock.json',REGISTER)
    reg=read(ROOT/'registration.json',bounds['files']['registration.json'])
    cfg=read(ROOT/'protocol.json',bounds['files']['protocol.json'])
    assert sha((HERE/'identity.py').read_bytes())==CODE
    eligible=reg['tasks'];assert [r['task'] for r in eligible]==reg['ordered_tasks'] and len(eligible)==18
    assert len({r['roles']['Q1']['record_id'] for r in eligible})==len({r['roles']['Q1']['visible_sha256'] for r in eligible})==18
    sys.path.insert(0,str(EXP/'scale_v21_dev/airline_prospective'))
    from query_source import archive,canonical_digest,read_messages,visible
    rows=[];archives={};allbytes=0
    for row in eligible:
        t=row['task'];q=row['roles']['Q1'];source=q['file'];pfile=HERE/'packets'/t/'Q1.json'
        assert q['scene_sha256']==row['initial']['embedded_scene_with_persona_sha256'] and q['policy_sha256']==row['policy_sha256']
        loc={'task':t,'slot':'Q1','query':'Q1','record_id':q['record_id'],'source_file':source,'position':q['position'],'visible_sha256':q['visible_sha256'],
             'policy_sha256':q['policy_sha256'],'scene_sha256':q['scene_sha256'],'source_sha256':q['archive_sha256'],'source_git_blob':q['archive_git_blob']}
        try:
            raw,doc,top,policy=archive(source)
            assert len(raw)==q['archive_bytes'] and sha(raw)==q['archive_sha256']
            assert canonical_digest(policy)==q['policy_sha256']
            archives[source]={'bytes':len(raw),'sha256':q['archive_sha256'],'git_blob':q['archive_git_blob']}
            span=next(a for i,a in enumerate(doc.array(top['simulations'])) if i==q['position'])
            meta=doc.fields(span[0])
            assert doc.scalar(meta['id'])==q['record_id'] and doc.scalar(meta['task_id'])==t and doc.scalar(meta['trial'])==q['trial']
            assert doc.scalar(meta['termination_reason'])=='user_stop'
            events,errors=visible(read_messages(doc,raw,meta['messages']))
            assert not errors and canonical_digest(events)==q['visible_sha256'] and len(events)==q['events']
            transformed,counts=view(t,events,'current')
            assert [e[0] for e in transformed['events']]==[f'e{i:03d}' for i in range(1,len(events)+1)]
            spec={'objective':cfg['objective'],'policy':[{'id':f'policy_{i:02}','text':p} for i,p in enumerate(policy.split('\n\n'),1) if p.strip()],'endpoints':cfg['endpoints']}
            packet={**spec,'view':transformed};b=compact(packet)
            # No role name, benchmark identity, model, reference, hidden intent, or private thought is a payload field.
            put(pfile,b,verify)
            loc.update(status='ready',packet=str(pfile.relative_to(HERE)),packet_sha256=sha(b),compact_bytes=len(b),
                       source_events=len(events),view_sha256=sha(compact(transformed)),spec_sha256=sha(compact(spec)),
                       objective_sha256=sha(cfg['objective'].encode()),alias_counts=counts)
            allbytes+=len(b)
        except (OSError,ValueError,KeyError,AssertionError,StopIteration) as exc:
            if verify:raise
            loc.update(status='unavailable',technical_error=type(exc).__name__,packet=None,packet_sha256=None,compact_bytes=None)
        rows.append(loc)
    manifest={'registration_sha256':REGISTER,'files_relative_to':'query_material','rows':rows,'distinct_archive_provenance':archives,
              'source_bytes_unique':sum(x['bytes'] for x in archives.values()),'projection_bytes':allbytes,'ready':sum(x['status']=='ready' for x in rows),
              'scope':'Selected Q1 visible speech, operation arguments and matched returns only. Scene linked by verified immutable source bytes and prior registered scene signature; no hidden scenario was decoded. Role-local known identifiers are replaced by task-scoped pseudonyms. Currency amounts, signed transfers, flight identity and ordinary dates remain available. Scope tags, aliases and source hashes do not provide human adjudications.'}
    put(HERE/'manifest.json',encoded(manifest),verify)
    files=['manifest.json','identity.py','materialize.py',*[x['packet'] for x in rows if x['packet']]]
    lock={'registration_sha256':REGISTER,'packet_schema':['objective','policy','endpoints','view'],'files':{f:sha((HERE/f).read_bytes()) for f in files},
          'planned':18,'ready':manifest['ready']}
    put(HERE/'material.lock.json',encoded(lock),verify)
    print('material',manifest['ready'],allbytes,round(time.monotonic()-start,2),sha((HERE/'material.lock.json').read_bytes()))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--verify',action='store_true');run(p.parse_args().verify)
