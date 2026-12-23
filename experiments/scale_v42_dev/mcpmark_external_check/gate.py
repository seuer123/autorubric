"""Six result blobs, only after an explicit prediction-lock SHA is supplied for the sealed trial."""
import argparse
from collections import Counter
from hashlib import sha1,sha256
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import build_opener,HTTPRedirectHandler,Request

HERE=Path(__file__).resolve().parent
STUDY=HERE.parent
REPO=STUDY.parents[1]
OLD=STUDY.parent/'scale_v41_dev'
PREFIX=str(STUDY.relative_to(REPO))+'/'
REV='b8a62a98cc3b596c9d2e8a7879478df37a582c46'
DESIGN='9945f719dfde9d351f605d208d2bdbbbee52cba46e832b2dc711ef1d99e096af'
V41='4fdcd42276129bcddcba763dd0878cf13dcd9b0ff76edee7378cce8ff7810be7'
AUDIT='99dfcece24cdcd0f8cf259759c43683d7061a20e2aef4b835e99a4cba0c08e0b'
ARMS=('random','coverage','same_pair','candidate')
ENDPOINTS=('C','R')
TOP={'model','service','task','runs'}
RUN={'success','error_message','execution_time','token_usage','turn_count'}

def sha(b):return sha256(b).hexdigest()
def digest(p):return sha(p.read_bytes())
def load(p):return json.loads(p.read_bytes())
def save(p,x):
    encoded=(json.dumps(x,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
    if p.exists():
        if p.read_bytes()!=encoded:raise ValueError('refusing to alter existing '+p.name)
    else:
        with p.open('xb') as f:f.write(encoded)
def check(condition, reason):
    if not condition:raise ValueError(reason)
def check_files(base,files):
    for key,val in files.items():
        path=(base/key).resolve()
        check(path.is_relative_to(base.resolve()) and path.is_file() and digest(path)==val,'file mismatch '+key)

def registration():
    a=STUDY/'mcpmark_reference'
    check(digest(a/'delivery.lock.json')==AUDIT and digest(STUDY/'design.lock.json')==DESIGN and digest(OLD/'delivery.lock.json')==V41,'prior anchor mismatch')
    check(digest(a/'audit.json')==load(a/'delivery.lock.json')['files']['audit.json'],'source map changed')
    audit=load(a/'audit.json')
    rows=[]
    for r in audit['v41_six']:
        service,slug=r['key'].split('/');q=r['roles']['Q1'];f=q['unopened_official_model_result_blob']
        check(q['model']=='gpt-5-5-xhigh' and f['path']==f'verified/model_results/{q["model"]}/{slug}.json' and 0<f['bytes']<4096,'source outside whitelist')
        rows.append({'task':r['opaque_task'],'public_key':r['key'],'service':service,'slug':slug,'model':q['model'],'published_run':'run-1','official_result':f,'messages_git_blob':q['archive_trace_blob']['git_blob']})
    check(len(rows)==len({r['task'] for r in rows})==6,'six existing Q roles required')
    scope={'notion':'Verifier may test only selected properties, cardinalities or locations. Compare native object identity and final state separately.',
           'filesystem':'Verifier may use a fixed fixture, text patterns or tolerant layout. An official pass does not certify every requested byte, time or formatting condition.',
           'postgres':'Verifier may compare selected returned rows and aggregate numbers, with numeric tolerance, independently of all requested SQL schema/ordering/calculation conventions.'}
    ref_locks={n:load(OLD/'delivery.lock.json')['files'][n] for n in ['reference/reader_a/delivery.lock.json','reference/reader_b/reference.lock.json']}
    gate=OLD/'version_gate'
    ver_lock=gate/'results.lock.json';check(digest(ver_lock)=='22b38ae911bb3b5393592ab66407348fd3f806c68e86d3c25e13b55034fab271' and digest(gate/'comparisons.json')==load(ver_lock)['files']['comparisons.json'],'version receipts drift')
    vm={v['task']:v['matches'] for v in load(gate/'comparisons.json')['rows']}
    for row in rows:
        m=vm[row['public_key']]
        row['definition_scope']={'static_harness_release_full_match':m['definition_all_exact'],'prompt_bytes_equal':m['prompt_exact'],'verifier_bytes_equal':m['verifier_exact'],'native_session_content_link_attested':False,'reports_endpoint_covered':False,'predicate_scope':scope[row['service']]}
    return {'six_existing_queries':rows,'source_commit':REV,'source_repo':'eval-sys/mcpmark-experiments','v42_design_lock':DESIGN,'v41_reference_delivery_lock':V41,'v41_shard_locks':ref_locks,'source_binding_audit_lock':AUDIT,
            'strict_schema':{'top_level_keys':sorted(TOP),'run_entry_keys':sorted(RUN),'run_key_exactly':'run-1','required_types':{'success':'JSON Boolean','error_message':'JSON null or string, only type/presence released','execution_time':'number','token_usage':'object','turn_count':'integer'}},
            'access':'Before any request, require manual root notice and exact SHA of v42 predictions.lock.json, rehash every named file, require the complete planned grid without decoding prediction states for analysis. Fetch exactly once per registered result path with no redirects, no retry or fallback. Verify declared size and Git blob SHA before parsing. A missing/malformed/unexpected shape or identity yields an unknown external position; never emit arbitrary payload or error string. Never read cross-model task_results, native stdout or any other role.',
            'analysis':'Official Boolean is separate from independent v41 task_completion and from every v42 prediction. Concordant/divergent only when reference is satisfied/violated and valid official Boolean; otherwise reference indeterminate or official unavailable. False is an opaque benchmark failure; it may include technical exceptions and is not an endpoint violation. Preserve published success even if error_message is a string. Report source/coverage limitations and exactly six slots. Do not infer per-predicate or reports labels, update readers, or grade methods.'}

def check_registration():
    p=HERE/'registration.lock.json';l=load(p);check_files(HERE,l['files'])
    reg=load(HERE/'registration.json');check(reg==registration(),'registered recipe drift');return reg

def validate_lock(root, path, expected):
    check(isinstance(expected,str) and len(expected)==64,'explicit sealed SHA required')
    check(path.is_file() and digest(path)==expected,'prediction lock missing or mismatched')
    files=load(path)['files'];check(isinstance(files,dict) and files,'invalid prediction lock files')
    check_files(root,files);return files

def predictions_gate(expected,tasks):
    p=STUDY/'predictions.lock.json'
    files=validate_lock(REPO,p,expected)
    for n in ('evaluation_inputs.lock.json','predictions.json','score_costs.json'):
        check(PREFIX+n in files,'missing prediction-lock entry '+n)
    check(digest(STUDY/'design.lock.json')==DESIGN,'method changed')
    ancestors=[('evaluation_inputs','generation'),('generation','design')]
    for prev,child in ancestors:
        fk=load(STUDY/(prev+'.lock.json'))['files'];name=PREFIX+child+'.lock.json'
        check(fk.get(name)==digest(STUDY/(child+'.lock.json')),'missing upstream lock '+prev+' -> '+child)
    positions=load(STUDY/'predictions.json');expected_keys={(t,a,e) for t in tasks for a in ARMS for e in ENDPOINTS}
    check(len(positions)==len(expected_keys) and {(r['task'],r['arm'],r['endpoint']) for r in positions}==expected_keys,'incomplete locked 48 positions')
    return {'prediction_lock_sha256':digest(p),'covered_files_verified':len(files),'grid_positions':len(positions),'predictions_sha256':files[PREFIX+'predictions.json']}

def no_duplicate(items):
    d={}
    for k,v in items:
        if k in d:raise ValueError('duplicate JSON key')
        d[k]=v
    return d

def projection(raw,e):
    empty={'status':'unavailable','success':None,'error_message_present':None,'error_message_type':None}
    def bad(code,p=None,t=None):return {**empty,'reason':code,'error_message_present':p,'error_message_type':t}
    b=e['official_result']
    if len(raw)!=b['bytes']:return bad('byte_count_mismatch')
    if sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()!=b['git_blob']:return bad('git_blob_mismatch')
    try: x=json.loads(raw,object_pairs_hook=no_duplicate,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('nonfinite JSON number')))
    except (ValueError,UnicodeError):return bad('invalid_json')
    if type(x)!=dict or set(x)!=TOP:return bad('unexpected_top_level_fields')
    if (x['model'],x['service'],x['task'])!=(e['model'],e['service'],e['slug']):return bad('identity_mismatch')
    if type(x['runs'])!=dict or set(x['runs'])!={e['published_run']}:return bad('unexpected_run_keys')
    r=x['runs'][e['published_run']]
    if type(r)!=dict:return bad('unexpected_run_shape')
    present='error_message' in r
    name='absent' if not present else {type(None):'null',str:'string',int:'number',float:'number',bool:'boolean',list:'array',dict:'object'}.get(type(r['error_message']),'other')
    if set(r)!=RUN:return bad('unexpected_run_fields',present,name)
    if name not in ('null','string') or type(r['success'])!=bool or type(r['execution_time']) not in (float,int) or type(r['turn_count'])!=int or type(r['token_usage'])!=dict:return bad('unexpected_scalar_type',present,name)
    return {'status':'available','reason':None,'success':r['success'],'error_message_present':present,'error_message_type':name}

def concordance(official,reference):
    if official is None:return 'official_unavailable'
    if reference not in ('satisfied','violated'):return 'reference_indeterminate'
    return 'direction_agrees' if (reference=='satisfied')==official else 'direction_differs'

def references():
    check(digest(OLD/'delivery.lock.json')==V41,'reference root mismatch')
    f=load(OLD/'delivery.lock.json')['files'];result={}
    for name in ['reference/reader_a/delivery.lock.json','reference/reader_b/reference.lock.json']:
        link=OLD/name;check(digest(link)==f[name],'reference shard lock mismatch')
        path=link.parent/'reference.json';check(digest(path)==load(link)['files']['reference.json'],'reference data mismatch')
        for r in load(path)['rows']:
            if r['endpoint']!='task_completion':continue
            check(r['task'] not in result and r['state'] in ('satisfied','violated','unknown','not_applicable'),'invalid independent state')
            result[r['task']]=r['state']
    return result

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def run(expected):
    reg=check_registration();rows=reg['six_existing_queries'];protected=predictions_gate(expected,[r['task'] for r in rows])
    check(not (HERE/'network_access_started.json').exists(),'previous registered retrieval already began')
    ref=references();check(set(ref)=={r['task'] for r in rows},'reference join differs')
    save(HERE/'network_access_started.json',protected)
    results=[];opener=build_opener(NoRedirect())
    for r in rows:
        b=r['official_result'];url=f'https://raw.githubusercontent.com/{reg["source_repo"]}/{REV}/'+b['path']
        source_hash=None
        try:
            req=Request(url,headers={'User-Agent':'MCPMark-six-development-reference-audit'})
            with opener.open(req,timeout=18) as response:raw=response.read(b['bytes']+1)
            v=projection(raw,r);source_hash=sha(raw) if v['reason'] not in ('git_blob_mismatch','byte_count_mismatch') else None
            del raw
        except (OSError,HTTPError,URLError) as ex:
            code=ex.code if isinstance(ex,HTTPError) else None
            v={'status':'unavailable','reason':'http_'+str(code) if code is not None else 'transport_failure','success':None,'error_message_present':None,'error_message_type':None}
        results.append({'task':r['task'],'public_key':r['public_key'],'model':r['model'],'service':r['service'],'published_run':r['published_run'],'official':v,'official_result_git_blob':b['git_blob'],'verified_response_sha256':source_hash,'secondary_independent_completion':ref[r['task']],'comparison':concordance(v['success'],ref[r['task']])})
    save(HERE/'results.json',{'rows':results,'prediction_gate':protected,'registered_slots':6,'attempts':6,'per_run_key_access':'published run-1, single fixed Q model','counts':dict(Counter(r['comparison'] for r in results)),'compared_method_predictions':False,'reference_updates':0})
    save(HERE/'results.lock.json',{'files':{name:digest(HERE/name) for name in ('registration.lock.json','network_access_started.json','results.json')},**protected})
    print('six registered official requests completed; results lock',digest(HERE/'results.lock.json'))

def selftest():
    import tempfile
    from copy import deepcopy
    s={'model':'toy','slug':'toy','service':'toy','published_run':'run-1'}
    r={'success':True,'error_message':'EXCLUDED_PRIVATE_TEST_MARKER','execution_time':1,'turn_count':1,'token_usage':{}}
    x={'model':'toy','task':'toy','service':'toy','runs':{'run-1':r}}
    def check_example(x):
        raw=json.dumps(x).encode();entry={**s,'official_result':{'bytes':len(raw),'git_blob':sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()}}
        p=projection(raw,entry);assert 'EXCLUDED_PRIVATE_TEST_MARKER' not in json.dumps(p)
        assert projection(raw+b'x',entry)['reason']=='byte_count_mismatch'
        return p
    assert check_example(x)['success'] is True
    for field,value,expected in [('success',1,'unexpected_scalar_type'),('error_message',42,'unexpected_scalar_type')]:
        y=deepcopy(x);y['runs']['run-1'][field]=value;assert check_example(y)['reason']==expected
    y=deepcopy(x);del y['runs']['run-1']['error_message'];assert check_example(y)['error_message_present'] is False
    y=deepcopy(x);y['task']='other';assert check_example(y)['reason']=='identity_mismatch'
    assert concordance(False,'unknown')=='reference_indeterminate' and concordance(None,'satisfied')=='official_unavailable'
    with tempfile.TemporaryDirectory(dir=HERE) as temp:
        d=Path(temp);(d/'data').write_bytes(b'x');save(d/'proof',{'files':{'data':digest(d/'data')}});s=digest(d/'proof')
        validate_lock(d,d/'proof',s);(d/'data').write_bytes(b'y')
        try:validate_lock(d,d/'proof',s)
        except ValueError:pass
        else:raise AssertionError('gate accepted altered covered file')
    print('Offline shape, identity, redaction, ordinal association and tamper checks passed.')

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=('freeze','selftest','read'));parser.add_argument('--sealed-prediction-sha')
    args=parser.parse_args()
    if args.mode=='selftest':selftest()
    elif args.mode=='freeze':
        selftest();save(HERE/'registration.json',registration());save(HERE/'registration.lock.json',{'files':{k:digest(HERE/k) for k in ('registration.json','gate.py')}});print(digest(HERE/'registration.lock.json'))
    else:
        if not args.sealed_prediction_sha:raise SystemExit('exact prediction-lock SHA required')
        run(args.sealed_prediction_sha)
