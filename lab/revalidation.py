"""Offline, conservative support-error gate; no model transport or secrets.

This is an empirical-risk baseline, not a claim of algorithmic novelty.
Source matching proves attribution only, not semantic entailment.
"""
import hashlib
import json

STATES = {'satisfied', 'violated', 'na', 'unknown'}


def digest(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
                                    separators=(',', ':')).encode()).hexdigest()


def validate_rubric(rubric, packet):
    expected = [r['id'] for r in packet['norm_inventory']]
    actual = [r.get('requirement_id') for r in rubric.get('criteria', [])]
    errors = []
    if len(actual) != len(set(actual)) or set(actual) != set(expected):
        errors.append('inventory_not_preserved')
    for row in rubric.get('criteria', []):
        rid = row.get('requirement_id', '?')
        for field in ('text', 'applicability', 'satisfied_when', 'violated_when',
                      'unknown_when', 'evidence_needed'):
            if not isinstance(row.get(field), str) or not row[field].strip():
                errors.append(f'{rid}:missing_{field}')
        spans = row.get('source_spans', [])
        if not spans:
            errors.append(f'{rid}:no_source')
        for span in spans:
            source = packet['sources'].get(span.get('source_id'))
            quote = span.get('quote')
            if not source or not isinstance(quote, str) or not quote.strip() or quote not in source:
                errors.append(f'{rid}:inexact_source')
    return errors


def conservative_select(original, revised, predictions, reference, packet):
    """Choose a revision only if it improves known support labels without regression.

    Expected predictions: {candidate, trajectory_id, requirement_id, state}.
    Unknown reference cells are excluded; model abstention on known cells is wrong.
    Missing/duplicate predictions fail closed and are retained in the audit.
    """
    rows = {}
    for p in predictions:
        key = p['candidate'], p['trajectory_id'], p['requirement_id']
        if key in rows:
            raise ValueError('duplicate prediction: ' + repr(key))
        if p['state'] not in STATES:
            raise ValueError('invalid state')
        rows[key] = p['state']
    refs = {}
    for r in reference:
        key = r['trajectory_id'], r['requirement_id']
        if key in refs or r['state'] not in STATES:
            raise ValueError('duplicate/invalid reference')
        refs[key] = r['state']
    old = {x['requirement_id']: x for x in original['criteria']}
    new = {x['requirement_id']: x for x in revised['criteria']}
    errors = validate_rubric(revised, packet)
    global_invalid = 'inventory_not_preserved' in errors
    audit, selected = [], []
    for norm in packet['norm_inventory']:
        rid = norm['id']
        if rid not in old:
            raise ValueError('original inventory incomplete')
        eligible = [((sid, req), state) for (sid, req), state in refs.items()
                    if req == rid and state != 'unknown']
        improvements, regressions, missing, old_errors, new_errors = [], [], [], 0, 0
        for (sid, _), target in eligible:
            before = rows.get(('F', sid, rid))
            after = rows.get(('R', sid, rid))
            if before is None or after is None:
                missing.append(sid)
                continue
            old_errors += int(before != target)
            new_errors += int(after != target)
            if before != target and after == target:
                improvements.append(sid)
            if before == target and after != target:
                regressions.append(sid)
        valid = not global_invalid and not any(e.startswith(rid + ':') for e in errors)
        accept = bool(eligible and improvements and not regressions and not missing
                      and valid and rid in new and new_errors < old_errors)
        selected.append(new[rid] if accept else old[rid])
        audit.append(dict(requirement_id=rid, selected='R' if accept else 'F',
                          eligible=len(eligible), old_errors=old_errors, new_errors=new_errors,
                          improvements=improvements, regressions=regressions,
                          missing=missing, structural_valid=valid))
    return {'task_id': packet['task_id'], 'criteria': selected,
            'generation_notes': 'Program-selected F/R atomic conditions on development Support only.',
            'limitations': ['Silver Support feedback; source matching is not entailment verification.',
                            'No new candidate was invented and no Query was used.'],
            'selection_audit': audit}
