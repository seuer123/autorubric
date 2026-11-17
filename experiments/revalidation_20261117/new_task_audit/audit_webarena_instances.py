"""Inspect first four eligible official dev IDs, never select by outcome labels.

Public HTTPS downloads only; no model API. Retain goal and initial observation,
not rewards, model reasoning, screenshots, or full execution traces.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import datetime
import hashlib
import json
import sys
import urllib.request

BASE = Path(__file__).resolve().parent
REV = 'b6d17e646009d6cb63d5dd7be78807b680693f61'
LIMIT = 2_000_000


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    cap = 20_000_000 if '--larger-cap' in sys.argv else LIMIT
    tasks = json.loads((BASE / 'official_dev_tasks_without_labels.json').read_text())
    chosen = sorted((x for x in tasks if x['benchmark'] == 'webarena' and len(x['paths']) == 4),
                    key=lambda x: int(x['task_id'].split('.')[-1]))[:4]
    policy = dict(created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  selection='first four numeric official dev task IDs with exactly four indexed model runs; no labels',
                  tasks=[t['task_id'] for t in chosen], max_bytes_per_file=cap,
                  replacement='none', revision=REV, status='data admission audit only, no effect experiment')
    dest = BASE / 'webarena_instance_audit'
    if '--retry-network' in sys.argv:
        dest = dest / 'attempt2_after_network_permission'
        policy['retry_reason'] = 'All initial requests failed DNS in restricted network; same tasks and byte cap.'
    if '--larger-cap' in sys.argv:
        dest = BASE / 'webarena_instance_audit' / 'attempt3_larger_size_cap'
        policy['retry_reason'] = '12/16 exceeded 2 MB after network access. Raise byte cap to 20 MB for the SAME 4 tasks, no outcome-based replacement; exploratory data audit only.'
    dest.mkdir(exist_ok=True)
    policy_file = dest / 'selection.json'
    if policy_file.exists():
        raise RuntimeError('Do not overwrite an executed admission audit')
    policy_file.write_text(json.dumps(policy, indent=2)+'\n')

    def fetch(item):
        task, index, path = item
        url = 'https://huggingface.co/datasets/McGill-NLP/agent-reward-bench/resolve/'+REV+'/'+path
        record = dict(task_id=task, record_index=index, source_path=path, url=url)
        try:
            with urllib.request.urlopen(url, timeout=45) as response:
                raw = response.read(cap+1)
            if len(raw) > cap:
                raise ValueError('file exceeds prespecified byte cap')
            data = json.loads(raw)
            steps = data.get('steps', [])
            first = steps[0] if steps else {}
            visible = {k: first.get(k) for k in ('num', 'url', 'open_pages_urls', 'axtree', 'last_action_error')}
            record.update(status='downloaded', raw_sha256=sha(raw), raw_bytes=len(raw),
                          goal=data.get('goal'), seed=data.get('seed'), model_label=data.get('model'),
                          step_count=len(steps), first_observation=visible,
                          first_observation_sha256=sha(json.dumps(visible,sort_keys=True,ensure_ascii=False).encode()))
        except Exception as exc:
            record.update(status='failed', error=str(exc))
        (dest / (task+'_'+str(index)+'.json')).write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n')
        return record

    items = [(t['task_id'], i, path) for t in chosen for i, path in enumerate(sorted(t['paths']),1)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(fetch,items))
    summary = []
    for task in policy['tasks']:
        group = [r for r in rows if r['task_id'] == task]
        ok = [r for r in group if r['status'] == 'downloaded']
        summary.append(dict(task_id=task, downloaded=len(ok), expected=4,
                            exact_goal_match=len(ok)==4 and len({r['goal'] for r in ok})==1,
                            first_observation_hash_count=len({r['first_observation_sha256'] for r in ok}),
                            step_counts=[r['step_count'] for r in ok],
                            caveat='Equal goals do not prove equal full initial environment; hash differences require semantic inspection.'))
    (dest / 'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(summary,ensure_ascii=False))


if __name__ == '__main__':
    main()
