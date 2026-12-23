"""Post-lock, fixed-grid comparison for the 19 previously exposed ORO Queries."""
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
OLD = EXP / "scale_v39_dev"
NATURAL = HERE / "natural"
REPO = EXP.parent
sys.path.insert(0, str(EXP / "scale_v3_dev"))
from compare import check_lock, evaluate, load, save, sha
from paired_analysis import counts, rates

LIVE = ("indexed_replay", "rewritten_flat", "rewritten_split")
ARCHIVE = {"archived_coverage":"coverage", "archived_plain":"evidence_plain", "archived_indexed":"evidence_indexed"}
ARMS = (*LIVE, *ARCHIVE)
PAIRS = [(LIVE[2],LIVE[0]), (LIVE[1],LIVE[0]), (LIVE[2],LIVE[1]),
         (LIVE[0],"archived_indexed"), (LIVE[2],"archived_coverage"), (LIVE[2],"archived_plain")]
TARGET = "hard_order_terms"
KNOWN = {"satisfied","violated","not_applicable"}
ALLOWED = KNOWN | {"unknown", None}


def need(test, message):
    if not test:
        raise ValueError(message)


def index(rows, key):
    out = {key(r):r for r in rows}
    need(len(rows)==len(out), "Duplicate position")
    return out


def cell(r):
    return r['task'],r['query'],r['endpoint']


