"""Check the reference protocol. Optional submission check opens only the assigned role packets."""
import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
EXPECTED_ENROLLMENT = '8ad7ca629b53ff1d00878fa14a9ce914d08a5395607d939d05d748ba4fadd2b1'
EXPECTED_PROTOCOL = '926c4704c1d18f7dbab08abc567fb9d6d500b1294aa21d539ccb3e8369acd79e'


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read(p):
    return json.loads(p.read_bytes())


def need(value, message):
    if not value:
        raise ValueError(message)


def protocol_only():
    e, p = ROOT/'enrollment.lock.json', HERE/'protocol.json'
    need(sha(e) == EXPECTED_ENROLLMENT and sha(p) == EXPECTED_PROTOCOL, 'Frozen source changed')
    en, protocol = read(e), read(p)
    need(protocol['enrollment_sha256'] == EXPECTED_ENROLLMENT, 'Wrong enrollment')
    ids = {r['opaque_task'] for r in en['tasks']}
    a, b = (set(en['reference_assignment'][k]) for k in ('reader_a','reader_b'))
    need(len(a) == len(b) == 3 and not a&b and ids == a|b, 'Invalid reader partition')
    need(set(protocol['endpoints']) == {'task_completion','reports'}, 'Unexpected endpoint set')
    return en, protocol


def validate_rows(role, path, manifest_path, en, protocol):
    exposure = ROOT/'exposure.lock.json'
    need(exposure.is_file(), 'An exposure seal is required before checking any submitted source rows')
    release = read(exposure)
    need(sha(HERE/'protocol.json') in release['files'].values() and sha(ROOT/'enrollment.lock.json') in release['files'].values(), 'Unbound exposure')
    ids = set(en['reference_assignment'][role])
    manifest = read(manifest_path)
    need(manifest['role'] == 'Q1' and set(manifest['files']) == ids, 'Expected only assigned Query paths')
    required_keys = set(protocol['reader_record']['required'])
    legal_states = set(protocol['common_proof_rules']['states'])
    legal_strength = set(protocol['common_proof_rules']['evidence_grades'])
    rows = read(path)['rows']
    seen = set()
    for r in rows:
        key = (r['task'],r['endpoint'])
        need(required_keys <= r.keys() and key not in seen and key[0] in ids, 'Duplicate/invalid task')
        seen.add(key)
    need(seen == {(i,e) for i in ids for e in protocol['endpoints']}, 'Missing/extra slots')
    for ident,entry in manifest['files'].items():
        packet_path = (manifest_path.parent/entry['path']).resolve()
        need(packet_path.is_relative_to(ROOT) and sha(packet_path) == entry['sha256'], 'Query source digest mismatch')
        q = read(packet_path)
        # Reader-only manifest can refer only to exported Query packets, never multi-role raw material.
        need(q.get('role') == 'Q1', 'Unexpected packet role')
        row = next(r for r in en['tasks'] if r['opaque_task']==ident)
        need(q.get('task') in (row['key'],ident), 'Packet belongs to another task')
        es = q['view']['events']
        events = {x[0] for x in es}
        need(len(events)==len(es), 'Duplicate event ID')
        for r in rows:
            if r['task'] != ident:
                continue
            need(r['source_sha256']==entry['sha256'] and r['query'] in ('Q1',entry.get('query','Q1')), 'Wrong reference binding')
            need(r['state'] in legal_states and r['strength'] in legal_strength and bool(r['reason']), 'Invalid source judgment')
            need(set(r['witness_events'])<=events and (r['state']=='unknown' or r['witness_events']), 'Unsupported address')
    print('Verified',len(rows),'submitted rows against the three declared Query files.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--shard',choices=['reader_a','reader_b'])
    parser.add_argument('--rows',type=Path)
    parser.add_argument('--packet-manifest',type=Path)
    args=parser.parse_args()
    en,protocol=protocol_only()
    if any((args.shard,args.rows,args.packet_manifest)):
        need(all((args.shard,args.rows,args.packet_manifest)), 'Specify shard, rows and exactly its Query manifest')
        validate_rows(args.shard,args.rows,args.packet_manifest,en,protocol)
    else:
        print('Verified pre-exposure protocol, two endpoints, six enrolled metadata keys and two disjoint reader shards. No task body opened.')
if __name__=='__main__':
    main()
