"""Validate fixed scope, source files, family counts and Support-only evidence without networking."""
import hashlib
from collections import Counter
from pathlib import Path
import cases
import family_audit
import structural_sensitivity

HERE = Path(__file__).resolve().parent
read, h = family_audit.read, family_audit.h


def main():
    manifest = HERE / 'release.sha256'
    for line in manifest.read_text().splitlines():
        digest, name = line.split('  ', 1)
        assert h((HERE / name).read_bytes()) == digest, name
    family_audit.main()
    structural_sensitivity.main()
    cases.main()
    metadata = read(HERE / 'policy_sources.json')
    assert len(metadata['equal_to_release_by_path']) == 6 and all(metadata['equal_to_release_by_path'].values())
    assert metadata['submission_commit'] != metadata['tag_commit']
    for item in metadata['sources']:
        source = HERE / 'upstream' / item['commit'] / item['path']
        assert (source.stat().st_size, h(source.read_bytes())) == (item['bytes'], item['sha256'])
    rows = read(HERE / 'support_plan.json')['rows']
    overview = read(HERE / 'support_overview.json')
    total = Counter()
    roles = Counter()
    for slot in rows:
        path = HERE / 'support_anchors' / (slot['id'] + '.json')
        r = read(path)
        assert r['record_id'] == slot['id'] and r['trial'] == slot['trial'] == 0
        assert r['source_bytes'] == slot['native_bytes'] and r['native_sha256'] == slot['native_sha256']
        assert h(path.read_bytes()) == overview['anchor_sha256'][slot['id']]
        request = {}
        seen = set()
        for event in r['events']:
            for call in event.get('calls', []):
                assert call['event'] not in request and call['definition']
                request[call['event']] = (call['actor'], call['tool'])
            if event['role'] == 'tool':
                assert request[event['matched_call']] == (event['requestor'], event['tool'])
                assert event['matched_call'] not in seen
                seen.add(event['matched_call'])
        assert seen == set(request)
        total.update(r['counts'])
        roles[slot['prefix']] += 1
    assert len(rows) == len({s['id'] for s in rows}) == 12
    assert len({s['task_id'] for s in rows}) == 6 and set(roles.values()) == {4}
    assert total == overview['counts'] and total['linked_receipts'] == 148
    assert overview['raw_support_bytes'] == 208955
    first = read(HERE / 'first_projection/support_overview.json')
    assert first['counts']['linked_receipts'] == 0 and first['raw_support_bytes'] == overview['raw_support_bytes']
    print('PASS: 6 policy/tool files across two immutable commits, 114 IDs, 12 Support, 148 matched receipts, 3 examples; offline.')


if __name__ == '__main__':
    main()
