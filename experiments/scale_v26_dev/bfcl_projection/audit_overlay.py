"""Recreate each v25/v2 projection from hashed source bytes in memory before applying DOB edits."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]/'scale_v25_dev/bfcl_batch/v2'
sys.path.insert(0, str(V2.parent))
import sources
import ingest
import project as base
from date_alias import DateProjector
sys.path.insert(0, str(HERE.parent/'bfcl_pool'))
import public_names
spec = importlib.util.spec_from_file_location('original_v2', V2/'build.py')
v2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v2)
sha = sources.sha
read = lambda path: json.loads(path.read_bytes())
hashfile = lambda path: sha(path.read_bytes())


def save(name, data):
    path = HERE/name
    path.parent.mkdir(parents=True, exist_ok=True)
    blob = (json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2)+'\n').encode()
    if path.exists() and path.read_bytes() != blob:
        raise RuntimeError('changed sealed output '+str(name))
    if not path.exists():
        path.write_bytes(blob)
    return sha(blob)


class Identity:
    def __init__(self, task):
        pass
    def discover(self, value):
        pass
    def prepare(self):
        pass
    def clean(self, value):
        return value


def get_inputs(idx, wanted):
    entries = idx['archives']
    cat = idx['catalog']
    plan = read(V2/'source_plan.json')['catalog']
    jobs = [(e['role'], e['url'], e['archive_bytes'], e['git_blob'], e['archive_sha256']) for e in entries]
    jobs.append(('public', cat['source'], cat['bytes'], plan['catalog_blob'], cat['sha256']))
    def acquire(args):
        role, url, size, git_blob, expected = args
        data = sources.get(url, size, git_blob)
        assert len(data) == size and sha(data) == expected
        return role, data
    with ThreadPoolExecutor(max_workers=5) as executor:
        blobs = dict(executor.map(acquire, jobs))
    cards = {}
    offset = 0
    for line in blobs.pop('public').splitlines(keepends=True):
        d = sources.Document(line)
        fields = d.fields()
        task = d.scalar(fields['id'])
        if task in wanted:
            q = sources.field(d,fields,'question')
            users = [sources.clean_user(m['content']) for turn in q for m in turn if m['role']=='user']
            cards[task] = dict(users=users, fixture=sources.field(d,fields,'initial_config'),
                               classes=sources.field(d,fields,'involved_classes'), offset=offset,
                               length=len(line), line_sha256=sha(line), task_sha256=sha(line.rstrip(b'\r\n')))
        offset += len(line)
    assert set(cards)==wanted
    return cards, blobs, sum(job[2] for job in jobs)


def role_redactor(task, card, ep):
    r = v2.Redactor(task)
    r.discover(card['fixture'])
    for event in ep['events']:
        for key in ('args','state','result'):
            if key in event:
                r.discover(event[key])
    r.prepare()
    return r


def field_overlay(redactor, projector, native, previous, edits, path):
    if redactor.clean(native) != previous:
        raise ValueError('frozen pre-overlay field differs '+str(path[0]))
    return projector.project(redactor, native, edits=edits, path=path)


def reproject_task(task, card, old):
    assert card['task_sha256']==old['source_sha256']
    assert [sources.digest(v) for v in card['users']]==old['source_user_sha256']
    assert sources.digest(card['fixture'])==old['initial_config_sha256']
    assert card['classes']==old['classes']
    public = v2.task_identity(task,card)
    p = DateProjector(task,card['users'],'public')
    result = dict(old)
    edits=[]
    result['user_turns'] = [field_overlay(public,p,v,prev,edits,('user_turns',i))
                            for i,(v,prev) in enumerate(zip(card['users'],old['user_turns']))]
    result['initial_config'] = field_overlay(public,p,card['fixture'],old['initial_config'],edits,('initial_config',))
    return result, edits


def reproject_episode(task, slot, card, archive, old, docs, public_old, public_new, public_edits):
    src=old['source']
    start, length = src['offset'], src['length']
    line=archive[start:start+length]
    assert start==0 or archive[start-1:start]==b'\n'
    assert len(line)==length and line.endswith(b'\n') and sha(line)==src['line_sha256']
    d=sources.Document(line)
    f=d.fields()
    assert d.scalar(f['id'])==task
    log=ingest.native(d,f['inference_log'])
    ep=base.make_episode(task,slot,dict(source=src,log=log),card,docs)
    assert ep['structural_checks']==old['structural_checks'] and ep['counts']==old['counts']
    assert len(ep['events'])==len(old['events'])
    role=role_redactor(task,card,ep)
    projector=DateProjector(task,card['users'],slot)
    user_index=0
    result=dict(old)
    result['events']=[]
    edits=[]
    for i,(raw,prev) in enumerate(zip(ep['events'],old['events'])):
        out=dict(prev)
        for k,v in raw.items():
            if k not in ('text','args','result','state'):
                assert v==prev[k]
        if raw['kind']=='user':
            assert raw['text']==card['users'][user_index] and prev['text']==public_old['user_turns'][user_index]
            out['text']=public_new['user_turns'][user_index]
            for e in public_edits:
                if e['path']==['user_turns',user_index]:
                    edits.append(dict(e,path=['events',i,'text'],event=raw['id'],kind=raw['kind']))
            user_index+=1
        else:
            for k in ('text','args','result','state'):
                if k in raw:
                    changes=[]
                    out[k]=field_overlay(role,projector,raw[k],prev[k],changes,('events',i,k))
                    edits.extend(dict(e,event=raw['id'],kind=raw['kind']) for e in changes)
        result['events'].append(out)
    assert user_index==len(card['users'])
    return result,edits


def apply_edits(previous, edits):
    """Verify stored source-free character substitutions without rereading native traces."""
    from copy import deepcopy
    result=deepcopy(previous)
    groups=defaultdict(list)
    for e in edits:
        groups[tuple(e['path'])].append(e)
    for path, group in groups.items():
        cur=result
        for k in path[:-1]:
            cur=cur[k]
        old=cur[path[-1]]
        assert isinstance(old,str)
        pos=0
        parts=[]
        for e in group:
            assert pos<=e['start']<=e['end']<=len(old)
            parts.extend([old[pos:e['start']],e['replacement']]);pos=e['end']
        cur[path[-1]]=''.join(parts+[old[pos:]])
    return result


def main():
    assert hashfile(V2/'material.lock.json')=='8ed9832e4cce0bf950c63d9234d9479f34401b7e5262517fc3b4c11c4816e994'
    old_files=read(V2/'material.lock.json')['files']
    assert all(hashfile(V2/name)==h for name,h in old_files.items())
    tasks=[r['task'] for r in read(V2/'roster.json')['rows']]
    idx=read(V2/'source_index.json')
    docs=read(V2/'schemas.json')['declarations']
    byrole={a['role']:a for a in idx['archives']}
    cards,blobs,downloaded=get_inputs(idx,set(tasks))
    assert len(tasks)==28 and len(byrole)==4
    print('Five source digests verified, bytes',downloaded,flush=True)
    base.Redactor=Identity
    papers=[]
    files={}
    def emit(key,prev,new,edits,src):
        assert apply_edits(prev,edits)==new
        name_edits=[]
        for k in ('user_turns','initial_config'):
            if k in new:
                new[k]=public_names.apply_mask(new[k],names,edits=name_edits,path=(k,))
        if 'events' in new:
            for i,e in enumerate(new['events']):
                for k in ('text','args','result','state'):
                    if k in e:
                        patches=[]
                        e[k]=public_names.apply_mask(e[k],names,edits=patches,path=('events',i,k))
                        name_edits.extend(dict(n,event=e['id'],kind=e['kind']) for n in patches)
        assert apply_edits(apply_edits(prev,edits),name_edits)==new
        nh=save(key,new);files[key]=nh
        papers.append(dict(file=key,v2_sha256=old_files[key],new_sha256=nh,source=src,edits=edits,name_edits=name_edits))
    for task in tasks:
        card=cards[task]
        names=public_names.context(task,card)
        key='tasks/'+task+'.json'
        prev=read(V2/key)
        new,changes=reproject_task(task,card,prev)
        from copy import deepcopy
        emit(key,prev,deepcopy(new),changes,dict(archive_sha256=idx['catalog']['sha256'],offset=card['offset'],length=card['length'],line_sha256=card['line_sha256']))
        for role,a in byrole.items():
            key='query/'+task+'.json' if role=='Q1' else 'support/'+task+'/'+role+'.json'
            old=read(V2/key)
            src=old['source']
            assert all(src[k]==a[k] for k in ('url','git_blob','archive_bytes','archive_sha256','model'))
            ep,edits=reproject_episode(task,role,card,blobs[role],old,docs,prev,new,changes)
            emit(key,old,ep,edits,{k:src[k] for k in ('archive_sha256','offset','length','line_sha256')})
    aliases=Counter(e['binding'] for p in papers for e in p['edits'])
    changed=[p for p in papers if p['edits'] or p['name_edits']]
    summary=dict(tasks=len(tasks),episodes=len(papers)-len(tasks),source_objects=5,
                 transferred_bytes=downloaded,decoded_episode_rows=112,source_episode_bytes=sum(p['source']['length'] for p in papers if not p['file'].startswith('tasks/')),
                 changed_files=len(changed),name_spans=sum(len(p['name_edits']) for p in papers),edited_spans=sum(aliases.values()),binding=dict(aliases),
                 changed_tasks=sorted({p['file'].split('/')[1].split('.')[0] for p in changed}),
                 source_v2_lock_sha256=hashfile(V2/'material.lock.json'),model_calls=0)
    files['patches.json']=save('patches.json',{'files':papers})
    files['summary.json']=save('summary.json',summary)
    for n in ('scope.json','date_alias.py','audit_overlay.py','verify.py'):
        files[n]=hashfile(HERE/n)
    files['../bfcl_pool/public_names.py']=hashfile(HERE.parent/'bfcl_pool/public_names.py')
    files['initial_date_lock/material.lock.json']=hashfile(HERE/'initial_date_lock/material.lock.json')
    print('sealed',save('material.lock.json',{'files':files,'v25_material_lock_sha256':hashfile(V2/'material.lock.json')}),summary['changed_files'],summary['edited_spans'],flush=True)
if __name__=='__main__':
    main()
