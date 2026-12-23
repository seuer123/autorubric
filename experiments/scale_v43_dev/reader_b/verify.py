from pathlib import Path
from collections import Counter
import reader as r

def main():
    ref=r.read_json(r.HERE/'reference.json'); man=r.release(ref['registration_lock_sha256']);rows=ref['rows']
    assert set(ref['tasks'])==set(man) and len(rows)==12
    assert {(x['task'],x['endpoint']) for x in rows}=={(t,e) for t in man for e in ['task_completion','reports']}
    for t,f in ref['tasks'].items():
        assert f['source_git_blob']==man[t]['allowed']['Q1']['blob'] and f['prompt_git_blob']==man[t]['allowed']['prompt']['blob']
        assert f['compressed_bytes']==man[t]['allowed']['Q1']['size']
        assert f['public_prompt_readback_all_lines'] and f['captured_prompt_normalized_sha256']==f['normalized_prompt_sha256']
        assert f['action_count']==len(f['action_kinds']) and len(f['event_ids'])==f['action_count']+f['observation_count']
        paired=f['action_receipt_pairs'];assert len(paired)==f['observation_count'] and f['all_tools_locally_paired']
        assert len({z['call'] for z in paired})==len({z['receipt'] for z in paired})==len(paired)
        assert all(z['call']<z['receipt'] and {z['call'],z['receipt']}<=set(f['event_ids']) for z in paired)
        assert f['explicit_finish']==(f['last_event_kind']=='finish')
        assert all(set(x['witness_events'])<=set(f['event_ids']) for x in rows if x['task']==t)
    if (r.HERE/'delivery.lock.json').is_file():
        assert all(r.digest((r.HERE/n).read_bytes())==v for n,v in r.read_json(r.HERE/'delivery.lock.json')['files'].items())
    print('Verified six Git-bound Queries, six prompt readbacks, twelve states, and all event references.')
if __name__=='__main__':main()
