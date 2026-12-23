from qsource import *
from concurrent.futures import ThreadPoolExecutor
REG='5c1a419e5f3c8ee8113976df04e3d656b6f3d8b4be98b2cfc29bec0c4d385b05'
def fetch():
    root=HERE.parent;p=root/'registration.lock.json';assert H(p.read_bytes())==REG
    a=root/'assignments/reader_a.json';assert H(a.read_bytes())==read(p)['files']['assignments/reader_a.json']
    cfg=read(a);assert [int(r['task']) for r in cfg['rows']]==[19,25] and cfg['reader']=='reader_a'
    def get(r):
        m=r['roles']['Q1'];t=r['task'];assert m['task']==t and m['batch']=='level2-extra' and r['role']=='Q1'
        raw=get_blob(cfg['repo'],cfg['revision'],m['path'],m['blob'],m['bytes'])
        ev,end,missing=project(raw,m,t)
        b={'task':t,'query_role':'Q1','git_blob':m['blob'],'raw_sha256':H(raw),'source_bytes':len(raw),'event_hashes':{e['event']:H(canon(e)) for e in ev},'user_turns':[{ 'event':e['event'],'sha256':H(e['content'].encode())} for e in ev if e['role']=='user'],'final_reply_sha256':H((end or '').encode()),'final_matches_last_assistant':end==next(e.get('content') for e in reversed(ev) if e['role']=='assistant'),'calls':sum(len(e.get('calls',[])) for e in ev),'receipts':sum(bool(e.get('call_id')) for e in ev),'unpaired':len(missing)}
        return t,ev,end,b
    with ThreadPoolExecutor(max_workers=2) as pool:r=list(pool.map(get,cfg['rows']))
    store(HERE/'materials.json',{'registration_sha256':REG,'assignment_sha256':H(a.read_bytes()),'source_repo':cfg['repo'],'revision':cfg['revision'],'reader':'reader_a','rows':[b for t,ev,end,b in r]})
    print('Material seal',store(HERE/'material.lock.json',{'registration_sha256':REG,'files':{f:H((HERE/f).read_bytes()) for f in ('materials.json','access.py','qsource.py','protocol.json')}}))
    return {t:(ev,end) for t,ev,end,b in r}
