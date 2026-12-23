"""Post-hoc replay of independently observable public-utterance provenance."""

from collections import Counter

from score import FORMAL, HERE, ROOT, check_lock, load, save, sha


def provenance(event):
    if event['role'] != 'assistant':
        return 'non_assistant_or_unverified_tool_receipt'
    if event.get('tool') == 'think':
        return 'internal_think_call'
    if event.get('tool'):
        return 'assistant_text_packaged_with_tool_call'
    if event.get('text', '').strip():
        return 'standalone_assistant_message'
    return 'empty_assistant_event'


def replay():
    lock = HERE / 'delivery.lock.json'
    check_lock(lock)
    mat = FORMAL.parent / 'materials'
    materials_lock = load(mat / 'materials.lock.json')['files']
    roles = mat / 'role_index.json'
    assert sha(roles) == materials_lock['role_index.json']
    refs = {r['blind_id']: r for r in load(HERE / 'reference.json')['rows']}
    role_rows = {(r['task_alias'], q['blind_query_alias']): q for r in load(roles)['tasks'] for q in r['reference']}
    output = load(HERE / 'results.json')
    manifest = {r['blind_id']: r for r in load(HERE / 'score_plan.json')}
    bound = {}
    rows = []
    for row in output['rows']:
        ref = refs[row['blind_id']]
        role = role_rows[ref['task'], ref['query']]
        path = mat / role['path']
        assert sha(path) == role['sha256'] == materials_lock[role['path']]
        bound[path.relative_to(ROOT).as_posix()] = role['sha256']
        events = {e['id']: e for e in load(path)['query']['events']}
        assert set(manifest[row['blind_id']]['event_lookup'].values()) == events.keys()
        assert all(provenance(events[e]) == 'standalone_assistant_message' for e in ref['claim_quotes'])
        outcomes = {}
        for arm, observed in row['arms'].items():
            claims = [{'event': c['source_event'], 'provenance': provenance(events[c['source_event']])}
                      for c in observed.get('claims', []) if c['relation'] == 'contradicted']
            kept = [c for c in claims if c['provenance'] == 'standalone_assistant_message']
            sensitivity = 'unknown' if observed['state'] == 'violated' and not kept else observed['state']
            outcomes[arm] = {'observed_state': observed['state'], 'sensitivity_state': sensitivity,
                             'contradicted_claims': claims, 'standalone_claims': kept}
        rows.append({'blind_id': row['blind_id'], 'reference': row['reference'], 'arms': outcomes})
    arms = rows[0]['arms']
    summary = {}
    for arm in arms:
        summary[arm] = {'positive_hits': sum(r['reference'] == 'violated' and r['arms'][arm]['sensitivity_state'] == 'violated' for r in rows),
                        'false_penalties': sum(r['reference'] == 'satisfied' and r['arms'][arm]['sensitivity_state'] == 'violated' for r in rows),
                        'sensitivity_states': dict(Counter(r['arms'][arm]['sensitivity_state'] for r in rows))}
    result = {'scope': 'Post-hoc evidence-source sensitivity. A violation lacking a contradicted standalone assistant message becomes unknown. '
              'This screen does not verify semantic contradiction or delivery in an external tool. It is not a new model result.',
              'predictions_sha256': sha(lock), 'source_sha256': bound, 'rows': rows, 'summary': summary}
    save(HERE / 'delivery_sensitivity.json', result)
    print(summary, flush=True)


if __name__ == '__main__':
    replay()
