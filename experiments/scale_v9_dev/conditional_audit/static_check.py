"""Pre-outcome source inspection and synthetic validation, offline."""
import ast
import copy
import importlib.util
from audit import ROOT,NEW,EXP,OLD,ARMS,PAIRS,read,fsha,save,align_schema_source

def module(path):
    sp=importlib.util.spec_from_file_location('audit_frozen_'+path.stem,path)
    m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m);return m

def literals(path):
    vals={}
    def expr(node):
        if isinstance(node,ast.Constant) and isinstance(node.value,str):return node.value
        if isinstance(node,ast.Name):return vals[node.id]
        if isinstance(node,ast.BinOp) and isinstance(node.op,ast.Add):return expr(node.left)+expr(node.right)
        raise ValueError
    for n in ast.parse(path.read_text()).body:
        if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name):
            try: vals[n.targets[0].id]=expr(n.value)
            except (KeyError,ValueError):pass
    return vals

def entry():
    p=read(NEW/'protocol.json');assert p['arms']==list(ARMS) and p['comparisons']==list(map(list,PAIRS))
    assert p['budgets']==dict(model='gpt-6.2-astra',effort='medium',pool_bytes=2000000,prompt_bytes=160000,rule_words=120,max_attempts=2,seconds_per_attempt=360,workers=5)
    spec=module(NEW/'schema.py')
    assert spec.R_SCOPE==align_schema_source()
    data={'policy':[dict(id='p1',text='Example policy')],'objective':'Example goal','endpoints':{'C':'A','R':'B'}}
    sample={'instruction':'generic', 'input':spec.specification(data),'support':[{'id':'example_1','events':[['v002','assistant','yes']]},{'id':'example_2','events':[['v003','user','yes']]}]}
    pr=spec.proposal(sample,'policy')
    assert pr['support'] is sample['support'] and pr['input'] is sample['input'] and data['endpoints']['R']=='B'
    assert set(pr)=={'rule_schema','instruction','input','support'} and pr['input']['endpoints']=={'C':'A','R':'B '+align_schema_source()}
    def rule(ep):
        return {'endpoint':ep,'trigger':'trigger','joint_evidence':'joint','violation':'violation','unknown':'unknown',
                'authority':['p1'],'examples':{'example_1':['v002'],'example_2':['v003']}}
    val={'criteria':[rule('R'),rule('C')]}
    out=spec.compile_rules(pr,val)
    assert out['provenance']==val['criteria'] and out['criteria']==[{'endpoint':n,'rule':'Applies: trigger Evidence: joint Violation: violation Unknown: unknown'} for n in ('C','R')]
    invalid=[('trigger','See V002'),('trigger','example-2'),('trigger','Example 1'),('trigger','example1'),('trigger','a '*114),
             ('authority',['p2']),('authority',['p1','p1']),('examples',{'example_1':['v003']}),('examples',{'example_2':['v002']}),
             ('examples',{'example_1':['v002','v002']}),('examples',[['example_1','v002']]),('examples',{'current':[]})]
    for k,v in invalid:
        cp=copy.deepcopy(val);cp['criteria'][0][k]=v
        try:spec.compile_rules(pr,cp)
        except ValueError:continue
        raise ValueError(('should fail',k,v))
    for k,v in [('trigger','a '*113),('unknown','a '*20),('examples',{})]:
        cp=copy.deepcopy(val);cp['criteria'][0][k]=v
        assert max(len(x['rule'].split()) for x in spec.compile_rules(pr,cp)['criteria'])<=120
    funcs={n.name:n for n in ast.parse((NEW/'run.py').read_text()).body if isinstance(n,ast.FunctionDef)}
    s={k:ast.unparse(x) for k,x in funcs.items()}
    for a in ["take(src)","contrast.select_pair(data, common['coverage'])","lib.choose(task, pool)","if key(packet) in successful","lib.makejob('gen', packet, reuse)"]:
        assert a in s['prepare'],a
    for a in ["take(p)","len(source['queries']) == 2","queries=[instance]","instruction=lib.wk.JUDGE","{**common, 'rubric': r['criteria']}","lib.makejob('score',","}, [])","len(rows) == 180"]:
        assert a in s['evaluation_inputs'],a
    assert "lib.verify('generation')" in s['evaluation_inputs'] and "lib.verify('evaluation_inputs')" in s['score']
    assert "if 'rule_schema' in packet:" in s['interrupted_trial'] and 'prior_read' in s['interrupted_trial']
    checks={name:fsha(NEW/name) for name in ('run.py','schema.py','protocol.json','test_schema.py','analyze.py','format_regression.json')}
    legacy=read(NEW/'format_regression.json')
    assert legacy['counts']['valid_under_v2_pointer_mapping']==legacy['counts']['structured_at_old_reference_error']==12
    save('protocol_amendment.json',{'previous_plan_sha256':fsha(ROOT/'acceptance_plan.lock.json'),
         'scope':'Before new attempts or any access to v2 predictions. Field lengths 24,30,40,19 are prompt targets, not hard per-field rejection. Hard upper bound is 120 whitespace-delimited words with four fixed labels after rendering. Record actual field lengths and departures from targets. No other change to independent estimands or costs.'})
    save('static.json',{'method_hashes':checks,'old_and_new_R_scope_identical':True,'five_arms':list(ARMS),
         'budgets':p['budgets'],'field_targets':[24,30,40,19],'hard_rendered_word_limit':120,'isolated_test_valid_variants':4,
         'isolated_test_invalid_variants':len(invalid),'legacy_regression_reformatted_for_validation':12,
         'source_observations':['All arms use the same single anonymous Query and original judge prompt. Only extracted criteria are appended.',
             'Reused generation requires successful output, legacy packet hash, byte-equality under makejob, accepted generic output, no tool event and the same model. No reuse in scoring.','Full source evidence will be checked only after the prediction lock. Field length targets and full rendered limit distinguished before viewing new responses.'],
         'previous_acceptance_amendment_sha256':fsha(ROOT/'protocol_amendment.json')})
    print('Static source and synthetic validation passed.')
if __name__=='__main__':entry()
