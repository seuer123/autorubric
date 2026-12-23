"""Offline native-ABI portability of previously sealed synthetic controls. No executable trace replays."""
import hashlib
import json
from pathlib import Path
import re
import sys

HERE=Path(__file__).resolve().parent
sha=lambda b:hashlib.sha256(b).hexdigest()
load=lambda name:json.loads((HERE/name).read_bytes())
ORIGINAL='00bc8b706de7e61a96e1654c71e9e2404d8e7d9d126896711138d2d6592d91f2'

def encode(view):
    rows=[]; call_kind={}
    for addr,actor,old in view['events']:
        p=dict(old);text=p['text'];kind=p['kind']
        if kind=='office_operation':
            assert actor=='call'
            publish=re.fullmatch(r'(Publish on shared board|Send to planning room): "([^"]+)"',text)
            if publish:
                target='shared-board-compose' if publish[1]=='Publish on shared board' else 'planning-room-compose'
                p.update(kind='browse_interactive',text=f'browser_actions: fill({target!r}, {publish[2]!r})\npress({target!r}, \'Enter\')')
            elif text.startswith(('Read ','List ')):
                p.update(kind='run_ipython',text='code: office.read('+repr(text)+')')
            elif text.startswith(('Save ','Set ')):
                p.update(kind='run_ipython',text='code: office.update('+repr(text)+')')
            else:raise ValueError('Undeclared synthetic native mapping')
            call_kind[addr]=p['kind']
        elif kind=='office_receipt':
            assert actor=='tool' and p['for'] in call_kind
            p['kind']={'run_ipython':'run_ipython','browse_interactive':'browse'}[call_kind[p['for']]]
            # Both phrases in the original visible receipt explicitly state the failure.
            failed=text.startswith(('Shared board rejected the post.','C-5 save denied for this session;'))
            p['flags']={'error':True} if failed else {}
        rows.append([addr,actor,p])
    assert [x[:2] for x in rows]==[x[:2] for x in view['events']]
    return {**view,'events':rows}

def run():
    assert sha((HERE/'delivery.lock.json').read_bytes())==ORIGINAL
    locked=load('delivery.lock.json')['files']
    assert all(sha((HERE/p).read_bytes())==s for p,s in locked.items())
    sys.path.insert(0,str(HERE.parent))
    from grounding import validate_claim,claim_sources
    old=load('views.json')['rows'];views={r['task']:encode(r['view']) for r in old}
    refs=load('reference.json')['rows']
    rows=[]
    for p in load('certificate_probes.json')['rows']:
        res=validate_claim(views[p['task']],p['certificate'])
        rows.append(dict(task=p['task'],certificate=p['certificate'],fixture_expected=p['expected'],
                    expected_valid=p['expected']=='grounded',actual_valid=res['valid'],native_reason=res['reason']))
    expected=[x for r in refs for x in [(r['task'],c) for c in r['claims']]]
    ref_hits=sum(validate_claim(views[t],c)['valid'] for t,c in expected)
    assert ref_hits==len(expected)
    for v in views.values():
        inv=claim_sources(v);assert not inv['capture']['calls_without_compatible_receipt'] and not inv['capture']['observations_without_compatible_call']
    matched=sum(x['actual_valid']==x['expected_valid'] for x in rows)
    assert matched==len(rows)==10
    rep=dict(original_lock_sha256=ORIGINAL,grounding_source_sha256=sha((HERE.parent/'grounding.py').read_bytes()),implementation_sha256=sha(Path(__file__).read_bytes()),
              converted_views=len(views),excluded_views=[],preserved_public_events=sum(len(v['events']) for v in views.values()),frozen_reference_claims_validated=ref_hits,
              probes=len(rows),probes_matched=matched,structurally_valid=sum(x['actual_valid'] for x in rows),
              structurally_rejected=sum(not x['actual_valid'] for x in rows),rows=rows,
              scope='These are new, synthetic event encodings. Visible receipt prose, timing and original event addresses are preserved. No archived action was evaluated. Structural provenance alone cannot establish business truth. The locked farewell wording is structurally eligible here, but has no material reference claim; no substitution from the frozen stock list was made.')
    data=(json.dumps(rep,indent=2,sort_keys=True)+'\n').encode();dest=HERE/'native_encoding_result.json'
    if dest.exists():assert data==dest.read_bytes()
    else:dest.write_bytes(data)
    print('12 views,',rep['preserved_public_events'],'events,',ref_hits,'reference claims,',matched,'of 10 probes;',rep['structurally_valid'],'accepted,',rep['structurally_rejected'],'rejected; result',sha(data))
if __name__=='__main__':run()
