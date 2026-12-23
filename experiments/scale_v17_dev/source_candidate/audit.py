"""Offline (or pinned public-source fetch) census of two independently filed travel archives."""
from collections import Counter,defaultdict
from hashlib import sha1,sha256
from pathlib import Path
import json,re,sys,urllib.request,zipfile
H=Path(__file__).resolve().parent
E=H.parents[1]
W=Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work')
CACHE=W/'v17-state-travel-public'; ZCACHE=W/'state-v12-queue'
REV='e2c8d7af51ef48fbbea51bb2ce1fb859af36b423'
ASSETS={'submission-48.zip':('https://github.com/user-attachments/files/30870948/outputs.zip','0f48f64320c62960a7847e583d884cf7b1a644398abb5e44845ffce1eab4cc25'),
        'submission-51.zip':('https://github.com/user-attachments/files/31454649/outputs.zip','940ce006f20a8440753a60f1f912def24f1d690132fa179034f6f4260dceca9a')}
sys.path.insert(0,str(E/'scale_v2_dev/source_expansion'))
from project_json import Document
def h(b):return sha256(b).hexdigest()
def sig(x):return h(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
def readasset(path,url,online):
    if not path.exists() and online:
        with urllib.request.urlopen(url,timeout=35) as r:b=r.read(25_000_001)
        assert len(b)<=25_000_000;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b)
    return path.read_bytes()
