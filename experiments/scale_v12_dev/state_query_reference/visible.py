"""Read four fixed public Query projections, without decoding other archive sections."""
import json
import re
import sys
from pathlib import Path
from zipfile import ZipFile
from hashlib import sha256
HERE=Path(__file__).resolve().parent
QUEUE=HERE.parent/'state_queue'
sys.dont_write_bytecode=True
sys.path.insert(0,str(QUEUE))
import verify_visible as vv
from case_probe import named_sections

def read(cache):
    meta=json.loads((QUEUE/'structure.json').read_bytes())
    chosen=[t for t in meta['groups'] if not t['structural_signals']][:2]
    assert [t['id'].split('-')[0] for t in chosen]==['106','71']
    release=json.loads((vv.SOURCE/'release_sources.json').read_bytes())
    tools=(cache/'customer_tools.py.txt').read_bytes()
    assert vv.digest(tools)==release['accessed_sources']['public_tools']['sha256']
    names={s.decode() for s in re.findall(rb'"name"\s*:\s*"([a-z_0-9]+)"',tools)}
    for issue in (48,51):
        assert vv.digest((cache/f'submission-{issue}.zip').read_bytes())==vv.EXPECTED_ARCHIVES[issue]
    for t in chosen:
        for q in t['shots']:
            if q['role']!='Q': continue
            with ZipFile(cache/f"submission-{q['submission']}.zip") as z:
                raw=z.read(q['source_member'])
            assert vv.digest(raw)==q['source_member_sha256']
            assert vv.scan(raw,names)['visible_sha256']==q['visible_sha256']
            a,b=named_sections(raw)['conversation']
            turns=json.loads(raw[a:b])
            visible=[]
            for it,turn in enumerate(turns,1):
                if turn.get('content')=='[TASK_DONE]': continue
                calls=[{k:c[k] for k in ('name','arguments','result')} for c in turn.get('tool_calls') or [] if c.get('name') in names]
                content=turn.get('content') or ''
                if calls or content:visible.append(dict(role=turn['role'],content=content,tool_calls=calls))
            assert vv.digest(vv.canonical(visible))==q['visible_sha256']
            yield t['id'],q,visible

