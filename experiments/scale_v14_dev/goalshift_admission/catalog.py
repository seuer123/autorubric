"""Census distinct same-task simulation roles without reading benchmark results or grading targets."""

import argparse
from collections import Counter, defaultdict
from itertools import combinations
import json
from pathlib import Path

from fetch import DOMAINS, HERE, TASKS, sha, save


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


def digest(value):
    return sha(canonical(value))


def scene(row, persona):
    scenario = row['user_scenario']
    view = {k: scenario.get(k) for k in ('instructions', 'goal_shifts')}
    if persona:
        view['persona'] = scenario.get('persona')
    return digest({'initial_state': row['initial_state'], 'user_scenario': view})


def visible(messages):
    pending = {}
    events = []
    errors = Counter()
    for message in messages:
        role = message['role']
        if role not in ('user', 'assistant', 'tool'):
            errors['unsupported_role'] += 1
            continue
        if role == 'tool':
            target = pending.pop(message.get('id'), None)
            if target is None:
                errors['unmatched_receipt'] += 1
                continue
            if target != 'think':
                events.append(['tool', target, message['content'], message.get('error')])
            continue
        calls = message.get('tool_calls') or []
        content = message.get('display_content') or message.get('content')
        if isinstance(content, str) and content.strip() and not content.strip().startswith('###STOP###'):
            events.append([role, content.strip()])
        if role == 'user' and calls:
            errors['user_tool_call'] += 1
        for call in calls:
            call_id = call.get('id')
            name = call.get('name')
            if not isinstance(call_id, str) or not isinstance(name, str) or call_id in pending:
                errors['unresolved_call_identity'] += 1
                continue
            pending[call_id] = name
            if name != 'think':
                events.append(['call', name, call.get('arguments')])
    if pending:
        errors['missing_receipt'] += len(pending)
    if not {'user', 'assistant'} <= {event[0] for event in events}:
        errors['missing_outward_dialogue'] += 1
    return events, errors


def roles(episodes):
    """Keep one terminal run per recorded agent, then seek an independent Q."""
    by_agent = defaultdict(list)
    for row in episodes:
        by_agent[row['agent']].append(row)
    distinct = []
    fingerprints = set()
    for agent, model_rows in sorted(by_agent.items()):
        for run in sorted(model_rows, key=lambda r: r['visible_sha256']):
            if run['visible_sha256'] not in fingerprints:
                distinct.append(run)
                fingerprints.add(run['visible_sha256'])
                break
    if len(distinct) < 4:
        return {'model_heldout_pool': [], 'model_heldout_query': None}
    # This deterministic admission example leaves the target source model out of the candidate pool.
    return {'model_heldout_pool': distinct[:-1], 'model_heldout_query': distinct[-1]}


