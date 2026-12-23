"""Verify frozen role rows against their publication bytes without decoding them."""

from contextlib import ExitStack
from hashlib import sha256

from candidate_index import open_pinned, read_pin
from join import HERE, digest, read, seal, verify_design


def verify():
    verify_design()
    roster = HERE/'audit_roster.lock.json'
    frozen = read(roster)
    assert frozen['identity_addresses_sha256']==digest(HERE/'role_addresses.json')
    assert all(h==digest(HERE/p) for p,h in frozen['files'].items())
    expected = {r['task_sha256']:r['roles'] for r in read(HERE/'role_addresses.json')['rows']}
    pins = read_pin()
    counts = {}
    seen = set()
    with ExitStack() as stack:
        streams = {role:stack.enter_context(open_pinned(role,item)) for role,item in pins.items()}
        for name in sorted(frozen['files']):
            group = read(HERE/name)
            assert group['packet_bodies_opened']==0
            for row in group['rows']:
                for role,address in row['roles'].items():
                    key = row['task_sha256'],role
                    assert key not in seen and address==expected[key[0]][role]
                    seen.add(key)
                    source = streams[role]
                    source.seek(address['offset'])
                    payload = source.read(address['bytes'])
                    assert len(payload)==address['bytes'] and sha256(payload).hexdigest()==address['row_sha256']
            counts[name] = sum(len(r['roles']) for r in group['rows'])
    assert len(seen)==4*len(expected)
    code = HERE/'verify_addresses.py'
    seal(HERE/'verified_addresses.json',{'roster_lock_sha256':digest(roster),'verifier_sha256':digest(code),
         'archive_slices_verified':len(seen),'by_lane':counts,'decoded_trajectory_bodies':0})
    print(counts,flush=True)


if __name__=='__main__':
    verify()
