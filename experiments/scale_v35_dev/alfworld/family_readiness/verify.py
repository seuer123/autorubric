"""Offline checks for role-free source provenance and the six known public objectives."""
from pathlib import Path
from hashlib import sha256
import json
P=Path(__file__).resolve().parent
load=lambda n:json.loads((P/n).read_bytes())
h=lambda n:sha256((P/n).read_bytes()).hexdigest()

def main():
    lock=load('delivery.lock.json');assert all(h(p)==v for p,v in lock['files'].items());s=load('sources.json');g=load('goal_checks.json');assert h('sources.json')==g['source_catalog_sha256'];ad=P.parent/'intake/admission.json';assert h(ad)==g['six_open_goals_sha256'];assert s['public_fixture_catalog']['member_payload_bytes_read']==0
    allowed={r['task']:r['goal'] for r in json.loads(ad.read_bytes())['tasks']};assert len(allowed)==len(g['rows'])==6;match=[0,0]
    for r in g['rows']:
        assert allowed[r['task']]==r['published_goal'];
        for idx,key in enumerate(('ordinary_test_after_split_change','ordinary_before_split_change')):
            o=r['routes'][key];match[idx]+=int(all(o['tokens_present_in_goal']));assert all((t in r['published_goal'].lower().replace('.','').split())==b for t,b in zip(o['object_destination_tokens'],o['tokens_present_in_goal']))
    assert match==[6,2] and sum(r['bytes'] for r in s['public_fixture_catalog']['retrieved_ranges'])==726945
    print('Six known objectives checked; class-first 6/6, old seeded route 2/6. Member payload bytes 0.')
if __name__=='__main__':main()
