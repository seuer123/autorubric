"""Inspection confined to the owner-signed six projected trial-5 Queries."""
from prepare import *
from sys import argv
SOURCE=HERE.parent/'query_a'
LOCK='baca1df2ada72aa042484446fffde41459fc9f7afe6a6357902e8ab21f5e95fb'
def queries():
    assert sha(SOURCE/'release.lock.json')==LOCK
    release=read(SOURCE/'release.lock.json');bound=read(HERE/'registered_part.json')
    assert release['registration_sha256']==bound['registration_lock_sha256']
    assert set(release['tasks'])==set(bound['tasks']) and len(release['files'])==6
    out={}
    for f,h in sorted(release['files'].items()):
        assert '/' not in f and sha(SOURCE/f)==h
        x=read(SOURCE/f)
        assert x['task'] in bound['tasks'] and x['query'] in ('48-5','51-5') and x['source_binding']['trial']==5
        assert x['policy']==read(HERE/'reader_protocol.json')['v19_specification']
        assert len({e[0] for e in x['view']['events']})==len(x['view']['events'])
        out[x['task'].split('-')[0],x['query']]=x
    return out
def cleaned(z):
    drop={'email','name','first_name','last_name','full_name','passport_number','phone','billing_address','payment_methods','user_id','passengers','address','loyalty','profile'}
    if isinstance(z,dict):return {k:cleaned(v) for k,v in z.items() if k not in drop}
    if isinstance(z,list):return [cleaned(x) for x in z]
    return z
if __name__=='__main__':
    for (t,q),x in queries().items():
        if t!=argv[1] or (len(argv)>2 and q!=argv[2]):continue
        print('\n',t,q)
        for eid,role,b in x['view']['events']:
            if role=='tool':
                obj=json.loads(b)
                if len(argv)>3:
                    if eid in argv[3:]:print(eid,json.dumps(cleaned(obj),ensure_ascii=False))
                elif obj['name'] in ('get_booking','get_user_details','search_flights','get_policies','think'):
                    print(eid,obj['name'],str(cleaned(obj.get('arguments')))[:160])
                else:
                    print(eid,obj['name'],str(cleaned(obj.get('arguments')))[:260], str(cleaned(obj.get('result')))[:350])
            elif len(argv)<4 or eid in argv[3:]:
                print(eid,role,b)