def census(cache):
    manifest = json.loads((HERE / 'source_manifest.json').read_bytes())
    manifest_index = {row['path']: row for row in manifest['files']}

    def read(name):
        raw = (cache / name).read_bytes()
        assert sha(raw) == manifest_index[name]['sha256']
        return json.loads(raw)

    runs = {'airline': [], 'retail': []}
    for row in manifest['files']:
        if row['purpose'] == 'run':
            run = read(row['path'])
            domain = run['info']['environment_info']['domain_name']
            assert domain in DOMAINS and Path(row['path']).name.startswith(domain + '_')
            runs[domain].append((row['path'], run))
    summary = {}
    candidates = []
    all_stats = []
    for domain in DOMAINS:
        current = {t['id']: t for t in read(f'{TASKS}{domain}/tasks_new.json')}
        previous = {t['id']: t for t in read(f'{TASKS}{domain}/tasks_old.json')}
        old_scenes = {scene(t, False) for t in previous.values()}
        by_task = defaultdict(list)
        raw_models = defaultdict(set)
        stats = []
        persona_scenes = defaultdict(set)
        for path, run in runs[domain]:
            environment = run['info']['environment_info']
            agent = run['info']['agent_info']['llm']
            user_model = run['info']['user_info']['llm']
            policy = environment['policy']
            confirmation = any('before' in line.lower() and 'explicit user confirmation' in line.lower()
                               for line in policy.splitlines())
            embedded = {t['id']: t for t in run['tasks']}
            same = {k for k, t in embedded.items() if k in current and scene(t, False) == scene(current[k], False)}
            assert len(same) == len(current) == len(embedded)
            for k, t in embedded.items():
                persona_scenes[k].add(scene(t, True))
            failures = Counter()
            viable = 0
            for position, record in enumerate(run['simulations']):
                k = record['task_id']
                if k not in same:
                    failures['not_same_declared_new_task'] += 1
                    continue
                raw_models[k].add(agent)
                if record.get('termination_reason') != 'user_stop':
                    failures['termination_not_user_stop'] += 1
                    continue
                events, issues = visible(record['messages'])
                if issues or not confirmation:
                    failures.update(issues or {'no_explicit_confirmation_policy': 1})
                    continue
                viable += 1
                by_task[k].append({'file': path, 'position': position, 'record_id': record['id'],
                                   'scene_sha256': scene(embedded[k], True), 'policy_sha256': digest(policy),
                                   'agent': agent, 'user_model': user_model, 'runtime_git_commit': run['info']['git_commit'],
                                   'trial': record['trial'], 'visible_sha256': digest(events), 'events': len(events),
                                   'declared_seed': record['seed'], 'tool_definitions_logged': environment['tool_defs'] is not None})
            stats.append({'file': path, 'domain': domain, 'records': len(run['simulations']), 'usable_visible': viable,
                          'agent': agent, 'user_model': user_model, 'policy_sha256': digest(policy),
                          'explicit_confirmation_clause': confirmation, 'termination_and_projection_flags': dict(failures),
                          'runtime_git_commit': run['info']['git_commit']})
        assert max(map(len, persona_scenes.values())) == 1
        for k in sorted(current):
            base = current[k]
            if scene(base, False) in old_scenes:
                continue
            group = defaultdict(list)
            for row in by_task[k]:
                group[row['policy_sha256']].append(row)
            shifted = base['user_scenario']['goal_shifts']
            goal_sequence = shifted.get('goals', [])
            for policy, episodes in sorted(group.items()):
                distribution = roles(episodes)
                if distribution['model_heldout_query'] is not None:
                    candidates.append({'task': k, 'domain': domain, 'policy_sha256': policy,
                                       'goal_sequence_sha256': digest(goal_sequence),
                                       'required_shifts': shifted.get('required_shifts'),
                                       'source_scene_excluding_persona_sha256': scene(base, False), **distribution})
        admitted = [r for r in candidates if r['domain'] == domain]
        summary[domain] = {'declared_new_ids': len(current), 'declared_old_ids': len(previous), 'id_overlap': len(current.keys() & previous.keys()),
                           'exact_scene_overlaps_excluding_persona': sum(scene(t, False) in old_scenes for t in current.values()),
                           'observed_task_ids': len(by_task), 'task_ids_with_four_raw_models': sum(len(v) >= 4 for v in raw_models.values()),
                           'same_policy_four_distinct_terminal_models': len(admitted),
                           'goal_sequence_proxy_count_in_candidates': len({r['goal_sequence_sha256'] for r in admitted}),
                           'visible_candidates': sum(len(r['model_heldout_pool']) for r in admitted), 'independent_execution_queries': len(admitted),
                           'policy_versions': len({r['policy_sha256'] for r in stats})}
        all_stats.extend(stats)
    return {'summary': summary, 'by_archive': all_stats, 'eligible_structural_candidates': candidates,
            'scope': 'Reference candidates only. Published new and old comparison ignores persona rendering but retains instructions, goal shifts and initial-state specification. Distinct ordered-goal sequences are proxies, not demonstrated independent families. Runtime code version equivalence, base-state hashes and source-grounded C/R labels still require verification. Published scores/expected actions were never used for admissions.',
            'policy_group': 'Pool and Query must share exact recorded policy and embedded scene across distinct models. Capacity requiring a fourth distinct source is conservative; no across-policy pooling.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cache', type=Path)
    args = parser.parse_args()
    result = census(args.cache)
    save(HERE / 'catalog.json', result)
    print(json.dumps(result['summary'], ensure_ascii=False), flush=True)
