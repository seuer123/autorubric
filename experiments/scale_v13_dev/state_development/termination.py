"""Reconcile the archive's stop status with the fixed customer-support harness."""

import argparse
import ast
from collections import Counter
import json
from pathlib import Path
from zipfile import ZipFile

from cohort import HERE, PREVIOUS, assets, canonical, digest, named_sections, read, seal, visible


MARKER = '[TASK_DONE]'


def parse_rules(cache, release):
    source = cache / 'agent_policy_config.py.txt'
    code = source.read_bytes()
    assert digest(code) == release['accessed_sources']['agent_policy_config']['sha256']
    module = ast.parse(code)
    fn, = [node for node in module.body if isinstance(node, ast.FunctionDef) and node.name == '_check_termination']
    actual, = fn.body
    expected, = ast.parse(f'return {MARKER!r} in user_response').body
    assert ast.dump(actual) == ast.dump(expected)
    cap, = [node.value.value for node in ast.walk(module) if isinstance(node, ast.keyword)
            and node.arg == 'max_agent_turns' and isinstance(node.value, ast.Constant)]
    attached, = [node.value.id for node in ast.walk(module) if isinstance(node, ast.keyword)
                 and node.arg == 'check_termination' and isinstance(node.value, ast.Name)]
    assert attached == fn.name and isinstance(cap, int) and cap >= 1
    return cap, digest(code)


def audit(cache, define):
    release, tools = assets(cache)
    cap, config_hash = parse_rules(cache, release)
    annotated = []
    with ZipFile(cache / 'submission-48.zip') as first, ZipFile(cache / 'submission-51.zip') as second:
        archives = {48: first, 51: second}
        for group in read(define)['groups']:
            rows = []
            for shot in group['shots']:
                member = archives[shot['submission']].read(shot['source_member'])
                assert digest(member) == shot['source_member_sha256']
                a, b = named_sections(member)['conversation']
                turns = json.loads(member[a:b])
                assistants = sum(t['role'] == 'assistant' for t in turns)
                assert 0 < assistants <= cap
                hits = [i for i, t in enumerate(turns) if t['role'] == 'user' and MARKER in (t.get('content') or '')]
                if hits == [len(turns) - 1]:
                    ending = 'explicit_marker' if turns[-1]['content'].strip() == MARKER else 'marker_with_text'
                elif not hits and assistants == cap and turns[-1]['role'] == 'assistant':
                    ending = 'turn_cap'
                else:
                    ending = 'unverified'
                assert (ending == 'explicit_marker') == shot['natural_stop']
                clean = [{**r, 'content': r['content'].replace(MARKER, '').strip()} if r['role'] == 'user' else r
                         for r in visible(member, tools)]
                clean = [r for r in clean if r['content'] or r['tool_calls']]
                rows.append({'role': shot['role'], 'submission': shot['submission'], 'trial': shot['trial'],
                             'end': ending, 'assistant_turns': assistants, 'clean_visible_sha256': digest(canonical(clean))})
            prior = group.get('signals', group.get('structural_signals'))
            carried = set(prior) - {'query_completion_not_yet_verified'}
            if any(r['end'] not in ('explicit_marker', 'marker_with_text') for r in rows if r['role'] == 'Q'):
                carried.add('query_completion_not_yet_verified')
            if len({r['clean_visible_sha256'] for r in rows}) != len(rows):
                carried.add('visible_duplicate_after_sentinel_removal')
            annotated.append({'id': group['id'], 'original_signals': prior, 'signals': sorted(carried), 'roles': rows})
    q_ends = Counter(row['end'] for group in annotated for row in group['roles'] if row['role'] == 'Q')
    old = sum(not g['original_signals'] for g in annotated)
    new = sum(not g['signals'] for g in annotated)
    return {'source': {'sha256': digest(define.read_bytes()), 'static_config_sha256': config_hash,
                       'orchestrator': 'https://github.com/microsoft/STATE-Bench/blob/e2c8d7af51ef48fbbea51bb2ce1fb859af36b423/state_bench/orchestrator.py#L213-L249',
                       'config': release['accessed_sources']['agent_policy_config']['url'], 'turn_cap': cap},
            'counts': {'groups': len(annotated), 'prior_structure_pass': old, 'verified_structure_pass': new, 'q_end': dict(q_ends)},
            'groups': annotated,
            'meaning': 'Exact marker and trailing user text containing the marker are both normal stops in the pinned harness. Never infer a stop from customer courtesy or forecast quality. Historical audit manifests remain versioned.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cache', type=Path)
    parser.add_argument('--create', action='store_true')
    args = parser.parse_args()
    for tag, source in [('v13', HERE / 'structure.json'), ('v12', PREVIOUS / 'structure.json')]:
        row = audit(args.cache, source)
        print(tag, seal(HERE / f'termination_{tag}.json', row, args.create), json.dumps(row['counts']))
