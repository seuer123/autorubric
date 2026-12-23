"""Verify the published materials using local digest checks and role-by-role admission replay."""
from seal import summarize
from source import HERE, BASE, READ, SIG, manifest

def main():
    m=READ(HERE/'material.lock.json');assert all(SIG((HERE/f).read_bytes())==h for f,h in m['files'].items());a,p,rs,qs=summarize()
    assert a==READ(HERE/'admission.json') and p==READ(HERE/'supports.json') and rs==READ(HERE/'roles.json')['rows'] and a['counts']==m['counts']
    rec,_,_=manifest();assert sorted(rec)==READ(HERE/'transport.json')['rows'];assert len({x['transcript_id'] for x in rs})==len(rs)==54
    for k,fs in qs.items():
        d=BASE/('query_'+k);lock=READ(d/'release.lock.json');assert lock['files']==fs and all(SIG((d/f).read_bytes())==h for f,h in fs.items());assert set(x.name for x in d.glob('*.json'))==set(fs)|{'release.lock.json'}
    print('Offline replay OK',a['counts'])
if __name__=='__main__':main()
