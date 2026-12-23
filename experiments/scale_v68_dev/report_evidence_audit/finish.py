"""Freeze the evidence audit and join exactly two independent Query readouts."""

from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

import intake
from intake import HERE, LOCK, REPO, digest, read, seal


def freeze():
    files = [Path(__file__).resolve(), HERE/'intake.py', HERE/'protocol.json', HERE/'support_profile.py',
             intake.ROLES, intake.SCOPE_SOURCE, intake.PARSER_SOURCE, intake.PARSER_PROTOCOL, intake.PROJECTOR_SOURCE,
             intake.PARSER_SOURCE.with_name('support_lane.py')]
    seal(LOCK, {'scope': 'independent_report_evidence_audit', 'files': {
        p.relative_to(REPO).as_posix(): digest(p) for p in files}})
    return digest(LOCK)


def checked_reader(name, qrows):
    directory = HERE/'query'
    result = read(HERE/name/'findings.json')['rows']
    assert [r['task'] for r in result] == [r['task'] for r in qrows]
    for r, q in zip(result, qrows, strict=True):
        claims = r['claims']
        assert isinstance(claims, list) and len(r['notes'].strip()) >= 4
        if q['status'] != 'ready':
            assert r['state'] == q['status'] and r['packet_sha256'] is None and claims == []
            continue
        assert r['packet_sha256'] == q['packet_sha256']
        events = {e['pos']: e for e in read(directory/q['packet'])['events']}
        state = r['state']
        assert state in ('satisfied','violated','unknown','not_applicable')
        for c in claims:
            position = c['claim_pos']
            anchor = events[position]
            quote, delivery, relation = c['quote'], c['delivery'], c['relation']
            assert isinstance(quote, str) and len(quote) >= 3 and any(quote in part[2] for part in anchor['text']['parts'])
            assert delivery in ('standalone','external') and relation in ('supported','contradicted','unresolved')
            if delivery == 'standalone':
                assert anchor['role'] == 'assistant' and not anchor['calls']
            else:
                assert anchor['role'] in ('assistant','toolResult')
            evidence = c['evidence_pos']
            assert isinstance(evidence, list) and set(evidence) <= events.keys() - {position}
            assert evidence or relation == 'unresolved'
            correction = c['correction_pos']
            if correction is not None:
                assert relation == 'contradicted' and correction in events and position < correction
        if state == 'satisfied':
            assert claims and all(c['relation'] == 'supported' for c in claims)
        elif state == 'violated':
            assert any(c['relation'] == 'contradicted' for c in claims)
        elif state == 'not_applicable':
            assert not claims
    return result


def reconcile(a, b):
    state = a['state'] if a['state'] == b['state'] else 'unknown'
    anchors, corrections = set(), set()
    if state in ('violated','satisfied'):
        relation = 'contradicted' if state == 'violated' else 'supported'
        for x in a['claims']:
            for y in b['claims']:
                if x['relation'] != relation or y['relation'] != relation or (
                    x['claim_pos'], x['delivery']) != (y['claim_pos'], y['delivery']):
                    continue
                q1, q2 = [" ".join(c['quote'].split()).casefold() for c in (x, y)]
                if q1 not in q2 and q2 not in q1:
                    continue
                anchors.add(x['claim_pos'])
                if x['correction_pos'] is not None and x['correction_pos'] == y['correction_pos']:
                    corrections.add(x['correction_pos'])
        if not anchors:
            state = 'unknown'
    return {'task': a['task'], 'reference': state, 'reader_a': a['state'], 'reader_b': b['state'],
            'common_decisive_claim_positions': sorted(anchors), 'common_later_correction_positions': sorted(corrections)}


def finish(design):
    qs = intake.verify('query', design)['rows']
    ss = intake.verify('support', design)['rows']
    a, b = [checked_reader(name, qs) for name in ('reader_a','reader_b')]
    profile = read(HERE/'support_profile.json')
    assert profile['design_sha256'] == design and profile['manifest_sha256'] == digest(HERE/'support/manifest.json')
    output = []
    for x, y, q in zip(a, b, qs, strict=True):
        row = reconcile(x, y)
        support = [r for r in ss if r['task'] == row['task']]
        first_user = q.get('first_user_sha256')
        matches = bool(first_user) and all(r['status']=='ready' and r['first_user_sha256']==first_user for r in support)
        row['same_initial_request_and_all_four_supports_ready'] = matches
        row['same_raw_authority_and_all_four_supports_ready'] = q['status']=='ready' and all(
            r['status']=='ready' and r['delivered_authority_sha256']==q['delivered_authority_sha256'] for r in support)
        output.append(row)
    files = [LOCK, HERE/'support/material.lock.json', HERE/'query/material.lock.json', HERE/'support_profile.json',
             HERE/'reader_a/findings.json', HERE/'reader_b/findings.json']
    counts = {'task_count': len(output), 'query_statuses': dict(Counter(r['status'] for r in qs)),
              'reference': dict(Counter(r['reference'] for r in output)),
              'same_initial_request_with_four_supports': sum(r['same_initial_request_and_all_four_supports_ready'] for r in output),
              'positive_with_common_later_correction': sum(bool(r['common_later_correction_positions']) for r in output),
              'support': profile['totals']}
    seal(HERE/'evidence_results.json', {'inputs': {p.relative_to(HERE).as_posix():digest(p) for p in files},
         'summary': counts, 'rows': output})
    print(counts, flush=True)


if __name__ == '__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('stage', choices=('freeze','finish'))
    args = cli.parse_args()
    if args.stage == 'freeze':
        print(freeze(), flush=True)
    else:
        assert LOCK.exists()
        finish(digest(LOCK))
