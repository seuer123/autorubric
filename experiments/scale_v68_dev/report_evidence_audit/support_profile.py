"""Audit visible provenance and fixed tool coverage only in the Support lane."""

from argparse import ArgumentParser
from collections import Counter
from itertools import combinations
from pathlib import Path
import re
import sys


HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
V60 = EXP / "scale_v60_dev/multiverse_admission"
sys.path.insert(0, str(V60))
from shared import digest, read, seal
from support_lane import choose, complete_text

import intake


DELIVERY_WORD = re.compile(r"(?:^|_)(?:send|reply|post|comment|publish|share)(?:_|$)")
READ_LIKE = re.compile(r"(?:^|_)(?:get|list|search|read|find|fetch|lookup|retrieve)(?:_|$)")


def profile(track):
    events = track['events']
    stats = Counter()
    receipts = {e['link']: e for e in events if e['role'] == 'toolResult' and e['link']}
    for e in events:
        complete = complete_text(e['text'])
        if e['role'] == 'assistant' and e['text']['source_bytes']:
            surface = 'tool_attached' if e['calls'] else 'standalone'
            stats[f'{surface}_{"complete" if complete is not None else "clipped"}'] += 1
        if e['role'] == 'toolResult' and e['text']['source_bytes'] and complete is None:
            stats['clipped_tool_result'] += 1
        for call in e['calls']:
            name = call['name']
            if not DELIVERY_WORD.search(name) or READ_LIKE.search(name):
                continue
            stats['send_like_calls'] += 1
            receipt = receipts.get(call['id'])
            if receipt is None or receipt['pos'] <= e['pos']:
                continue
            stats['linked_send_like_receipts'] += 1
            if complete_text(receipt['text']):
                stats['complete_linked_send_like_receipts'] += 1
    return {**stats, 'visible_events': len(events)}


def as_rows(manifest):
    return manifest['rows'] if isinstance(manifest, dict) else manifest


def summarize(design_sha):
    directory = HERE / 'support'
    rows = as_rows(intake.verify('support', design_sha))
    output = []
    for task in read(HERE / 'protocol.json')['registered_tasks']:
        group = [r for r in rows if r['task'] == task]
        assert len(group) == 4
        valid = {r['slot']: r for r in group if r['status'] == 'ready'}
        tracks = {s: read(directory / 'packets' / task / f'{s}.json') for s in valid}
        profiles = {slot: profile(view) for slot, view in tracks.items()}
        pairs = [list(pair) for pair in combinations(sorted(tracks), 2)]
        baseline = choose(task, tracks) if len(tracks) == 4 else None
        users = {eligible['first_user_sha256'] for eligible in valid.values()}
        authorities = {tuple(eligible['delivered_authority_sha256']) for eligible in valid.values()}
        output.append({'task': task, 'ready_support_slots': sorted(tracks), 'pair_count': len(pairs), 'pairs': pairs,
                       'first_user_same_across_ready': len(users) == 1 and bool(next(iter(users))),
                       'delivered_authority_same_across_ready': len(authorities) == 1 and bool(next(iter(authorities))),
                       'profiles': profiles, 'coverage_pair': baseline['coverage'] if baseline else None,
                       'fixed_random_pair': baseline['random'] if baseline else None,
                       'all_pairs_coverage_counts': [{k: q[k] for k in ('pair','coverage_count','coverage_difference')}
                                                     for q in baseline['all_pairs']] if baseline else []})
    result = {'design_sha256': design_sha, 'scope': 'Historical signal counts only. A send-like linked receipt does not certify delivery.',
              'manifest_sha256': digest(directory / 'manifest.json'), 'tasks': output,
              'totals': {'registered_tasks': len(output), 'ready_support_roles': sum(len(r['ready_support_slots']) for r in output),
                         'candidate_pairs': sum(r['pair_count'] for r in output), 'complete_pools': sum(len(r['ready_support_slots']) == 4 for r in output),
                         'ready_first_user_uniform_tasks': sum(r['first_user_same_across_ready'] for r in output),
                         'tracks_with_standalone_assistant_text': sum(bool(p.get('standalone_complete') or p.get('standalone_clipped'))
                             for t in output for p in t['profiles'].values()),
                         'tracks_with_tool_attached_assistant_text': sum(bool(p.get('tool_attached_complete') or p.get('tool_attached_clipped'))
                             for t in output for p in t['profiles'].values())}}
    seal(HERE / 'support_profile.json', result)
    print(result['totals'], flush=True)


if __name__ == '__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('design_sha256')
    args = cli.parse_args()
    summarize(args.design_sha256)
