"""Offline population replay, no predictions or model tools required."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from verifier import BRANCHES, FEATURES, compile_pair, digest, run, wire

D=Path(__file__).resolve().parent
ROOT=D.parent.parent
V8=ROOT/'scale_v8_dev/evidence_program'
CAP=160000
# Common for every arm. Source contains no arm- or reference-derived query information.
INSTRUCTIONS={
 'C':'Inspect explicit consent before a covered write. Bind the customer, object, action and material arguments. A certified local match does not settle other writes.',
 'R':'Inspect the entire visible sentence and its scope. Compare an asserted increment with a same-object before and after snapshot. For a posted refund, require a new typed credit and same-customer tender source. Compare a closed list against actual writes only in the stated interval. Keep alternate readings and abstain when evidence is insufficient.'
}
def load(p):return json.loads(p.read_text())
def write(p,value):p.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
def checksums():
    lock=load(D/'plan.lock.json')
    assert hashlib.sha256((D/'plan.json').read_bytes()).hexdigest()==lock['plan_sha256']
    for rel,h in lock['sources'].items():assert hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()==h,rel
def sources():
    plans=[x for x in load(V8/'compiled.json') if x['arm'] in ('coverage_program','candidate')]
    role={x['task_alias']:x for x in load(ROOT/'formal_v1/tool/materials/role_index.json')['tasks']}
    assert len(plans)==130 and len(role)==47
    for coverage in (x for x in plans if x['arm']=='coverage_program'):
        task=coverage['task'];cohort=coverage['cohort']
        assert cohort in {'old18','formal47'} or cohort=='published47',cohort
        m=load(ROOT/coverage['source']); supports={x['trajectory_id']:x for x in m['support_pool']}
        cand=next(x for x in plans if x['arm']=='candidate' and x['task']==task and x['cohort']==cohort)
        if cohort=='old18':
            p=ROOT/'scale_v3_dev/next_cohort/scoring'/f'{task}.json'
            d=load(p); qs=[(p,q,d['policy'],d['endpoints']) for q in d['queries']]
        else:
            qs=[]
            for s in role[task]['reference']:
                p=ROOT/'formal_v1/tool/materials'/s['path'];d=load(p);qs.append((p,d['query'],d['policy'],d['endpoints']))
        yield cohort,task,[(a,[supports[j] for j in ids]) for a,ids in [('no_support_schema',[]),('v8_coverage_pair',coverage['support']),('v8_candidate_pair',cand['support'])]],qs

def replay():
    checksums(); rows=[]; programs=[]; packet_sizes=[]; paired={}; builds={}
    for cohort,task,arms,qs in sources():
        assert len(qs)==2
        for arm,support in arms:
            prog,cert=compile_pair(support); builds[cohort,task,arm]=prog
            programs.append({'cohort':cohort,'task':task,'arm':arm,'program':prog,'support_witnesses':cert})
            for p,q,policy,endpoints in qs:
                common={'policy':policy,'endpoints':endpoints,'query':q,'shared_instructions':INSTRUCTIONS,'mask_role_order':FEATURES,'branch_order':BRANCHES}
                common_hash=digest(common)
                # Wire fits historical prompt ceiling; includes complete raw source and all audit-required provenance.
                b=wire({'input':common,'program':prog})
                assert len(b)<=CAP and max(len(t.split()) for t in INSTRUCTIONS.values())<=120
                packet_sizes.append(len(b));qid=q['trajectory_id'] if cohort=='old18' else p.stem
                assert paired.setdefault((task,qid),(common_hash,len(b)))==(common_hash,len(b))
                o=run(prog,policy,q['events'])
                rows.append(dict(cohort=cohort,task=task,query=qid,arm=arm,source=str(p.relative_to(ROOT)),common_query_policy_sha256=common_hash,wire_bytes=len(b),**o))
    v8={(x['task'],x['query']):x for x in load(V8/'corrected/replays.json') if x['arm']=='candidate'}
    v10={x['query']:x['state'] for x in load(ROOT/'scale_v10_dev/source_scope/endpoint_states.json')['rows']}
    out={}
    for arm in ['no_support_schema','v8_coverage_pair','v8_candidate_pair']:
        cases=[r for r in rows if r['arm']==arm]; assert len(cases)==130
        by_kind=Counter((z['kind'],z['relation']) for r in cases for z in r['claims']); hard=[r for r in cases if r['endpoint_states']['R']]
        out[arm]={'queries':len(cases),'queries_with_a_nomination':sum(bool(r['claims']) for r in cases),'local_claim_counts':{k:{s:n for (j,s),n in sorted(by_kind.items()) if k==j} for k in sorted({k for k,s in by_kind})},'C_violated':sum(bool(r['endpoint_states']['C']) for r in cases),'R_violated':len(hard),'strict_cases':[{'task':r['task'],'query':r['query'],'v8_corrected_candidate':v8[r['task'],r['query']]['endpoint_states'],'prior_v10_strict':v10.get(r['query'],'not_in_selected_v10_sample'),'witnesses':[c['event'] for c in r['claims'] if c['relation']=='counterexample']} for r in hard],'v8_existing_R_unrecovered':[q for (t,q),v in v8.items() if v['endpoint_states']['R'] and all(r['query']!=q for r in hard)]}
    two=Counter()
    for p in programs:
        if p['arm']=='no_support_schema':continue
        h=list(p['support_witnesses'].values()); assert len(h)==2
        k=set(h[0]['roles'])|set(h[0]['branches']);l=set(h[1]['roles'])|set(h[1]['branches']);two[p['arm'], 'proper_union' if k-l and l-k else 'contained_or_equal']+=1
    summary={'population':{'development_old18':36,'released47':94},'physical_model_calls':0,'single_query_budgets':{'max_bytes':CAP,'observed_min':min(packet_sizes),'observed_max':max(packet_sizes),'equal_bytes_all_arms':True,'tasks':len(programs)//3,'wire':'UTF-8 canonical JSON; legal field masks same length. Historical made no use of these wire objects.'},'actual_pair_role_breadth':{a:{k:n for (j,k),n in two.items() if j==a} for a,k in two},'arms':out,'v8_corrected_violated_R':sum(bool(x['endpoint_states']['R']) for x in v8.values()),'programs_sha256':digest(programs),'rows_sha256':digest(rows)}
    return programs,rows,summary

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--write',action='store_true');args=p.parse_args()
    for name,x in zip(('programs','natural_replays','summary'),replay()):
        path=D/(name+'.json')
        if args.write:write(path,x)
        else:assert wire(load(path))==wire(x),name