def wire(obj):
    import json
    return json.dumps(obj,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()


def key(obj):
    from hashlib import sha256
    return sha256(wire(obj)).hexdigest()


def lock(file, base, must=()):
    names = load(file)['files']
    need(all(str(p.relative_to(base)) in names for p in must),f'Unbound file in {file}')
    check_lock(file,base)
    return file


def tally(xs):
    return dict(sorted(Counter('missing' if x is None else x for x in xs).items()))


def paired_point(table,a,b,metric,sign):
    ds={t:sign*(table[a][t][metric]-table[b][t][metric]) for t in sorted(table[a])
        if table[a][t][metric] is not None and table[b][t][metric] is not None}
    return {'paired_tasks':len(ds),'point':mean(ds.values()) if ds else None,'task_differences':ds}


def describe(pred, labels):
    tables={}
    arms={}
    for arm in ARMS:
        raw=defaultdict(list)
        for k,ref in labels.items():
            raw[k[0]].append((pred[k,arm]['state'],ref))
        tables[arm]={t:rates(counts(v)) for t,v in raw.items()}
        cells=[x for v in raw.values() for x in v]
        nums=counts(cells)
        arms[arm]={'counts':nums,'all_nonmissing_reference_exact':sum(p==r for p,r in cells if r is not None),
                   'references_in_exact_denominator':sum(r is not None for _,r in cells),'states':tally(p for p,_ in cells),
                   'known_exact_by_task_mean':mean(v for r in tables[arm].values() if (v:=r.get('known_reference_agreement')) is not None)
                     if any(r.get('known_reference_agreement') is not None for r in tables[arm].values()) else None}
    pairs={f'{a}_vs_{b}':{'miss_reduction':paired_point(tables,a,b,'miss_rate',-1),
                           'false_penalty_increase':paired_point(tables,a,b,'false_penalty_rate',1)} for a,b in PAIRS}
    return {'cells':len(labels),'tasks':len({k[0] for k in labels}),'references':tally(labels.values()),'arms':arms,'paired':pairs}


def run():
    # Do not access any new returns until this specific partition has been sealed.
    locks=[lock(NATURAL/'predictions.lock.json',REPO,[NATURAL/'predictions.json',NATURAL/'scoring.lock.json',NATURAL/'costs.json'])]
    slot_file=NATURAL/'score_index.json'
    locks.extend([lock(NATURAL/'scoring.lock.json',REPO,[HERE/'plan.lock.json',slot_file]),
                  lock(HERE/'plan.lock.json',REPO,[HERE/'compiler.py',OLD/'analysis.lock.json',OLD/'predictions.lock.json']),
                  lock(OLD/'analysis.lock.json',REPO,[OLD/'analysis.json']),
                  lock(OLD/'predictions.lock.json',REPO,[OLD/'predictions.json']),
                  lock(OLD/'scoring.lock.json',REPO,[OLD/'score_index.json']),
                  lock(OLD/'oro_reference/primary.lock.json',REPO,[OLD/'oro_reference/primary.json']),
                  lock(OLD/'oro_reference/repeat/delivery.lock.json',OLD/'oro_reference/repeat',[OLD/'oro_reference/repeat/reference.json'])])
    audit=HERE.parent/'evidence_audit'
    locks.append(lock(audit/'delivery.lock.json',audit,[audit/'audit.json']))
    meta=load(audit/'audit.json')
    planned=load(OLD/'roster.json'); tasks={r['task']:r['held_out_query']['episode'] for r in planned['tasks']}
    eps=set(load(OLD/'oro_reference/protocol.json')['endpoints'])
    grid={(t,q,e) for t,q in tasks.items() for e in eps}
    need(len(grid)==76 and len(tasks)==19 and len(eps)==4,'Expected 19 four-endpoint tasks')
    limits=load(HERE/'plan.json')['limits'];slots=index(load(slot_file)['rows'],lambda x:(x['case'],x['arm']))
    new=index(load(NATURAL/'predictions.json')['rows'],lambda x:((x['case'],tasks[x['case']],x['endpoint']),x['arm']))
    prior=index(load(OLD/'predictions.json')['rows'],lambda r:(cell(r),r['arm']))
    baseline={r['task']:r for r in load(OLD/'score_index.json')['rows'] if r['arm']=='evidence_indexed'}
    need(set(new)=={(k,a) for k in grid for a in LIVE} and set(slots)=={(t,a) for t in tasks for a in LIVE},'Misaligned natural grid')
    pred={**new,**{(k,a):prior[k,source] for k in grid for a,source in ARCHIVE.items()}}
    packets={};addresses={}
    for task,episode in tasks.items():
        old=baseline[task]; oid=old['score_id']; op=OLD/'score_inputs'/f'{oid}.json'
        original=load(op); common=wire({k:v for k,v in original.items() if k!='rubric'})
        ep_orig=[x for x in original['rubric'] if x['endpoint']!=TARGET]
        old_order=[x['endpoint'] for x in original['rubric']]
        need(len(original['queries'])==1 and original['queries'][0]['id']=='current','Expected one isolated Query')
        addresses[task]={r[0] for r in original['queries'][0]['events']}
        target_rules={};sizes={};retained={}
        for a in LIVE:
            row=slots[task,a]; p=NATURAL/'score_inputs'/f"{row['score_id']}.json"; packet=load(p)
            rec=load(NATURAL/'preflight/score'/f"{row['score_id']}.json")
            need(row['archive_id']==oid and row['common_input_sha256']==old['common_query_sha256'],'Archive identity drift')
            need(rec['packet_sha256']==row['score_id'] and rec['prompt_utf8_bytes']==row['bytes']
                 and rec['limit_bytes']==limits['request_bytes'] and rec['status']==row['preflight'],'Budget drift')
            need(wire({k:v for k,v in packet.items() if k!='rubric'})==common,'Frozen Query, policy or scorer changed')
            need([x['endpoint'] for x in packet['rubric']]==old_order and wire([x for x in packet['rubric'] if x['endpoint']!=TARGET])==wire(ep_orig),'Nontarget rubric changed')
            if a=='indexed_replay':
                need(row['score_id']==oid and op.read_bytes()==p.read_bytes() and old['bytes']==row['bytes'],'Live index control fails exact physical-input replay')
            target_rules[a]=next(x['rule'] for x in packet['rubric'] if x['endpoint']==TARGET)
            sizes[a]=row['bytes'];retained[a]=row['retained_item_sentence']
            need(all(len(x['rule'].split())<=limits['max_rule_words'] for x in packet['rubric']),'Word ceiling')
            for ep in eps:
                r=pred[(task,episode,ep),a]
                need(all(row[k]==r[k] for k in row),'Prediction-slot mismatch')
                need(r['state'] in ALLOWED and bool(r.get('missing'))==(r['state'] is None),'Prediction state versus missing status')
                need(set(r['evidence'])<=addresses[task],'Invalid citation')
                if r['state'] is not None:need(row['bytes']<=limits['request_bytes'] and bool(r['reason']),'Completed outside budget')
        need(target_rules['rewritten_split'].replace('\n',' ')==target_rules['rewritten_flat'] and target_rules['rewritten_flat'].split()==target_rules['rewritten_split'].split() and '\n' in target_rules['rewritten_split'],'Layout contrast is not line-only')
        need(retained['rewritten_flat']==retained['rewritten_split'],'Different retained original sentence')
        packets[task]={'archived_score_id':oid,'common_input_sha256':old['common_query_sha256'],'bytes':sizes,
                       'hard_rule_words':{a:len(s.split()) for a,s in target_rules.items()},'retained_archived_item_sentence':retained['rewritten_split']}
    refs=index(load(OLD/'oro_reference/primary.json')['rows'],cell);need(set(refs)==grid,'Primary reference grid')
    labels={k:r['state'] for k,r in refs.items()}
    alt=dict(labels);direct={}
    for name in ('first_a','first_b'):
        d=OLD/'oro_reference'/name
        locks.append(lock(d/'delivery.lock.json',d,[d/'certificates.json',d/'reference.json']))
        for r in load(d/'certificates.json')['rows']:
            k=cell(r)
            need(r['source_sha256']==refs[k]['source_sha256'],'Certificate-source mismatch')
            if r['state_or_uncertified'] in KNOWN: direct[k]=r['state_or_uncertified']
        for r in load(d/'reference.json')['rows']:
            k=cell(r);a=refs[k].get('alternate_state') or r.get('alternate_state') or (r.get('alternate') or {}).get('state')
            if a is not None:
                need(a in ALLOWED,'Invalid alternate')
                alt[k]=a
    repeat=index(load(OLD/'oro_reference/repeat/reference.json')['rows'],cell)
    need(set(repeat)=={k for k in grid if k[0] in planned['reference_shards']['fixed_repeat']},'Repeat cohort mismatch')
    need(all(r['source_sha256']==refs[k]['source_sha256'] for k,r in repeat.items()),'Re-read source changed')
    hard=lambda rs:{k:v for k,v in rs.items() if k[2]==TARGET}
    subgroups={label:{r['task'] for r in meta['traces'] if r['role']=='Q' and r['encountered'][field]}
               for label,field in [('explicit_reply','literal_ack_request'),('implicit_tag_question','revision_tag_question')]}
    need(len(subgroups['explicit_reply'])==5 and len(subgroups['implicit_tag_question'])==3 and not set.intersection(*subgroups.values()),'Exposure subgroup changed')
    firstrep={k:labels[k] for k in repeat};secondrep={k:r['state'] for k,r in repeat.items()}
    scopes={'primary_all':labels,'primary_hard':hard(labels),'primary_unchanged_endpoints':{k:v for k,v in labels.items() if k[2]!=TARGET},
            'direct_all':direct,'direct_hard':hard(direct),'alternates_all':alt,'alternates_hard':hard(alt),
            'primary_repeat_same_hard':hard(firstrep),'repeat_hard':hard(secondrep),'repeat_all':secondrep,
            'agreement_only_repeat_hard':hard({k:v if v==secondrep[k] else 'unknown' for k,v in firstrep.items()})}
    scopes.update({e:{k:v for k,v in labels.items() if k[2]==e} for e in eps if e!=TARGET})
    scopes.update({name:hard({k:v for k,v in labels.items() if k[0] in ts}) for name,ts in subgroups.items()})
    summaries={n:describe(pred,labs) for n,labs in scopes.items()}
    boot={n:evaluate(pred,scopes[n],ARMS,PAIRS,'v40-oro-'+n)['contrasts'] for n in ('primary_all','primary_hard')}
    changes={}; hard_rows=[]
    for a,b in PAIRS:
        rows=[]
        for k in sorted(grid):
            l,r=pred[k,a],pred[k,b];ref=labels[k]
            if l['state']==r['state']:continue
            act='unevaluable_reference' if ref is None else ('newly_correct' if l['state']==ref else 'newly_wrong' if r['state']==ref else 'both_inexact')
            rows.append({'task':k[0],'query':k[1],'endpoint':k[2],'reference':ref,'strength':refs[k]['strength'],
                         'left':l['state'],'right':r['state'],'exact_transition':act,'left_reason':l['reason'],'right_reason':r['reason'],
                         'left_events':l['evidence'],'right_events':r['evidence']})
        changes[a+'_vs_'+b]={'hard':tally(r['exact_transition'] for r in rows if r['endpoint']==TARGET),
                             'non_target':tally(r['exact_transition'] for r in rows if r['endpoint']!=TARGET),'rows':rows}
    for k in sorted(hard(labels)):
        hard_rows.append({'task':k[0],'query':k[1],'primary':labels[k],'alternate':alt[k],'repeat':secondrep.get(k),
                          'certified':direct.get(k),'strength':refs[k]['strength'],'reference_events':refs[k]['witness_events'],
                          'assessments':{a:{f:pred[k,a][f] for f in ('state','reason','evidence','missing','score_id')} for a in ARMS}})
    v39=load(OLD/'analysis.json')['analyses']['primary']['arms']
    need(all(v39[orig]['counts']==summaries['primary_all']['arms'][a]['counts'] for a,orig in ARCHIVE.items()),'Archived v39 results fail exact reproduction')
    out={'population':{'tasks':19,'reference_cells':76,'live_positions':228,'archived_secondary_positions':228,'hard_positions_per_arm':19},
         'arms':list(ARMS),'scopes':summaries,'paired_task_bootstrap':boot,'reference_changes':changes,'hard_order_cells':hard_rows,
         'technical_missing':{a:tally(pred[k,a]['missing'] for k in grid if pred[k,a]['state'] is None) for a in ARMS},
         'packet_checks':packets,'historical_and_live_indexed_identical_request_tasks':len(packets),
         'max_actual_request_bytes':{a:max(r['bytes'][a] for r in packets.values()) for a in LIVE},
         'citation_presence':{a:{'completed':sum(pred[k,a]['state'] is not None for k in grid),
             'completed_without_id':sum(pred[k,a]['state'] is not None and not pred[k,a]['evidence'] for k in grid),
             'overlaps_primary_witness':sum(bool(set(pred[k,a]['evidence']) & set(refs[k]['witness_events'])) for k in grid)} for a in ARMS},
         'legacy_baseline_exact_count_check':True,'re_read_agreement':{'cells':len(repeat),'exact':sum(firstrep[k]==secondrep[k] for k in repeat),
                  'hard_cells':len(hard(firstrep)),'hard_exact':sum(firstrep[k]==secondrep[k] for k in hard(firstrep))},
         'known_exposure_strata':{name:sorted(s) for name,s in subgroups.items()},'runtime_costs':load(NATURAL/'costs.json'),
         'notes':['Pre-exposed development tasks from one composed source. No formal gates. Cached historical grades are secondary. Live versus archived indexed measures repeat drift for identical requests.',
                  'Flat and split have equal words and differ only by line breaks. Rewritten versus indexed also changes or removes task-item-specific clauses, so a change cannot be attributed only to explicit reply instructions.',
                  'Unknown and no-return forecasts miss a known violation. False penalties have a known satisfied/not_applicable denominator. Matching an unknown reference is reported separately from known-reference exactness through the two exact denominators. The 5 explicit and 3 tag-question tasks are descriptive post-exposure strata.',
                  'A changed outcome on an unchanged endpoint is a joint-packet change with repeated stochastic inference, not a direct alteration of the endpoint criterion. Event address or overlap alone does not validate semantic support.'],
         'source_locks':{str(p.relative_to(REPO)):sha(p) for p in locks}}
    path=HERE/'natural_comparison.json'
    save(path,out)
    sources=[path,Path(__file__).resolve(),EXP/'scale_v3_dev/compare.py',EXP/'scale_v1/paired_analysis.py',*locks]
    save(HERE/'natural_comparison.lock.json',{'files':{str(p.relative_to(REPO)):sha(p) for p in sources}})
    return out

if __name__=='__main__':
    run()
