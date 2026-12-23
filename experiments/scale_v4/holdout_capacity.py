"""Audit a larger Support pool while preserving all previously reserved source records."""
from collections import Counter
import hashlib
import json
from itertools import zip_longest
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
ADMISSION = EXP / 'scale_v2_dev/admission/tool'
COHORT = EXP / 'scale_v3_dev/next_cohort'
sys.path[:0] = [str(COHORT), str(ADMISSION)]
from prepare import DEFAULT, all_runs, v1
from call_linkage_diagnostic_v2 import trace_checks
from freeze import store

def read(path):
    return json.loads(path.read_bytes())

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def audit(cache):
    structure = ADMISSION / 'structure.json'
    registry = EXP / 'scale_v3_dev/development_registry.json'
    sources = EXP / 'scale_v1/tool/source_manifest.json'
    fixed = read(structure)['rows']
    prior = {r['task_id'] for r in read(registry)['used_tasks']}
    targets = {r['id'] for r in fixed}
    assert len(targets) == 47 and len(prior) == 54 and len(targets & prior) == 0
    manifest = {Path(r['path']).name: r for r in read(sources)}
    old_scenarios, old_traces, _, groups, _ = all_runs(cache, prior, targets, manifest)
    excluded_scenarios = set.union(*old_scenarios.values())
    scenarios = {t: {r['meta']['scenario_sha256'] for pool in groups[t].values() for r in pool}
                 for t in targets}
    scenario_frequency = Counter(s for group in scenarios.values() for s in group)
    reserved = [sig for row in fixed for sig in row['support_trace_hashes'] + row['query_trace_hashes']]
    assert len(reserved) == len(set(reserved)) == 47 * 6
    blocked = set(reserved) | old_traces
    rows = []
    for row in fixed:
        task = row['id']
        groups_by_model = groups[task]
        original = {}
        for model, runs in groups_by_model.items():
            for run in runs:
                meta = run['meta']
                key = (manifest[meta['file']]['sha256'], run['index'], run['trial'])
                assert key not in original
                original[key] = (model, run)
        roles = {'support': [], 'query': []}
        for loc in row['source_record_locators']:
            key = (loc['source_file_sha256'], loc['archive_index'], loc['source_trial_index'])
            roles[loc['role']].append(original[key])
        for role in roles:
            assert [r['signature'] for _, r in roles[role]] == row[role + '_trace_hashes']
        query_trials = {r['trial'] for _, r in roles['query']}
        assert query_trials.isdisjoint(r['trial'] for _, r in roles['support'])
        assert sorted(Counter(m for m, _ in roles['support']).values()) == [2, 2]
        assert sorted(Counter(m for m, _ in roles['query']).values()) == [1, 1]

        def eligible(run):
            fp, flags = trace_checks(run['record'])
            assert fp == run['signature']
            flags.pop('no_completed_call_id_reuse')
            policy = v1.policy_lines(run['record']['traj'][0]['content'].strip())
            return run['complete'] and all(flags.values()) and [v1.sha(policy)] == row['policy_hashes']

        ss = scenarios[task]
        reasons = []
        if len(ss) != 1 or ss & excluded_scenarios or any(scenario_frequency[s] > 1 for s in ss):
            reasons.append('scenario_inconsistent_or_duplicate')
        if any(r['signature'] in old_traces or not eligible(r) for _, r in roles['support'] + roles['query']):
            reasons.append('original_role_failed_expanded_structure_checks')
        candidates = []
        for model in v1.MODELS:
            ranked = sorted(groups_by_model[model], key=lambda r: v1.rank(task, 'additional_support', model, r['trial'], r['index']))
            candidates.append([(model,r) for r in ranked if r['trial'] not in query_trials and r['signature'] not in blocked and eligible(r)])
        additions = []
        for pair in zip_longest(*candidates):
            for member in pair:
                if not member or len(additions) == 4:
                    continue
                model, r = member
                if r['signature'] in blocked:
                    continue
                blocked.add(r['signature'])
                additions.append({'model': model, 'file': r['meta']['file'], 'index': r['index'], 'trial': r['trial'],
                                  'visible_sha256': r['signature'], 'native_sha256': r['meta']['native_sha256']})
        counts = Counter(m for m, _ in roles['support'])
        counts.update(r['model'] for r in additions)
        rows.append({'task_id': task, 'family': row['family'], 'rank': row['rank'], 'old_support': 4, 'old_query': 2,
                     'added': additions, 'support_count': 4 + len(additions), 'structural_exclusions': reasons,
                     'support_by_source_model': dict(counts),
                     'supports_eight_plus_two': not reasons and len(additions) == 4})
    good = [r for r in rows if r['supports_eight_plus_two']]
    result = {'scope': 'Outcome-blind source capacity only; no references, predictions or judgments. No task is promoted to formal qualification here.',
              'prior_exposure_tasks': len(prior), 'candidate_tasks': len(rows), 'eligible_8_plus_2': len(good),
              'eligible_families': len({r['family'] for r in good}), 'eligible_by_service': dict(Counter(r['task_id'].split('-')[1] for r in good)),
              'eligible_with_4_and_4_support': sum(all(n == 4 for n in r['support_by_source_model'].values()) for r in good),
              'original_4_plus_2_passing_updated_checks': sum(not r['structural_exclusions'] for r in rows),
              'original_roles_changed': 0, 'rows': rows, 'input_sha256': {str(p.relative_to(EXP)): digest(p) for p in
              [structure, registry, sources, Path(__file__), COHORT / 'prepare.py', ADMISSION / 'call_linkage_diagnostic_v2.py']}}
    store(HERE / 'holdout_capacity.json', result)
    print({k:v for k,v in result.items() if k not in ('rows','input_sha256','scope')})

if __name__ == '__main__':
    audit(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT)
