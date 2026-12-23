"""Add one history and one independent evaluation role to the exposed v68 development cases."""

from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import os
from pathlib import Path
from urllib.error import URLError


HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
V68 = EXP / 'scale_v68_dev/report_evidence_audit'
MODULE = V68 / 'intake.py'
EXTRA = {'S5': ('gpt_6_1_sol', 'OpenAI', 'support'), 'Q2': ('claude_sonnet_5_5', 'Anthropic', 'query')}
PREFIX = 'public/data/v1.1.0/runs'
PINS = {
    MODULE: '2e60c328a6e37efd51cebe8450e4ba853378c1b4dab2d0c104b5895283f39aca',
    V68 / 'support/manifest.json': '5dce2a3938a710c74e0aee1312555b8fa36e34769019731a3d07cf92f5ed39d2',
    V68 / 'query/manifest.json': '43ffc6a3da78ca0e71f6ad67b4d3fbf73f1f682fb60c2bb3d754ed96776004d4',
}
spec = importlib.util.spec_from_file_location('prior_intake', MODULE)
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)


def validate_sources():
    for path, expected in PINS.items():
        if prior.digest(path) != expected:
            raise ValueError(f'Frozen input changed: {path.name}')
    prior.registration('support')
    prior.registration('query')
    prior.verify_design(prior.digest(prior.LOCK))


def register():
    validate_sources()
    roles = prior.read(prior.ROLES)
    from shared import json_get
    tree, digest = json_get(roles['directory_url'])
    if tree['truncated'] or digest != roles['directory_sha256']:
        raise ValueError('Pinned directory differs')
    blobs = {o['path']: o for o in tree['tree'] if o['type'] == 'blob' and o['path'].startswith(PREFIX + '/')}
    old_blobs = {meta['source_git_blob'] for row in roles['rows'] for meta in row['roles'].values()}
    rows = []
    per_model = Counter()
    for original in roles['rows']:
        task = {**original, 'roles': dict(original['roles'])}
        for slot, (model, provider, _) in EXTRA.items():
            path = f"{PREFIX}/{model}/{task['task_id']}.json.gz"
            blob = blobs[path]
            if not 0 < blob['size'] <= 2_000_000 or blob['sha'] in old_blobs:
                raise ValueError('New role aliases a prior or invalid object')
            old_blobs.add(blob['sha'])
            task['roles'][slot] = {'model': model, 'provider': provider, 'path': path,
                                   'url': f'{prior.RAW_BASE}/{path}', 'source_bytes': blob['size'],
                                   'source_git_blob': blob['sha']}
        if len({r['model'] for r in task['roles'].values()}) != 7:
            raise ValueError('Need five distinct Support models and two additional Query models')
        rows.append(task)
    names = {row['task_id'] + '.json.gz' for row in rows}
    for path in blobs:
        _, model, name = path.rsplit('/', 2)
        if name in names:
            per_model[model] += 1
    prior.seal(HERE / 'registry.json', {'directory_sha256': digest, 'source_roles_sha256': prior.ROLES_SHA256,
               'extra_roles': EXTRA, 'dev_only': True, 'archive_records_by_model_on_10_tasks': dict(per_model), 'rows': rows})
    prior.seal(HERE / 'intake.lock.json', {'sha256': prior.digest(HERE / 'registry.json'),
               'script_sha256': prior.digest(Path(__file__)), 'protocol_sha256': prior.digest(HERE / 'protocol.md')})
    print('Registered', len(rows), '× 7 roles;', len(per_model), 'model paths; extra roles sealed.', flush=True)


def intake_one(task, slot, lane, original):
    try:
        raw = prior.read_public_role(lane, task, slot)
    except (OSError, URLError, ValueError, KeyError, AssertionError) as exc:
        return {'task': task['task'], 'slot': slot, 'status': 'source_unverified', 'error_type': type(exc).__name__}
    status, reason = prior.scope_status(raw, task['service_names'])
    binding = prior.bindings(raw)
    row = {'task': task['task'], 'slot': slot, 'status': status, 'source_sha256': raw['source_sha256']}
    if reason:
        row['reason'] = reason
    if status != 'ready':
        return row
    for field in ('first_user_sha256', 'delivered_authority_sha256'):
        if not binding[field] or binding[field] != original[field]:
            return {**row, 'status': 'identity_mismatch', 'field': field}
    view = prior.project_role(raw, lane)
    path = HERE / lane / prior.packet_rel(task['task'], slot)
    prior.seal(path, view)
    row.update(binding, packet=str(path.relative_to(HERE / lane)), packet_sha256=prior.digest(path),
               projected_bytes=prior.wire_bytes(view))
    prior.check_packet(lane, row, view)
    return row


def acquire(lane):
    validate_sources()
    lock = prior.read(HERE / 'intake.lock.json')
    if lock != {'sha256': prior.digest(HERE / 'registry.json'), 'script_sha256': prior.digest(Path(__file__)),
                'protocol_sha256': prior.digest(HERE / 'protocol.md')}:
        raise ValueError('Registration differs from frozen intake')
    registry = prior.read(HERE / 'registry.json')
    if registry['extra_roles'] != {k: list(v) for k, v in EXTRA.items()}:
        raise ValueError('Frozen role mapping differs')
    slot = next(slot for slot, spec in EXTRA.items() if spec[2] == lane)
    prior.SLOTS[lane] = (slot,)
    existing = {r['task']: r for r in prior.read(V68 / 'support/manifest.json')['rows'] if r['slot'] == 'S1'}
    if lane == 'query':
        existing = {r['task']: r for r in prior.read(V68 / 'query/manifest.json')['rows']}
    calls = [(row, slot, lane, existing[row['task']]) for row in registry['rows']]
    with ThreadPoolExecutor(max_workers=6) as executor:
        rows = list(executor.map(lambda args: intake_one(*args), calls))
    out = HERE / lane / 'manifest.json'
    prior.seal(out, {'rows': rows, 'registry_sha256': lock['sha256'], 'lane': lane})
    prior.seal(out.with_name('material.lock.json'), {'files': {'manifest.json': prior.digest(out),
               **{r['packet']: r['packet_sha256'] for r in rows if r['status'] == 'ready'}}})
    print(lane, dict(Counter(row['status'] for row in rows)), prior.digest(out), flush=True)


if __name__ == '__main__':
    os.umask(0o077)
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('register', 'support', 'query'))
    args = parser.parse_args()
    if args.phase == 'register':
        register()
    else:
        acquire(args.phase)