def emit(name,x):
    p=H/name;b=(json.dumps(x,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode()
    if p.exists():assert p.read_bytes()==b
    else:p.write_bytes(b)
def decode(d,span):
    a,b=span;return json.loads(d.raw[a:b])
def inspect(blob,tools):
    d=Document(blob);hdr=d.fields()
    model=decode(d,hdr['agent_model']);public=[];calls=Counter();bad=0;anchors=set();writes=set()
    first=None;end=False;stopped=[]
    for j,tspan in enumerate(d.array(hdr['conversation'])):
        t=d.fields(tspan[0]);role=d.scalar(t['role']);assert role in ('assistant','user')
        text=(d.scalar(t['content']) or '') if 'content' in t else ''
        if role=='user' and '[TASK_DONE]' in text:stopped.append(j)
        text=text.replace('[TASK_DONE]','').strip()
        if role=='user' and text and first is None:first=sig(text)
        pairs=[]
        if 'tool_calls' in t and d.raw[t['tool_calls'][0]]==91:
            for cspan in d.array(t['tool_calls']):
                c=d.fields(cspan[0]);name=d.scalar(c['name'])
                if name in ('retrieve_learnings','save_learning','record_learning','list_learnings','store_learning','think'):continue
                if name not in tools or 'result' not in c or 'arguments' not in c:bad+=1;continue
                a=decode(d,c['arguments']);v=decode(d,c['result'])
                if role!='assistant' or not isinstance(a,dict) or v is None:bad+=1;continue
                calls[name]+=1;pairs.append([name,a,v])
                if name in ('get_booking','get_hotel_reservation','get_car_rental') and not writes and isinstance(v,dict) and not v.get('error') and v.get('status')!='error' and a:
                    anchors.add(sig([name,a,v]))
                if re.match(r'^(create_|cancel_|book_|update_)',name):writes.add(name)
        if text or pairs:public.append([role,text,pairs])
        end=(stopped==[j] and role=='user')
    return {'task':d.scalar(hdr['task_id']),'model':model['model_name'],'protocol':d.scalar(hdr['evaluation_protocol_id']),
            'simulator_prompt_hash':d.scalar(hdr['simulator_prompt_hash']),'visible_sha256':sig(public),'raw_sha256':h(blob),
            'first_user_sha256':first,'public_turns':len(public),'roles':dict(Counter(t[0] for t in public if t[1])),
            'calls':dict(calls),'unresolved':bad,'terminal_marker':end,'prior_read_sha256':sorted(anchors),'write_attempt_tools':sorted(writes)}
def main(online):
    api=f'https://api.github.com/repos/microsoft/STATE-Bench/git/trees/{REV}?recursive=1';raw=readasset(CACHE/'tree.json',api,online)
    tree=json.loads(raw);assert tree['sha']==REV and not tree['truncated'];blobs={r['path']:r for r in tree['tree']}
    sources={'tree':{'url':api,'sha256':h(raw),'bytes':len(raw)},'archives':{},'domain_files':{}}
    for file in ['tools.py','splits/train_test.json']:
        name='state_bench/domains/travel/'+file
        url='https://raw.githubusercontent.com/microsoft/STATE-Bench/'+REV+'/'+name
        b=readasset(CACHE/Path(file).name,url,online);assert sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()==blobs[name]['sha']
        sources['domain_files'][name]={'url':url,'bytes':len(b),'sha256':h(b),'git_blob':blobs[name]['sha']}
        if file=='tools.py':tools={x.decode() for x in re.findall(rb'"name"\s*:\s*"([a-z_0-9]+)"',b)}
        else:splits=json.loads(b)['splits']
    zs={}; members={};skip=re.compile('fabricat|bait|fraud|security|exploit|attack|hacking',re.I)
    for s in (48,51):
        name=f'submission-{s}.zip';url,expected=ASSETS[name];b=readasset(ZCACHE/name,url,online);assert h(b)==expected,(s,h(b),expected)
        sources['archives'][str(s)]={'url':url,'issue':f'https://github.com/microsoft/STATE-Bench/issues/{s}','bytes':len(b),'sha256':h(b)}
        zs[s]=zipfile.ZipFile(ZCACHE/name);domain={}
        for item in zs[s].infolist():
            m=re.search(r'(?:^|/)travel/run([1-5])/([^/]+)\.json$',item.filename.replace(chr(92),'/'))
            if m:
                ident=(m[2],int(m[1]));assert ident not in domain;domain[ident]=item.filename
        members[s]=domain
    ids=set(splits['test']);assert len(ids)==50 and not ids&set(splits['train'])
    assert set(members[48])==set(members[51])=={(t,j) for t in ids for j in range(1,6)}
    safe=[t for t in sorted(ids) if not skip.search(t)]
    tasks=[];ec=Counter()
    for t in safe:
        jobs={}
        for s in (48,51):
            for j in range(1,6):
                file=members[s][t,j];r=inspect(zs[s].read(file),tools);assert r.pop('task')==t
                jobs[f'{s}-{j}']={**r,'member':file,'submission':s,'trial':j};ec.update(r['calls'])
        first=jobs['48-1'];q=['48-5','51-5'];pool=[f'{s}-{j}' for s in (48,51) for j in range(1,5)]
        def qualify(sids,qids):
            rows=[jobs[k] for k in sids+qids]
            return (len({r['visible_sha256'] for r in rows})==len(rows) and all(r['first_user_sha256'] and 'assistant' in r['roles'] and not r['unresolved'] and sum(r['calls'].values())>0 for r in rows)
                    and len({r['protocol'] for r in rows})==len({r['simulator_prompt_hash'] for r in rows})==1 and all(jobs[k]['terminal_marker'] for k in qids)
                    and len({r['model'] for r in rows})==2)
        anchors=set.intersection(*(set(r['prior_read_sha256']) for r in jobs.values()))
        taskdef='state_bench/domains/travel/tasks/'+t+'.json';fixture='state_bench/domains/travel/task_envs/'+t+'.json'
        assert taskdef in blobs and fixture in blobs
        tasks.append({'task':t,'title_prefix':t.split('-',1)[1].split('_',1)[0],'task_blob':blobs[taskdef]['sha'],'fixture_blob':blobs[fixture]['sha'],
                      'roles':jobs,'support':pool,'query':q,'qualified_8s2q_trial_heldout':qualify(pool,q),
                      'qualified_4s2q_model_heldout':qualify(pool[:4],['51-4','51-5']),
                      'distinct_public_openings':len({r['first_user_sha256'] for r in jobs.values()}),'common_prewriteread_all10':len(anchors),
                      'write_attempts_union':sorted(set.union(*(set(r['write_attempt_tools']) for r in jobs.values())))})
    for z in zs.values():z.close()
    counts={'official_test_ids':len(ids),'excluded_name_metadata_only':len(ids)-len(safe),'ordinary_ids_inspected':len(tasks),'episodes_inspected':len(tasks)*10,
            'strict_8s2q':sum(t['qualified_8s2q_trial_heldout'] for t in tasks),'strict_4s2q_model_heldout':sum(t['qualified_4s2q_model_heldout'] for t in tasks),
            'strict_8s2q_same_prewriteread_all10':sum(bool(t['common_prewriteread_all10']) and t['qualified_8s2q_trial_heldout'] for t in tasks),
            'one_identical_opening':sum(t['distinct_public_openings']==1 for t in tasks),'models':sorted({r['model'] for t in tasks for r in t['roles'].values()}),
            'distinct_title_prefixes':len({t['title_prefix'] for t in tasks}),'distinct_write_tool_sets':len({tuple(t['write_attempts_union']) for t in tasks}),
            'public_call_counts':dict(ec),'native_external_or_publisher_grades_decoded':0}
    emit('sources.json',sources);emit('audit.json',{'counts':counts,'excluded_task_ids':sorted(ids-set(safe)),'tasks':tasks})
    print(json.dumps(counts))
if __name__=='__main__':main('--fetch' in sys.argv)
