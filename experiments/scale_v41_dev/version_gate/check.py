"""Static version linkage for the fixed, directory-screened MCPMark rows."""
import argparse
import hashlib
import json
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
OLD = HERE.parents[1] / 'scale_v40_dev/source_gate'
INDEX_HASH = '20e3d881e9b9de599b93df3ca5f06fcf2a509f31e827967b0c0245bf533f49c3'
LOCK_HASH = 'ad7304cdb1301fdf81146fde961a23e2fe47ba88bc8160c83654b97194a48ebb'
REPO = {'spec': 'eval-sys/mcpmark-experiments', 'harness': 'eval-sys/mcpmark'}
COMMITS = {'spec': 'b8a62a98cc3b596c9d2e8a7879478df37a582c46', 'harness': 'cd45b7f57923b9b3985467f5139927575f83141c'}
METRICS = ('prompt_exact','prompt_lf_trim','prompt_normalized','verifier_exact','verifier_lf','metadata_equal','definition_all_exact','verifier_exact_and_prompt_normalized','normalized_prompt_diff_and_exact_verifier','four_docs_verified')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canon(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()


def write(path, value):
    path.write_bytes((json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode())


def pinned(path, expected):
    raw=path.read_bytes()
    if sha(raw)!=expected:
        raise ValueError('prior lock mismatch: '+path.name)
    return json.loads(raw)


def protocol():
    p=pinned(OLD/'metadata.lock.json',LOCK_HASH)
    assert p['files']['candidate_index.json']==INDEX_HASH
    d=pinned(OLD/'candidate_index.json',INDEX_HASH)
    assert d['revision']==COMMITS['spec'] and d['task_definition_revision_compared']==COMMITS['harness']
    rows=[r for r in d['tasks'] if r['ordinary_scope_by_directory_only'] and r['structural_four_roles']]
    assert len(rows)==len({r['key'] for r in rows})==59
    out=[]
    for r in rows:
        service, rest=r['key'].split('/')
        group, slug=rest.split('__',1)
        items={}
        source_service = 'playwright_webarena' if service=='playwright' else service
        for e in r['public_definition_directory_entries']:
            path=e['path']; kind=Path(path).name
            assert kind in ('description.md','meta.json','verify.py') and path==f'tasks/{source_service}/standard/{group}/{slug}/{kind}'
            items[kind]={'source':'harness',**e}
        e=r['same_key_released_task_spec']
        assert e['path']==f'verified/tasks/{slug}.json'
        items['released_task.json']={'source':'spec',**e}
        assert len(items)==4
        out.append({'task':r['key'],'family':r['fixture_proxy_key'],'service':service,'narrow_travel_shopping':r['travel_or_shopping_directory_only'],'files':items})
    return {'index_sha256':INDEX_HASH,'metadata_lock_sha256':LOCK_HASH,'sources':REPO,'versions':COMMITS,'tasks':out,
            'comparison':'Exact compares native bytes against the UTF-8 encoding of the corresponding released JSON string. LF-trim normalizes line endings and strips outer whitespace. Normalized prompt adds NFC and replaces all Unicode whitespace runs with one ASCII space. Markdown, wording, casing, numbers and punctuation remain. Verifier LF normalizes only line endings, never indentation or identifiers. Metadata equality compares canonical JSON for all harness fields against the entire released object except instruction and verify. Missing means unavailable; an unavailable row is never an affirmative agreement.',
            'access':'Only four allowlisted static definitions per task. No trajectories, grades, executions, simulator calls, snapshots or attempted verification of the model-facing user message.'}


def fetch(e):
    rec={k:e[k] for k in ('path','bytes','git_blob')}
    url='https://raw.githubusercontent.com/'+REPO[e['source']]+'/'+COMMITS[e['source']]+'/'+quote(e['path'],safe='/')
    errs=[]
    for attempt in range(1,4):
        try:
            with urlopen(Request(url,headers={'User-Agent':'MCPMark-static-definition-linkage'}),timeout=20) as res:
                raw=res.read(e['bytes']+1)
            assert len(raw)==e['bytes'], 'length mismatch'
            oid=hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()
            assert oid==e['git_blob'], 'Git blob mismatch'
            return raw,{**rec,'verified':True,'sha256':sha(raw),'attempts':attempt}
        except (OSError,AssertionError) as exc:
            errs.append(type(exc).__name__+':'+str(getattr(exc,'code','') or str(exc))[:140])
            if attempt<3:time.sleep(0.5*attempt)
    return None,{**rec,'verified':False,'attempts':3,'failure':errs}


def lf(txt):
    return txt.replace('\r\n','\n').replace('\r','\n')


def normal_prompt(txt):
    return ' '.join(unicodedata.normalize('NFC',lf(txt)).split())


def text_facts(txt):
    b=txt.encode()
    return {'bytes':len(b),'sha256':sha(b)}


def compare_text(hraw, published, kind):
    if hraw is None or not isinstance(published,str):
        return {},{}
    text=hraw.decode('utf8')
    a,b=lf(text),lf(published)
    if kind=='prompt':
        forms={'exact':(text,published),'lf_trim':(a.strip(),b.strip()),'normalized':(normal_prompt(text),normal_prompt(published))}
    else:
        forms={'exact':(text,published),'lf':(a,b)}
    agreement={kind+'_'+name:left==right for name,(left,right) in forms.items()}
    proofs={name:{'harness':text_facts(left),'release':text_facts(right)} for name,(left,right) in forms.items()}
    return agreement,proofs


def compare(row, data):
    rec={k:row[k] for k in ('task','family','service','narrow_travel_shopping')}
    rec['files']={k:receipt for k,(_,receipt) in data.items()}
    out={name:None for name in METRICS}
    out['four_docs_verified']=all(v['verified'] for v in rec['files'].values())
    docs={k:raw for k,(raw,_) in data.items()}
    errors={}
    for name in ('released_task.json','meta.json'):
        try:
            value=json.loads(docs[name]) if docs[name] is not None else None
            assert value is None or isinstance(value,dict)
            docs[name]=value
        except (ValueError,AssertionError) as exc:
            errors[name]=type(exc).__name__
            docs[name]=None
    spec=docs['released_task.json']
    proofs={}
    for kind,field,source_name in [('prompt','instruction','description.md'),('verifier','verify','verify.py')]:
        try:
            flags,proofs[kind]=compare_text(docs[source_name],(spec or {}).get(field),kind)
            out.update(flags)
        except UnicodeError as exc:
            errors[source_name]=type(exc).__name__
    meta=docs['meta.json']
    if meta is not None and spec is not None:
        a=canon(meta);b=canon({k:v for k,v in spec.items() if k not in ('instruction','verify')})
        out['metadata_equal']=a==b
        proofs['metadata_canonical']={'harness':{'sha256':sha(a),'bytes':len(a)},'release':{'sha256':sha(b),'bytes':len(b)}}
    if None not in (out['verifier_exact'],out['prompt_normalized']):
        out['verifier_exact_and_prompt_normalized']=out['verifier_exact'] and out['prompt_normalized']
        out['normalized_prompt_diff_and_exact_verifier']=out['verifier_exact'] and not out['prompt_normalized']
    core=[out[k] for k in ('verifier_exact','prompt_exact','metadata_equal')]
    if None not in core:out['definition_all_exact']=all(core)
    return {**rec,'matches':out,'digests':proofs,'parse_errors':errors}


def summarize(rows):
    return {'tasks':len(rows),'families':len({r['family'] for r in rows}),
            'verified_files':sum(int(f['verified']) for r in rows for f in r['files'].values()),
            'verified_bytes':sum(f['bytes'] for r in rows for f in r['files'].values() if f['verified']),
            'metrics':{name:{label:sum(r['matches'][name] is state for r in rows) for label,state in [('true',True),('false',False),('unavailable',None)]} for name in METRICS}}


def execute():
    roster=pinned(HERE/'registration.json',json.loads((HERE/'registration.lock.json').read_bytes())['files']['registration.json'])
    assert roster==protocol()
    assert sha((HERE/'check.py').read_bytes())==json.loads((HERE/'registration.lock.json').read_bytes())['files']['check.py']
    tasks=roster['tasks']
    results={r['task']:{} for r in tasks}
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures={pool.submit(fetch,e):(r['task'],kind) for r in tasks for kind,e in r['files'].items()}
        for f in as_completed(futures):
            task,kind=futures[f];results[task][kind]=f.result()
    rows=[compare(r,results[r['task']]) for r in tasks]
    groups={col:{key:summarize([r for r in rows if r[col]==key]) for key in sorted({r[col] for r in rows})} for col in ('family','service')}
    summary={'all':summarize(rows),'narrow_travel_or_shopping':summarize([r for r in rows if r['narrow_travel_shopping']]),'groups':groups,
             'bodies_retained':0,'trajectory_reads':0,'verifier_executions':0,'official_verdict_reads':0,
             'attempts':sum(f['attempts'] for r in rows for f in r['files'].values())}
    write(HERE/'comparisons.json',{'rows':rows})
    write(HERE/'summary.json',summary)
    names=['check.py','registration.json','registration.lock.json','comparisons.json','summary.json']
    write(HERE/'results.lock.json',{'files':{n:sha((HERE/n).read_bytes()) for n in names}})
    print(json.dumps(summary['all'],sort_keys=True),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['freeze','run','verify']);mode=p.parse_args().mode
    if mode=='freeze':
        assert not (HERE/'registration.lock.json').exists()
        write(HERE/'registration.json',protocol())
        write(HERE/'registration.lock.json',{'files':{n:sha((HERE/n).read_bytes()) for n in ('registration.json','check.py')}})
    elif mode=='run':
        execute()
    else:
        lock=json.loads((HERE/'results.lock.json').read_bytes())
        for k,v in lock['files'].items():assert sha((HERE/k).read_bytes())==v
        rows=json.loads((HERE/'comparisons.json').read_bytes())['rows']
        assert [r['task'] for r in rows]==[r['task'] for r in protocol()['tasks']]
        assert summarize(rows)==json.loads((HERE/'summary.json').read_bytes())['all']
        for r in rows:
            for kind in ('prompt','verifier'):
                for form,values in r['digests'][kind].items():
                    assert r['matches'][kind+'_'+form]==(values['harness']==values['release'])
        print('Verified 59 rows, prior roster, digest comparisons and aggregate.')
