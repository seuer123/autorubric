"""Offline replay of intake, transfer budget, visible projections, source fingerprints and aliases."""
from collections import Counter
import sys
from pathlib import Path
from intake import *
import importlib.util
spec=importlib.util.spec_from_file_location("intake_admission_replay",HERE/"admit.py")
admit=importlib.util.module_from_spec(spec)
spec.loader.exec_module(admit)
from expert_binding import bind
def run(create=False):
    names=['source_plan.lock.json','inventory.lock.json','acquisition_plan.lock.json','context_plan.lock.json','source_projections.lock.json','eligibility.lock.json']
    for n in names:verify(n)
    admit.run()  # immutable save checks stored bytes for equality
    q=load(HERE/'queue.json')['tasks'];inv=load(HERE/'inventory.json');out=load(HERE/'eligibility.json')
    role_keys={(r['task'],r['role']):r for r in load(HERE/'reference_keys.json')['records']}
    assets={(r['task'],r['role']):r for r in inv['roles']}
    roster=[r['id'] for r in q];assert len(set(roster))==len({r['template_id'] for r in q})==10 and len(role_keys)==40
    assert [(r['task'],r['rank']) for r in out['tasks']]==[(r['id'],r['rank']) for r in q]
    grouped=Counter();projected=[];acq=load(HERE/'acquisition.json')
    for path in (HERE/'source_receipts').glob('*.json'):
        s=load(path);ident=s['task'],s['role'];assert s['task'] in roster and s['blob']==assets[ident]['blob']
        assert re.fullmatch('[a-f0-9]{64}',s['raw_sha256'])
        if len(s['blob'])==64:assert s['raw_sha256']==s['blob']
        else:assert re.fullmatch('[a-f0-9]{40}',s['blob'])  # Pinned acquisition validates Git SHA-1 and records native SHA-256 before removing the raw object.
        assert s['expert_key_rows']==1 and s['revision']==sc.REV and s['model']==role_keys[ident]['model'] and s['path']==role_keys[ident]['path']
        origin=HERE/'visible'/s['task']/(s['role']+'.json');assert sha(origin)==s['visible_sha256']
        grouped[s['task']]+=1;projected.append(s['raw_sha256'])
    assert len(projected)==len(set(projected))==36 and set(grouped.values())=={4}
    tries=[load(p) for p in (HERE/'transfer_attempts').glob('*.json')]
    assert all(z['status']=='complete' and z['charged_bytes']==assets[z['task'],z['role']]['bytes'] for z in tries)
    assert inv['charged_metadata_bytes']+sum(z['charged_bytes'] for z in tries)==acq['charged_bytes_including_metadata']<=CAP
    admitted={r['task'] for r in out['tasks'] if r['admitted']}
    all_indices=set()
    for fn,roles in [('support_materials.json',{'S1','S2','S3'}),('query_materials.json',{'Q1'})]:
        m=load(HERE/fn)
        assert set(m['tasks'])==admitted and all({d['role'] for d in rows}==roles for rows in m['tasks'].values())
        for t,rs in m['tasks'].items():
            for d in rs:
                assert (t,d['role']) not in all_indices and d['sha256']==sha(HERE/d['path'])
                all_indices.add((t,d['role']))
    assert len(all_indices)==28 and len(admitted)==7
    bind();verify('expert_source.lock.json')
    files=[HERE/n for n in names+['expert_source.lock.json','verify.py','README.md']]
    if create:lock('delivery.lock.json',files)
    verify('delivery.lock.json')
    print(f"10 registered, 9 complete, 7 qualified, 21 Support + 7 Query, {acq['charged_bytes_including_metadata']} bytes. Delivery SHA256 {sha(HERE/'delivery.lock.json')}")
if __name__=='__main__':run('--create' in sys.argv)
