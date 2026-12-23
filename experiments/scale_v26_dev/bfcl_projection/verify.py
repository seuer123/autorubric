"""Offline verification of file seals, sparse edits, evidence bindings, and date controls."""
from collections import Counter
from audit_overlay import HERE,V2,hashfile,read,apply_edits
from date_alias import DateProjector, normalized

class Plain:
    def clean(self,value,key=''):
        return value
    def text(self,value):
        return value

def controls():
    r=Plain()
    p=DateProjector('test',['Date of birth, February 29th, 2000'],'S1')
    x=p.project(r,'born on 29 February 2000')
    assert '[birth-public-01]' in x and p.project(r,'2000-02-29','dob')=='[birth-public-01]'
    assert p.project(r,'2000-02-28','date_of_birth')!='[birth-public-01]'
    assert p.project(r,'2000-02-28','date_of_birth')==p.project(r,'28 February 2000','date_of_birth')
    assert p.project(r,'01/02/2000','date_of_birth')!=p.project(r,'01/02/2000','date_of_birth')
    assert p.project(r,'1999-02-29','dob').startswith('[birth-unresolved')
    assert p.project(r,'DOB unknown. Flight on 29 February 2000')=='DOB unknown. Flight on 29 February 2000'
    assert p.project(r,'2000-02-29','flight_date')=='2000-02-29'
    assert p.project(r,'DOB: 2000-02-29 and date of birth, March 1st, 2000').count('[birth-')==2
    assert p.project(r,'Name and DoB are Test Person and March 1st, 2000').count('[birth-')==1
    assert p.project(r,'Name and DoB are unknown. Flight on March 1st, 2000').count('[birth-')==0
    assert normalized('March 1st, 2000')!=normalized('01/03/2000')
    assert DateProjector('test',[],'Q1').project(r,'2000-02-28','dob')!=p.project(r,'2000-02-28','dob')

def main():
    controls()
    lock=read(HERE/'material.lock.json')
    assert all(hashfile(HERE/k)==v for k,v in lock['files'].items())
    assert hashfile(V2/'material.lock.json')==lock['v25_material_lock_sha256']
    patches=read(HERE/'patches.json')['files']
    expected=Counter()
    for p in patches:
        k=p['file']
        expected[k.split('/')[0]]+=1
        assert hashfile(V2/k)==p['v2_sha256'] and hashfile(HERE/k)==p['new_sha256']
        old=read(V2/k)
        assert apply_edits(apply_edits(old,p['edits']),p['name_edits'])==read(HERE/k)
        if 'events' in old:
            assert all(old['source'][name]==v for name,v in p['source'].items())
            for e in p['edits']+p['name_edits']:
                anchor=old['events'][e['path'][1]]
                assert e['event']==anchor['id'] and e['kind']==anchor['kind']
        if 'user_turns' in old:
            assert all(e['path'][0] in ('initial_config','user_turns') for e in p['edits']+p['name_edits'])
    assert expected=={'tasks':28,'support':84,'query':28}
    print('verified',expected,'scoped control tests passed')
if __name__=='__main__':
    main()
