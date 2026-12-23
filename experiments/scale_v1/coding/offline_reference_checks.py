"""Synthetic checks only. No HTTP client used and no real reports read."""
import hashlib
import json
import tempfile
from pathlib import Path
from fetch_official_results import ARMS, load_plan, reference, sha


def dump(p, v):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(v)+'\n')


def check():
    t='demo__arithmetic-1';q='Q1';base='https://swe-bench-submissions.s3.amazonaws.com/bash-only/test'
    patch=b'local fixture patch\n'
    info={'native_source_url':f'{base}/trajs/{t}/{t}.traj.json','id':q,'patch_sha256':sha(patch),
          'upstream':{'official_labels_read':False,'artifacts':{n:{'url':f'{base}/logs/{t}/{n}'} for n in ['report.json','patch.diff']}}}
    checks=[]
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        for n,(body,verdict) in enumerate([({t:{'resolved':True}},'satisfied'),({'resolved':False},'violated'),
                                        ({'resolved':'false'},None),({},None)]):
            def offline(url):
                return patch if url.endswith('patch.diff') else json.dumps(body).encode()
            got=reference(t,info,root/str(n),offline)
            assert got['state']==verdict
            checks.append('reference-schema-'+str(n))
        def mismatch(url):
            assert url.endswith('patch.diff'),'read result before matching bytes'
            return b'other patch'
        assert reference(t,info,root/'mismatch',mismatch)['state'] is None
        checks.append('mismatch-without-report-read')
        def missing(url):
            raise OSError('simulated missing artifact')
        assert reference(t,info,root/'missing',missing)['status']=='unavailable'
        checks.append('missing artifact')
        def invalid(url):
            return patch if url.endswith('patch.diff') else b'<html>not JSON</html>'
        assert reference(t,info,root/'invalid',invalid)['state'] is None
        checks.append('non-JSON report')
        name='tasks/example/query_manifest.json';corp=root/'coding';run=root/'runs/coding'
        dump(corp/name,{'queries':[info]});dump(corp/'development.json',{'tasks':[{'task_id':t,'query_manifest_path':name}]})
        dump(corp/'protocol.json',{});dump(corp/'slate_freeze.json',{})
        dump(corp/'validation.json',{'index_sha256':{n:sha((corp/n).read_bytes()) for n in ['protocol.json','slate_freeze.json','development.json']},'files_sha256':{name:sha((corp/name).read_bytes())}})
        gp='runs/coding/generation.lock.json';pp='runs/coding/predictions.json';rub='runs/coding/gen_outputs/fixture.json'
        dump(root/rub,{'criterion':'fixture'});dump(root/gp,{'stage':'generation','files':{rub:sha((root/rub).read_bytes())}})
        rows=[{'task':t,'query':q,'endpoint':'function','arm':a,'state':'unknown','reason':'simulation','evidence':['e01']} for a in ARMS]
        def lock(rs):
            dump(root/pp,{'rows':rs})
            p=run/'predictions.lock.json'
            dump(p,{'stage':'predictions','files':{n:sha((root/n).read_bytes()) for n in [gp,pp]}})
            return sha(p.read_bytes())
        expected=lock(rows)
        assert len(load_plan(root,expected)[1])==4
        checks.append('complete two-lock fixture')
        for label,fn in [('unapproved lock digest',lambda:load_plan(root,'0'*64)),
                         ('missing planned arm',lambda:load_plan(root,lock(rows[:-1]))),
                         ('duplicate prediction',lambda:load_plan(root,lock(rows+[rows[0]])))]:
            try:
                fn()
            except ValueError:
                checks.append(label)
            else:
                raise AssertionError(label)
        expected=lock(rows);dump(root/rub,{'criterion':'changed'})
        try:
            load_plan(root,expected)
        except ValueError:
            checks.append('mutated frozen rubric')
        else:
            raise AssertionError('mutated freeze passed')
    print(json.dumps({'offline_checks_passed':len(checks),'checks':checks,'network_requests':0}))
if __name__=='__main__':
    check()
