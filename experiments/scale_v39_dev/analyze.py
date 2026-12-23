"""Join the registered ORO comparison only after prediction and source reference seals."""
from collections import Counter
import importlib.util
import json
from pathlib import Path
import sys

from register import HERE, EXP, REPO, bind, digest, put, read

sys.path.insert(0, str(EXP / "scale_v3_dev"))
from compare import check_lock, evaluate

def module_at(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

FORMAL = EXP / "formal_v1/tool/analyze.py"
TABLES = EXP / "scale_v31_dev/readable_view/tables.py"
uncertainty = module_at("oro_v39_formal_stats", FORMAL).uncertainty
tables = module_at("oro_v39_table_codec", TABLES)
ARMS = ("random", "coverage", "evidence_plain", "evidence_indexed")
BASE, CAND = "coverage", "evidence_indexed"
PAIRS = [(CAND, BASE), (CAND, "random"), (CAND, "evidence_plain"), ("evidence_plain", BASE), ("random", BASE)]
KNOWN = {"satisfied", "violated", "not_applicable"}
STATES = KNOWN | {"unknown", None}
REF = HERE / "oro_reference"


def ensure(condition, explanation):
    if not condition:
        raise ValueError(explanation)


def indexed(rows, key):
    result = {key(r): r for r in rows}
    ensure(len(result) == len(rows), "Duplicate registered cell or slot")
    return result


def cell(r):
    return (r["task"], r["query"], r["endpoint"])


def tally(values):
    return dict(sorted(Counter("missing" if x is None else x for x in values).items()))


def lock_file(path, base, required=()):
    data = read(path)
    for file in required:
        ensure(str(file.relative_to(base)) in data["files"], f"Unbound input {file} in {path}")
    check_lock(path, base)
    return path


def formal_gates(analysis, families):
    contrast = analysis['contrasts'][CAND+'_vs_'+BASE]
    intervals = {m: uncertainty(o['task_differences'], families, m == 'extra_false_penalty') for m,o in contrast.items()}
    miss, harm = (contrast[m]['point'] for m in ('miss_reduction','extra_false_penalty'))
    m = intervals['miss_reduction']['task']
    h = intervals['extra_false_penalty']['task']
    upper = h['upper_one_sided95'] if h['nondegenerate'] else h.get('zero_discordance_exact_upper_probability')
    gates = {'benefit_at_least_five_pp':miss is not None and miss>=.05,
             'positive_task_interval':bool(m['nondegenerate'] and m['interval95'][0]>0),
             'false_penalty_point_and_upper_within_two_pp':harm is not None and harm<=.02 and upper is not None and upper<=.02}
    return {'paired_uncertainty':intervals,'harm_upper_used':upper,'numerical_gates':gates,'joint_numeric_pass':all(gates.values())}


def extract_events(task, admitted):
    if not admitted:
        return set(), set()
    path = HERE/'oro_query/scoring'/f'{task}.json'
    compact = read(path)
    common = tables.restore(compact) if 'tables' in compact else compact
    ids, censored = set(), set()
    for ident, role, body in common['events']:
        ensure(ident not in ids, 'Duplicate scoring evidence ID')
        ids.add(ident)
        if role != 'tool':
            continue
        obj = json.loads(body) if isinstance(body,str) and body.lstrip().startswith('{') else body
        if not isinstance(obj,dict) or obj.get('tool') not in ('search','filter'):
            continue
        res = obj.get('result')
        if isinstance(res,dict) and isinstance(res.get('omitted_rows'),(int,float)) and res['omitted_rows']>0:
            censored.add(ident)
    return ids, censored


def compare_set(pred, labels, name):
    return evaluate(pred, labels, ARMS, PAIRS, 'v39-oro-'+name)


def main():
    # This is deliberately first: neither primary nor repeat labels are opened if forecasts are pending.
    chain = []
    chain.append(lock_file(HERE/'predictions.lock.json', REPO, [HERE/'predictions.json', HERE/'scoring.lock.json', HERE/'scoring_costs.json']))
    for stage, deps in [('scoring',['generation.lock.json','oro_reference/primary.lock.json','score_index.json']),
                        ('generation',['generation_design.lock.json','rubrics.json','generation_costs.json']),
                        ('generation_design',['gen_index.json','protocol.json','material.lock.json','compile_costs.json']),
                        ('material',['material.json'])]:
        chain.append(lock_file(HERE/(stage+'.lock.json'), REPO, [HERE/f for f in deps]))
    chain.append(lock_file(REF/'primary.lock.json',REPO,[REF/'primary.json',REF/'first_a/delivery.lock.json',REF/'first_b/delivery.lock.json']))
    chain.append(lock_file(HERE/'oro_query/delivery.lock.json',REPO))
    chain.append(lock_file(HERE/'oro_support/support.lock.json',REPO))
    source = read(HERE/'roster.json')
    material = read(HERE/'material.json')['tasks']
    roles = {r['task']:r['held_out_query']['episode'] for r in source['tasks']}
    families = {r['task']:r['metadata']['recorded_family'] for r in source['tasks']}
    eps = tuple(read(REF/'protocol.json')['endpoints'])
    protocol = read(HERE/'protocol.json')
    ensure(set(protocol['arms'])==set(ARMS) and set(roles)==set(material) and len(roles)==19 and len(eps)==4, 'Population changed')
    grid = {(t,q,e) for t,q in roles.items() for e in eps}
    grid_arms = {(k,a) for k in grid for a in ARMS}
    slots = {(t,a) for t in roles for a in ARMS}
    pred = indexed(read(HERE/'predictions.json')['rows'], lambda r:(cell(r),r['arm']))
    scores = indexed(read(HERE/'score_index.json')['rows'],lambda r:(r['task'],r['arm']))
    gens = indexed(read(HERE/'gen_index.json')['rows'],lambda r:(r['task'],r['arm']))
    refs = indexed(read(REF/'primary.json')['rows'],cell)
    ensure(set(pred)==grid_arms and set(refs)==grid and set(scores)==set(gens)==slots, 'Incomplete or extra cells')
    indices = {t:extract_events(t, m['admitted']) for t,m in material.items()}
    for t in roles:
        ensure(len({scores[t,a]['common_query_sha256'] for a in ARMS})==1,'Common Query changed across arms')
        ensure(gens[t,CAND]['pair']==gens[t,'evidence_plain']['pair'],'Same-pair contrast changed')
    for (k,arm),r in pred.items():
        t,q,_ = k
        slot=scores[t,arm]
        ensure(all(r.get(f)==slot[f] for f in ['query','gen_id','score_id','common_query_sha256']), 'Score binding mismatch')
        ensure(slot['gen_id']==gens[t,arm]['gen_id'] and q==roles[t], 'Generation or role mismatch')
        ensure(r['state'] in STATES and (r['state'] is None)==bool(r['missing']), 'Invalid prediction or missing reason')
        ensure(isinstance(r['evidence'],list) and set(r['evidence'])<=indices[t][0],'Unresolvable predicted citation')
        if r['state'] is not None:
            ensure(slot['bytes']<=protocol['limits']['request_utf8_bytes'] and bool(r.get('reason')), 'Completed score lacks budget/justification')
    labels = {k:r['state'] for k,r in refs.items()}
    ensure(set(labels.values())<=STATES, 'Invalid primary reference')
    certificates, alternatives = {}, {}
    for name in ['first_a','first_b']:
        folder=REF/name
        chain.append(lock_file(folder/'delivery.lock.json',folder,[folder/'certificates.json',folder/'reference.json']))
        for r in read(folder/'reference.json')['rows']:
            k=cell(r)
            alt=r.get('alternate_state') or (r['alternate'].get('state') if isinstance(r.get('alternate'),dict) else None)
            if alt is not None:
                ensure(alt in STATES and alt==refs[k].get('alternate_state',alt),'Alternate changed by normalization')
                alternatives[k]=alt
        for r in read(folder/'certificates.json')['rows']:
            k=cell(r)
            ensure(k not in certificates and r['source_sha256']==refs[k]['source_sha256'],'Duplicate or misbound certificate')
            certificates[k]=r['state_or_uncertified']
    ensure(set(certificates)==grid and set(certificates.values())<=KNOWN|{'uncertified','unknown',None}, 'Certificate inventory mismatch')
    for k,r in refs.items():
        if r.get('alternate_state') is not None:
            ensure(r['alternate_state'] in STATES, 'Invalid reference alternate')
            alternatives[k]=r['alternate_state']
    direct = {k:v for k,v in certificates.items() if v in KNOWN}
    clipped = {k:sorted(set(r['witness_events']) & indices[k[0]][1]) for k,r in refs.items()}
    clean_keys={k for k,v in clipped.items() if not v}
    paired_tasks={t for t in roles if all(pred[(t,roles[t],e),a]['state'] is not None for a in (BASE,CAND) for e in eps)}
    all_complete={t for t in roles if all(pred[(t,roles[t],e),a]['state'] is not None for a in ARMS for e in eps)}
    scopes = {'primary':labels,'applicable_only':{k:v for k,v in labels.items() if v in {'violated','satisfied'}},
              'direct_certified_whole_cell':direct,'reader_alternates_joint':{**labels,**alternatives},
              'without_cited_censored_search_filter':{k:v for k,v in labels.items() if k in clean_keys},
              'primary_pair_complete_tasks':{k:v for k,v in labels.items() if k[0] in paired_tasks},
              'all_arm_complete_tasks':{k:v for k,v in labels.items() if k[0] in all_complete}}
    scopes.update({e:{k:v for k,v in labels.items() if k[2]==e} for e in eps})
    repeat_file=REF/'repeat/reference.json'
    repeat_lock=repeat_file.with_name('delivery.lock.json')
    repeat_info={'status':'no_sealed_repeat','planned_cells':len(source['reference_shards']['fixed_repeat'])*len(eps)}
    if repeat_lock.exists():
        chain.append(lock_file(repeat_lock,repeat_file.parent,[repeat_file]))
        rr=indexed(read(repeat_file)['rows'],cell)
        expected={k for k in grid if k[0] in source['reference_shards']['fixed_repeat']}
        ensure(set(rr)==expected and len(expected)==28,'Repeat cohort changed')
        ensure(all(r['state'] in STATES and r['source_sha256']==refs[k]['source_sha256'] for k,r in rr.items()),'Repeat reference source changed')
        first={k:labels[k] for k in rr}
        second={k:r['state'] for k,r in rr.items()}
        scopes.update(repeat_primary_same_cells=first, fixed_repeat=second,
                      fixed_repeat_agreement_only={k:first[k] if first[k]==second[k] else 'unknown' for k in first})
        repeat_info={'status':'sealed','planned_cells':len(expected),'exact_agreement':sum(first[k]==second[k] for k in first),
                     'by_endpoint':{e:{'cells':sum(k[2]==e for k in first),'agree':sum(k[2]==e and first[k]==second[k] for k in first)} for e in eps},
                     'confusion':tally(str(first[k])+' -> '+str(second[k]) for k in first),
                     'disagreements':[{'task':k[0],'query':k[1],'endpoint':k[2],'primary':first[k],'repeat':second[k]} for k in sorted(first) if first[k]!=second[k]]}
    stats={name:compare_set(pred,subset,name) for name,subset in scopes.items()}
    filled=dict(pred)
    corrections=[]
    for k,v in labels.items():
        if pred[k,BASE]['state'] is None and v in KNOWN:
            filled[k,BASE]={**pred[k,BASE],'state':v}
            corrections.append({'task':k[0],'query':k[1],'endpoint':k[2],'filled':v,
                                'technical_reason':pred[k,BASE]['missing']})
    stats['optimistic_missing_coverage_on_known_reference']=compare_set(filled,labels,'optimistic-missing-coverage')
    gates={name:formal_gates(stats[name],families) for name in ('primary','primary_pair_complete_tasks','optimistic_missing_coverage_on_known_reference')}
    citation={}
    for arm in ARMS:
        responses=[(k,r) for (k,a),r in pred.items() if a==arm and r['state'] is not None]
        with_ids=[(k,r) for k,r in responses if r['evidence']]
        citation[arm]={'completed':len(responses),'with_resolvable_id':len(with_ids),'without_citation':len(responses)-len(with_ids),
                       'cites_any_reference_witness':sum(bool(set(r['evidence']) & set(refs[k]['witness_events'])) for k,r in responses),
                       'predicted_unknown':sum(r['state']=='unknown' for _,r in responses),
                       'unknown_with_citation':sum(r['state']=='unknown' for _,r in with_ids),
                       'cites_censored_search_filter':sum(bool(set(r['evidence']) & indices[k[0]][1]) for k,r in responses)}
    primary_contrast=stats['primary']['contrasts'][CAND+'_vs_'+BASE]
    changed=[{'task':k[0],'query':k[1],'endpoint':k[2],'reference':labels[k],'strength':refs[k]['strength'],
              'coverage':pred[k,BASE]['state'],'candidate':pred[k,CAND]['state'],
              'coverage_missing':pred[k,BASE]['missing'],'candidate_missing':pred[k,CAND]['missing']}
             for k in sorted(grid) if pred[k,BASE]['state']!=pred[k,CAND]['state']]
    budget={}
    for arm in ARMS:
        by_arm={phase:[v for (t,a),v in index.items() if a==arm] for phase,index in [('generation',gens),('scoring',scores)]}
        budget[arm]={}
        for phase,sub in by_arm.items():
            fid,gate=('gen_id','generation_preflight') if phase=='generation' else ('score_id','preflight')
            sizes=[r['bytes'] for r in sub if r['bytes'] is not None]
            budget[arm][phase]={'planned':len(sub),'unique_request_ids':len({r[fid] for r in sub if r[fid]}),
                                'max_actual_request_bytes':max(sizes,default=None),'preflight':tally(r[gate] for r in sub),
                                'exceeding_cap':[{'task':r['task'],'bytes':r['bytes']} for r in sub if r['bytes'] is not None and r['bytes']>protocol['limits']['request_utf8_bytes']]}
        rows=[r for (k,a),r in pred.items() if a==arm]
        budget[arm]['technical_missing']=tally(r['missing'] for r in rows if r['state'] is None)
        budget[arm]['prediction_states']=tally(r['state'] for r in rows)
    out={'population':{'registered_tasks':len(roles),'admitted_tasks':sum(bool(m['admitted']) for m in material.values()),
                       'native_query_slots':len(roles),'planned_reference_cells':len(grid),'forecast_slots':len(pred),
                       'reference_states':tally(labels.values()),'reference_strength':tally(r['strength'] for r in refs.values()),
                       'direct_certificate_states':tally(certificates.values()),'source_family_count':len(set(families.values())),
                       'endpoint_states':{e:tally(v for k,v in labels.items() if k[2]==e) for e in eps}},
         'analyses':stats,'primary_contrast':primary_contrast,'predeclared_formal_gates':gates['primary'],
         'technical_sensitivity_gates':{k:v for k,v in gates.items() if k!='primary'},
         'technical_sensitivity':{'pair_complete_task_count':len(paired_tasks),'excluded_tasks':sorted(set(roles)-paired_tasks),
                                  'all_arm_complete_tasks':len(all_complete),'optimistic_coverage_replacements':corrections,
                                  'interpretation':'Oracle fill is a sensitivity bound for missing coverage outputs. Complete pairs are conditional on successful physical requests. Neither estimates a counterfactual model return.'},
         'repeat':repeat_info,'alternate_cells':len(alternatives),'citation':citation,
         'search_filter_censoring':{'reference_cells_citing_truncated_receipts':sum(bool(x) for x in clipped.values()),
           'rows':[{'task':k[0],'query':k[1],'endpoint':k[2],'event_ids':v} for k,v in sorted(clipped.items()) if v],
           'note':'A truncated result still contains visible rows. Excluding its cited cells is conservative and does not establish loss of the underlying proof.'},
         'candidate_coverage_changes':changed,'budget_by_arm':budget,
         'selection':{'coverage_and_candidate_same_unordered_pair_tasks':sum(set(gens[t,BASE]['pair'])==set(gens[t,CAND]['pair']) for t in roles if material[t]['admitted']),
                      'index_status':tally(gens[t,CAND]['index_status'] for t in roles),
                      'plain_indexed_identical_request':sum(bool(gens[t,CAND]['gen_id']) and gens[t,CAND]['gen_id']==gens[t,'evidence_plain']['gen_id'] for t in roles),
                      'indexed_added_bytes':sum(gens[t,CAND]['additional_index_bytes'] for t in roles)},
         'cost_ledgers':{name:read(HERE/(name+'.json')) for name in ['compile_costs','generation_costs','scoring_costs']},
         'limitations':['All tasks have a single published composed family. Its degenerate family interval cannot establish transfer to new families.',
                        'Event-ID existence or overlap measures addressability, not semantic support. Primary readings and same-reader direct certificates are not independent replications.',
                        'Primary estimates include missing positions on fixed denominators. Per-endpoint, alternate, censored-view and repeat subsets are sensitivities only.'],
         'locks':bind(chain)}
    put(HERE/'analysis.json',out)
    put(HERE/'analysis.lock.json',{'files':bind([Path(__file__).resolve(),HERE/'analysis.json',FORMAL,TABLES,
        EXP/'scale_v3_dev/compare.py',EXP/'scale_v1/paired_analysis.py',*chain])})
    print('Verified',len(roles),'tasks,',len(grid),'reference cells,',len(pred),'fixed forecast cells. Analysis SHA',digest(HERE/'analysis.json'))

if __name__=='__main__':
    main()
