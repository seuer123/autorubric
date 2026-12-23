"""Acquire public trajectories as inert JSON; save visible text, actions and patches."""
import concurrent.futures
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
CATALOG = HERE.parents[2] / 'research' / 'coding_pilot'
sys.path.insert(0, str(CATALOG))
from acquire_native import events


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def run(row, role, alias):
    raw = urllib.request.urlopen(row['native_source_url'], timeout=40).read()
    assert len(raw) == row['native_bytes']
    source = json.loads(raw)
    projected, omitted, unknown = events(source['messages'])
    if unknown:
        raise ValueError(unknown)
    patch = source['info'].get('submission') or ''
    public = []
    for i, event in enumerate(projected):
        clean = dict(event)
        # Some public providers wrap calls in opaque signatures, unrelated to the action.
        if 'tool_call' in clean:
            call = clean['tool_call']
            clean['tool_call'] = {k: call[k] for k in ('type', 'function', 'id') if k in call}
        public.append(dict(event_id=f'E{i:03}', **clean))
    dest = HERE / role / (alias + '.json')
    write(dest, {'id':alias,'task':row['instance_id'], 'events':public, 'submitted_patch':patch})
    return dict(path=str(dest.relative_to(HERE)), native_source=row['native_source_url'], role=role, source_model_label=row['model'],
                instance_id=row['instance_id'], native_sha256=hashlib.sha256(raw).hexdigest(),
                projected_sha256=hashlib.sha256(dest.read_bytes()).hexdigest(), event_count=len(public),
                provider_omissions=omitted, unhandled_shapes=unknown)


if __name__ == '__main__':
    protocol = json.loads((HERE / 'protocol.json').read_text())
    catalog = json.loads((CATALOG / 'official_catalog.json').read_text())['files']
    jobs = []
    for n, task in enumerate(protocol['task_ids'], 1):
        for role in ['support', 'query']:
            for j, label in enumerate(protocol[role], 1):
                row = next(r for r in catalog if (r['instance_id'],r['model'])==(task,label))
                jobs.append((row,role,f'T{n}-{role[0].upper()}{j}'))
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        rows = list(pool.map(lambda job: run(*job), jobs))
    write(HERE / 'sources.json', rows)
    for row in rows:
        print(row['path'], row['event_count'])
