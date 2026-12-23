"""Unpack only the frozen unused Support coordinates. Use archived formal projection definitions."""
from register import *
import ast
from types import SimpleNamespace

sys.path.insert(0,str(EXP/'scale_v1/tool'))
import build_sample as v1
from collections import Counter
FIELDS=re.compile(rb'(?m)^    "([a-zA-Z_]+)": ')
INFO=re.compile(rb'(?m)^      "([a-zA-Z_]+)": ')

def select_implementation(p,names,environment):
    tree=ast.parse(p.read_bytes())
    use=[]
    for node in tree.body:
        if isinstance(node,(ast.FunctionDef,ast.ClassDef)) and node.name in names:
            use.append(node)
        if isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name) and node.targets[0].id in names:
            use.append(node)
    if len(use)!=len(names):raise ValueError('Incomplete source bindings')
    env=dict(environment)
    exec(compile(ast.Module(body=use,type_ignores=[]),str(p),'exec'),env)
    return SimpleNamespace(**{n:env[n] for n in names})

def subfield(raw,regex,k,end):
    m=list(regex.finditer(raw));i=next(i for i,x in enumerate(m) if x[1].decode()==k)
    return raw[m[i].end():m[i+1].start() if i+1<len(m) else end].strip().removesuffix(b',').rstrip()

def project(create=False,cache=CACHE):
    a=register(False,cache)
    helpers=select_implementation(FORMAL/'prepare.py',{'EXTRA','ENDING','INTRO','PRIVATE_MARKUP','SUPPORT_TOOLS','MASK','need','safe_events','Scrubber','neutral','project'},dict(re=re,Counter=Counter,v1=v1))
    def fp(events):return v1.sha([{k:v for k,v in e.items() if k!='id'} for e in events])
    linkage=select_implementation(EXP/'scale_v2_dev/admission/tool/call_linkage_diagnostic_v2.py',{'trace_checks'},dict(v1=v1,tfp=fp))
    fixed=checked(FORMAL,'source_roles.json')['rows'];old=checked(COHORT,'candidate_runs.json')
    native={r['source_record_sha256'] for r in fixed}|{r['native_sha256'] for r in old}
    visible={r['visible_source_sha256'] for r in fixed}|{r['visible_sha256'] for r in old}
    neutral={r['neutral_visible_sha256'] for r in fixed};safe={r['role_projection_sha256'] for r in fixed}
    coord=defaultdict(dict)
    for row in a['tasks']:
        for x in row['registered_remaining']:coord[x['source_file']][x['index']]=(row,x)
    adm=defaultdict(list);readouts=[]
    for m in a['archives']:
        filename=Path(m['path']).name
        if filename not in coord:continue
        b=(cache/filename).read_bytes();assert sha(b)==m['sha256'];marks=list(HEAD.finditer(b))
        for i,(t,x) in sorted(coord[filename].items()):
            assert not x['old_role']
            if x['trial_quarantined']:
                readouts.append({**x,'task':t['task'],'exclusions':['query_trial_quarantine']});continue
            obj=object_at(b,marks,i);assert sha(obj)==x['record_sha256'] and x['record_sha256'] not in native
            end=obj.rindex(b'\n  }');info=subfield(obj,FIELDS,'info',end)
            scene=sha(subfield(info,INFO,'task',info.rindex(b'\n    }')));assert scene==t['scene_sha256']
            msgs=json.loads(subfield(obj,FIELDS,'traj',end))
            rec={'traj':msgs}
            ok,terminal=v1.completion_status(rec);raw=v1.without_origin_fields(msgs)
            fp0,flags=linkage.trace_checks(rec);assert fp0==fp(raw)
            reused=not flags.pop('no_completed_call_id_reuse')
            nf=helpers.neutral(raw);reasons=[]
            if not ok:reasons.append(terminal)
            if not any(e['role']=='assistant' and e.get('text') for e in raw):reasons.append('missing_user_facing_assistant_message')
            reasons.extend(k for k,val in flags.items() if not val)
            if fp0 in visible:reasons.append('shared_full_visible_fingerprint')
            if nf in neutral:reasons.append('shared_reasoning_scrubbed_fingerprint')
            oldgen=FORMAL/t['generation']['path'];assert h(oldgen)==t['generation']['sha256']
            g=read(oldgen);assert 'queries' not in g and len(g['support_pool'])==8
            if v1.policy_lines(msgs[0]['content'].strip())!=g['policy']:reasons.append('policy_mismatch')
            role=None;projection=None
            if not reasons:
                role=f"S{9+len(adm[t['alias']]):02d}";p,counts=helpers.project(role,raw,t['source_task'] if 'source_task' in t else t['task'])
                assert all(set(e)<=helpers.SUPPORT_TOOLS for e in p['events']) and all('text' not in e or not helpers.PRIVATE_MARKUP.search(e['text']) for e in p['events'])
                # The model-visible alias is not proof of identity; substitute every existing formal alias to compare.
                if any(v1.sha({'trajectory_id':name,'events':p['events']}) in safe for name in ('current',*(f'S{j:02d}' for j in range(1,11)))):
                    reasons.append('same_formal_safe_stream')
                if not reasons:
                    adm[t['alias']].append(p);native.add(x['record_sha256']);visible.add(fp0);neutral.add(nf)
                    projection=v1.sha(p);safe.add(projection)
            readouts.append({**x,'task':t['task'],'alias':t['alias'],'scenario_sha256':scene,'terminal_reason':terminal,'completed_id_reuse_only':reused,
             'visible_sha256':fp0,'neutral_sha256':nf,'admitted':not reasons,'role':role if not reasons else None,'role_projection_sha256':projection,'exclusions':reasons})
    assert len(readouts)==sum(len(x['registered_remaining']) for x in a['tasks'])==94
    # Reject source-candidate clones without preferentially accepting the first one.
    for k in ('record_sha256','visible_sha256','neutral_sha256'):
        values=[x[k] for x in readouts if k in x];assert len(set(values))==len(values),('nonunique_candidate_requires_symmetric_rejection',k)
    files={}
    for t in a['tasks']:
        alias=t['alias'];n='additions/'+alias+'.json';p=OUT/n
        write(p,{'task_id':alias,'base_generation_sha256':t['generation']['sha256'],'support_additions':adm[alias]},create);files[n]=h(p)
    write(OUT/'eligibility.json',{'rows':readouts,'formal_existing_role_hashes_compared':470,'prior18_raw_fingerprints_compared':216,
      'prior18_canonical_reasoning_scrubbed_crosscomparison_available':False,'opened_held_query_count':0,'extra_model_calls':0},create)
    files['eligibility.json']=h(OUT/'eligibility.json');files['admission.lock.json']=h(OUT/'admission.lock.json')
    files['project_extra.py']=h(OUT/'project_extra.py')
    write(OUT/'materials.lock.json',{'files':files,'formally_verified_projection_source':h(FORMAL/'prepare.py')},create)
    return readouts
if __name__=='__main__':
    rows=project('--create' in sys.argv);print(Counter(x['admitted'] for x in rows),Counter(re for x in rows for re in x['exclusions']))
