"""Render a self-contained review, exclusively from non-private summaries."""
import json
from pathlib import Path
import sys
from select_pairs import ROOT, read_csv

def table(name):
    return read_csv(ROOT / name)

def index(name):
    return {r['task_id']: r for r in table(name)}

def report():
    tasks = index('controlled.csv')
    histories = index('historical_pairs.csv')
    audit = index('audit_pairs.csv')
    if len(tasks) != 121 or len(histories) != 5 or len(audit) != 82:
        raise ValueError('Revisit narrative before rendering a new set.')
    for name, t in tasks.items():
        t['history'] = histories.get(name)
        t['mismatch'] = audit.get(name,{}).get('failed_check','')
    for r in table('pilot_results.csv'):
        tasks[r['task_id']]['history'].setdefault('trials', []).append(r)
    public = dict(tasks=tasks, summary=table('selection_summary.csv'), pilot=table('pilot_summary.csv'),
                  rules=json.loads((ROOT/'rubrics.json').read_bytes()))
    assert [r['correct'] for r in public['pilot']] == ['7','7','6']
    data = json.dumps(public, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')
    return (ROOT / 'template.html').read_text().replace('/*PUBLIC*/null',data)


if __name__ == '__main__':
    target = Path(sys.argv[1])
    target.write_text(report(), encoding='utf8')
    print(target, target.stat().st_size)
