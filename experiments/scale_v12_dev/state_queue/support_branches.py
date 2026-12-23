"""Find an uncommitted option and a committed option on the same operation and target."""

import argparse
from itertools import combinations
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from register import HERE, digest, register
from verify_visible import canonical, named_sections


sys.path.insert(0, str(HERE.parents[1] / 'scale_v1'))
from select_pairs import choose


WRITES = {'process_return': 'returned', 'process_refund': 'refunded',
          'cancel_order': 'cancelled', 'process_exchange': 'exchanged'}


def analyze_support(raw, public_tools):
    start, end = named_sections(raw)['conversation']
    ends = json.loads(raw[start:end])
    events = []
    latest = {}
    fields = set()
    committed_options = set()
    for turn_index, turn in enumerate(ends):
        for call_index, call in enumerate(turn.get('tool_calls') or []):
            name = call['name']
            if name not in public_tools:
                continue
            args, receipt = call['arguments'], call['result']
            events.extend([{'role': 'assistant', 'tool': name}, {'role': 'tool', 'tool': name, 'result': receipt}])
            if name not in WRITES or not isinstance(receipt, dict) or not isinstance(args, dict):
                continue
            affected = args.get('order_id') if name == 'cancel_order' else args.get('item_id')
            if not isinstance(affected, str) or not affected:
                continue
            result_key = 'order_id' if name == 'cancel_order' else 'item_id'
            if result_key in receipt and receipt[result_key] != affected:
                continue
            # Only the exact submitted action gets the commit. A different payment method,
            # replacement variant or refund amount leaves the earlier option uncommitted.
            # For returns, amount is execution-only and explicitly ignored by the tool on preview.
            ignored = {'confirm', 'amount'} if name == 'process_return' else {'confirm'}
            fingerprint = canonical([name, {k: v for k, v in args.items() if k not in ignored}])
            obj = digest(canonical([name, affected, args.get('item_ids')]))
            if args.get('confirm', False) is False and receipt.get('status') == 'preview':
                latest.setdefault(fingerprint, (obj, name, turn_index, call_index))
            if args.get('confirm') is True and receipt.get('status') == WRITES[name]:
                committed_options.add(fingerprint)
                preview = latest.pop(fingerprint, None)
                if preview is not None:
                    target, op, before_turn, before_call = preview
                    fields.add((target, op, 'committed', digest(fingerprint), before_turn, before_call, turn_index, call_index))
        if turn.get('content') and turn.get('content') != '[TASK_DONE]':
            events.append({'role': turn['role'], 'text': turn['content']})
    for fingerprint, (target, op, turn, call) in latest.items():
        if fingerprint not in committed_options:
            fields.add((target, op, 'preview_only', digest(fingerprint), turn, call, None, None))
    selected = [{'target_sha256': target, 'tool': tool, 'type': status, 'argument_sha256': arg,
                 'preview_call': [turn, call], 'commit_call': [end, action] if end is not None else None}
                for target, tool, status, arg, turn, call, end, action in sorted(fields, key=str)]
    return events, selected


def rank(pair, summaries):
    found = set()
    for left, right in (pair, pair[::-1]):
        for preview in summaries[left]:
            for committed in summaries[right]:
                if (preview['type'] == 'preview_only' and committed['type'] == 'committed'
                        and preview['target_sha256'] == committed['target_sha256']
                        and preview['argument_sha256'] != committed['argument_sha256']):
                    found.add((preview['tool'], preview['target_sha256']))
    return sorted(found)


def support(cache):
    doc_path = HERE / 'structure.json'
    doc = json.loads(doc_path.read_bytes())
    queue = {r['id']: r for r in register()['queue']}
    bundles = []
    with ZipFile(cache / 'submission-48.zip') as first, ZipFile(cache / 'submission-51.zip') as second:
        archives = {48: first, 51: second}
        for group in doc['groups']:
            if group['structural_signals']:
                continue
            pool = []
            evidence = {}
            allowed = [(r['submission'], r['trial']) for r in queue[group['id']]['roles'] if r['role'] == 'S']
            for shot in group['shots']:
                if shot['role'] != 'S':
                    continue
                coords = (shot['submission'], shot['trial'])
                assert coords in allowed
                member = archives[coords[0]].read(shot['source_member'])
                assert digest(member) == shot['source_member_sha256']
                sid = 'S' + str(allowed.index(coords) + 1)
                events, evidence[sid] = analyze_support(member, doc['public_business_tools'])
                pool.append({'trajectory_id': sid, 'events': events})
            assert len(pool) == len(allowed) == 6
            baseline = choose(group['id'], pool)
            coverage = baseline['coverage']
            options = [(list(pair), rank(pair, evidence)) for pair in combinations(sorted(evidence), 2)]
            best = max(options, key=lambda option: len(option[1]))
            chosen = best[0] if len(best[1]) > len(rank(coverage, evidence)) else coverage
            bundles.append({'task': group['id'], 'coverage': coverage, 'random': baseline['random'], 'supported_pair': chosen,
                            'coverage_contrasts': rank(coverage, evidence), 'candidate_contrasts': rank(chosen, evidence),
                            'matching_pairs': [pair for pair, result in options if result], 'evidence': evidence})
    assert len(bundles) == doc['all_structural_checks_passed']
    return {'structure_sha256': digest(doc_path.read_bytes()), 'tasks': bundles,
            'support_histories_opened': sum(len(r['evidence']) for r in bundles), 'query_histories_opened': 0, 'publisher_grades_decoded': 0,
            'tasks_with_contrasts': sum(bool(r['matching_pairs']) for r in bundles),
            'tasks_with_changed_pair': sum(r['coverage'] != r['supported_pair'] for r in bundles),
            'interpretation': 'This audit measures whether two natural histories show different operational outcomes for the same target. A preview return code only attests preview. A tool confirm flag attests execution mode and never proves customer consent. No predicted endpoint was produced.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cache', type=Path)
    parser.add_argument('--create', action='store_true')
    args = parser.parse_args()
    result = support(args.cache)
    path = HERE / 'support_branches.json'
    content = (json.dumps(result, sort_keys=True, indent=2) + '\n').encode()
    if args.create and not path.exists():
        path.write_bytes(content)
    if path.read_bytes() != content:
        raise ValueError('The archived Support selection differs')
    print(json.dumps({k: result[k] for k in ('support_histories_opened', 'query_histories_opened', 'tasks_with_contrasts', 'tasks_with_changed_pair')}))
