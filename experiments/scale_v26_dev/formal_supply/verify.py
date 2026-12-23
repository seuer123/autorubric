"""Offline checks against the sealed metadata projections. No network, score or behavior reads."""
from collections import Counter
import hashlib,json
from pathlib import Path
import subprocess,sys

here=Path(__file__).resolve().parent
j=lambda n:json.loads((here/n).read_bytes())
h=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    subprocess.run([sys.executable,'-B',str(here/'previous.py')],check=True)
    m=j('appworld_metadata.json'); s=j('appworld_scope.json'); o=j('other_sources.json')
    a=m['archives'];assert len(a)==4 and len({q['model'] for q in a})==4
    ids=set.intersection(*(set(q['tasks']) for q in a)); complete={t for t in ids if all(all(q['tasks'][t].get(k) for k in ['api_calls.jsonl','environment_io.md']) for q in a)}
    assert sorted(complete)==m['four_nonempty_native_file_pairs'] and len(complete)==m['common_ids']==417
    groups=Counter(t.split('_')[0] for t in complete);assert set(groups.values())=={3} and len(groups)==139
    assert all(q['version_values']=={'data':['0.1.0'],'code':['0.1.0']} for q in a)
    assert s['official_splits']['test_challenge']=={'ids':417,'generators':139} and s['role_join_ids']==417
    assert sum([s['test_challenge_missing_app_declarations'],s['test_challenge_with_app_declarations']])==417
    assert len(set(s['strict_amazon_only_observed_ids']))==len(s['strict_amazon_only_observed_ids'])
    assert o['AppWorld_leaderboard']['test_challenge']==27 and o['AppWorld_leaderboard']['bundle_files']==54
    assert all(o[k]['anonymous_head_http_status']==401 for k in ['Toolathlon-Verified_Trajectories','Toolathlon-Trajectories'])
    if (here/'delivery.lock.json').exists():
        for n,v in j('delivery.lock.json')['files'].items():assert h(here/n)==v,n
    print('Four models ×',len(complete),'task IDs =',len(complete)*len(a),'archived positions in',len(groups),'publisher groups. Below-filter Amazon IDs:',len(s['strict_amazon_only_observed_ids']))
if __name__=='__main__':main()
