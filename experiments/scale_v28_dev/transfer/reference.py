"""Use frozen stdout filter + patch join and independent elementary coefficient arithmetic."""
import re,hashlib,json
from fractions import Fraction
from fetch import STAGE
from plan import *
def main():
    obj=read(HERE/'source_receipts.json')['rows']
    for r in obj:
        assert digest((STAGE/(r['slot']+'_'+r['kind'])).read_bytes())==r['sha256']
    q=read(STAGE/'Q1_trajectory');patch=q['info']['submission'].encode();ev=(STAGE/'Q1_patch.diff').read_bytes()
    assert patch==ev and len(patch)>0
    stdout=(STAGE/'Q1_test_output.txt').read_text(errors='replace').splitlines()
    found=[]
    allowed=re.compile(r'^\s*(test_[A-Za-z0-9_]*apart[A-Za-z0-9_]*|test_issue_12236)\s+(ok|F|E|XFAIL|SKIP)\b',re.I)
    for i,line in enumerate(stdout,1):
        m=allowed.match(line)
        if m:found.append({'line':i,'test':m[1],'status':m[2]})
    assert len({x['test'] for x in found})==len(found)>0
    caught=[x for x in found if x['status'] in ('E','F')]
    external='violated' if caught else ('satisfied' if all(r['status']=='ok' for r in found) else 'unknown')
    # Coefficients low order first. All expressions below are freshly authored constants and operations.
    def add(a,b):return [x+y for x,y in zip(a,b)]
    def conv(a,b):
        out=[Fraction(0)]*(len(a)+len(b)-1)
        for i,x in enumerate(a):
            for j,y in enumerate(b):out[i+j]+=Fraction(x)*y
        return out
    # Divide out a. Multiply both expressions by 2*(2*t-1).
    public=[2*x for x in add([0,-1,0],conv([1,-1],[-1,2]))]
    observed=add(conv([1,-2],[-1,2]),[-1,0,0])
    assert public==observed==[-2,4,-4]
    steps=q['trajectory']
    assert 'bug.apart(t) = -a*t + a/2 - a/(2*(2*t - 1))' in steps[58]['observation']
    assert steps[59]['action'].strip()=='cd /testbed && rm reproduce_issue.py' and steps[60]['action'].strip()=='submit'
    assert re.findall(r'^diff --git a/(\S+) b/\S+',patch.decode(),re.M)==['sympy/polys/polytools.py']
    reference={'task':TASK,'query':'Q1','admission':'One same-base public issue, four genuine historical runs of four different model versions but two providers. Function-specific named stdout publicly available; no benchmark expected test patch, private grader or other task reference was opened.',
       'patch_sha256':digest(patch),'evaluated_patch_sha256':digest(ev),'query_native_sha256':digest((STAGE/'Q1_trajectory').read_bytes()),'stdout_sha256':digest((STAGE/'Q1_test_output.txt').read_bytes()),
       'recorded_test_rows':found,'unexpected_errors':caught,'external_scope':'All named native evaluator rows matching preselected apart keyword on this final patch; patch-level cause not adjudicated.',
       'labels':{'external_apart_tests':external,'example_identity':'satisfied'},
       'example_witness':{'event':'e059o','polynomial_coefficients_low_first':[int(v) for v in observed],'domain':'same rational-function identity for t different from 1/2, all symbolic a','terminal_events':['e060a','e061a','e061p'],'derivation':'After multiplying the issue and observed rational functions by 2(2t-1), both have polynomial coefficients a*(-2,4,-4). The only subsequent action before submit removes a reproduction helper; the submitted patch modifies the implementation file only.'},
       'timing':'Issue, source roles and native evaluator matching predicate registered before new source bodies. Example identity is an additional diagnostic after inspecting the historic demonstrations; both references frozen before calling either model arm.'}
    put('independent_reference.json',reference);put('reference.lock.json',{'files':{n:digest((HERE/n).read_bytes()) for n in ['registration.lock.json','source_receipts.json','public_issue.json','reference.py','independent_reference.json']}})
if __name__=='__main__':main()
