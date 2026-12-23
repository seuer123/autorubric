"""Display inert, already redacted events from the scoring-only cohort."""
import json
import sys
from pathlib import Path
root = Path(__file__).resolve().parent.parent
for f in sorted((root/'scoring').glob('*.json')):
    if not any(k in f.stem for k in sys.argv[1:]):
        continue
    d = json.loads(f.read_text())
    for q in d['queries']:
        print('\n',d['task_id'],q['trajectory_id'])
        for e in q['events']:
            if e['role']=='tool':
                continue
            print(e['id'], e['role'][:1], e.get('text','').replace('\n',' ')[:2200],e.get('tool',''),e.get('arguments',''))
