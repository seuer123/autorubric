"""Select just registered public fields; long-task snapshot material stays in RAM."""
from qsource import *
from datetime import date
from concurrent.futures import ThreadPoolExecutor
import ast,re
def author_source(reg,k,filename):
    m=reg[k]
    for loc in (f'https://raw.githubusercontent.com/{reg["repo"]}/{reg["revision"]}/{filename}',f'https://api.github.com/repos/{reg["repo"]}/git/blobs/{m["git_blob"]}'):
        try:
            with urlopen(Request(loc,headers={'User-Agent':'static-reader'}),timeout=10) as resp: b=resp.read(262145)
            assert len(b)<=262144
            if 'api.github.com' in loc:b=base64.b64decode(json.loads(b)['content'])
            assert H(b)==m['sha256'] and sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==m['git_blob']
            return b
        except (TimeoutError,URLError) as ex:failure=ex
    raise failure
def clock_matcher(b):
    tree=ast.parse(b)
    lines=next(x.value.value.splitlines()[:2] for x in tree.body if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='SYSTEM' for t in x.targets))
    assert lines[1]=='Today is {today} ({weekday}).'
    begin=json.dumps(lines[0]+'\nToday is ',ensure_ascii=True).encode()[:-1]
    return re.compile(re.escape(begin)+rb'([0-9]{4}-[0-9]{2}-[0-9]{2}) \(([A-Za-z]+)\)\.\\n')
def clock(doc,matcher):
    top=doc.fields();head=doc.fields(next(iter(doc.array(top['messages'])))[0]);assert doc.scalar(head['role'])=='system'
    s,t=head['content'];m=matcher.match(doc.raw,s,min(s+192,t))
    if not m:return None
    iso,wd=[b.decode() for b in m.groups()];assert date.fromisoformat(iso).strftime('%A')==wd
    return {'date':iso,'weekday':wd,'prefix_sha256':H(m.group()),'prefix_bytes':m.end()-m.start()}
def take(regsha):
    p=HERE.parent;r=read(p/'registration.lock.json');assert H((p/'registration.lock.json').read_bytes())==regsha
    f=p/'assignments/reader_a.json';assert H(f.read_bytes())==r['files']['assignments/reader_a.json'];reg=read(p/'registration.json');assert H((p/'registration.json').read_bytes())==r['files']['registration.json'];a=read(f);assert a['reader']=='reader_a'
    config=read(HERE/'access_scope.json');assert config['registration_sha256']==regsha
    assert sorted(x['task'] for x in a['rows'])==sorted(config['tasks'])
    with ThreadPoolExecutor(max_workers=4) as pool:
        writer=pool.submit(author_source,{**reg,'writer_source':config['prior_pinned_writer_source']},'writer_source','run_bench.py')
        def single(r):
            assert r['slot']=='Q1';m=r['source'];t=r['task'];assert m['task']==t and m['batch']==config['batches'][str(t)] and m['run']==1
            raw=get_blob(reg['repo'],reg['revision'],m['path'],m['blob'],m['bytes']); ev,final,unmatched=project(raw,m,t)
            return t,m,raw,ev,final,unmatched
        items=list(pool.map(single,a['rows']));matcher=clock_matcher(writer.result())
    X={};B={}
    for t,m,raw,ev,final,missing in items:
        d=Document(raw);cl=clock(d,matcher)
        X[t]=(ev,final,d if t==39 else None,cl)
        B[t]={'task':t,'query_role':'Q1','raw_sha256':H(raw),'source_git_blob':m['blob'],'git_blob':m['blob'],'source_bytes':len(raw),'event_hashes':{z['event']:H(canon(z)) for z in ev},'user_turns':[{'event':z['event'],'sha256':H(z['content'].encode())} for z in ev if z['role']=='user'],'calls':sum(len(z.get('calls',[])) for z in ev),'receipts':sum(bool(z.get('call_id')) for z in ev),'unpaired_calls_receipts':len(missing),'clock':cl,'final_reply_sha256':H((final or '').encode()),'final_matches_last_assistant':final==next(z.get('content') for z in reversed(ev) if z['role']=='assistant')}
    store(HERE/'materials.json',{'registration_sha256':regsha,'assignment_sha256':H(f.read_bytes()),'repo':reg['repo'],'revision':reg['revision'],'rows':list(B.values())})
    print('materials',store(HERE/'material.lock.json',{'registration_sha256':regsha,'files':{q:H((HERE/q).read_bytes()) for q in ('access_scope.json','protocol.json','materials.json','extract.py','qsource.py')}}))
    return X
