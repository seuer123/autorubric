"""Separate exploratory coding of original prediction reasons and alternate reference scope. Never rewrites predictions."""
from collections import Counter
from compare_transfer import *
from study_io import key
NAMES=RUN/'name_sensitivity'
FILTER=MAT/'reference_sensitivity'
CATEGORIES={'name_only','name_and_service','service_or_other_nonname','undecidable_rationale'}
def plan():
    NAMES.mkdir(exist_ok=True)
    save(NAMES/'plan.lock.json',{'files':{str(p.relative_to(REPO)):sha(p)for p in [RUN/'analysis_protocol.lock.json',RUN/'transfer.lock.json',Path(__file__).resolve()]},'status':'Exploratory addendum, after the source auditor observed an anonymized-name issue and before opening transfer forecasts or undertaking the primary join. Original task membership, readers, model receipts and primary scores remain fixed.','reason_review':'For each frozen positive prediction on C and R, hide arm, task/query identity and all reference labels. Show only endpoint, original explanation and its cited visible evidence. Classify every distinct hashed display once as solely salutation/personal form of address, name plus substantive service contradiction, service/other without a name ground, or insufficient to tell. Aggregate these reason categories by arm only after coding. An incorrect business identifier is not a name-only error. This is a single retrospective assistant reviewer, not an independent human panel.','alternative':'When a separate source-only reference sensitivity lock exists, join filtered_R for all 24 Q by task/query, preserving unknowns. Present as secondary diagnostic R grouping and pooled C/original + R/filtered; no rewriting or retraining. Compare all arms against original and alternative. Original violations that become unknown do not become negatives by fiat. Split original primary-positive R by (a) lose violation after salutation filtering, (b) remain violation, (c) unresolved after filtering, distinguishing unknown separately.'})
def prepare_reasons():
    check_lock(NAMES/'plan.lock.json',REPO)
    assert (RUN/'predictions.lock.json').exists()
    check_lock(RUN/'predictions.lock.json',REPO)
    rows=load(RUN/'predictions.json')['rows'];refs={}
    for t in load(MAT/'role_index.json')['tasks']:
        for q in t['reference']:
            p=MAT/q['path'];assert sha(p)==q['sha256'];refs[t['task_alias'],q['blind_query_alias']]={r['id']:r for r in load(p)['query']['events']}
    blinded={};mapping=[]
    for r in rows:
        if r['state']!='violated':continue
        ev=refs[r['task'],r['query']]
        cites=[ev[i]for i in r['source_event_ids']]
        obj={'endpoint':r['endpoint'],'reason':r['reason'],'cited_source_events':cites}
        alias=key(['telecom-reason-review-v1',obj])[:20]
        assert alias not in blinded or blinded[alias]==obj
        blinded[alias]=obj;mapping.append({'alias':alias,'task':r['task'],'query':r['query'],'endpoint':r['endpoint'],'arm':r['arm']})
    save(NAMES/'blind_reasons.json',{'rows':[dict(alias=a,**v)for a,v in sorted(blinded.items())]})
    save(NAMES/'reason_crosswalk.json',{'rows':mapping})
    save(NAMES/'reason_inputs.lock.json',{'files':{str(p.relative_to(REPO)):sha(p)for p in [NAMES/'plan.lock.json',NAMES/'blind_reasons.json',NAMES/'reason_crosswalk.json',RUN/'predictions.lock.json']}})
    print('masked reason packets',len(blinded),'positive positions',len(mapping))
def analyze_names():
    verify_gate();check_lock(NAMES/'reason_inputs.lock.json',REPO)
    blind=load(NAMES/'blind_reasons.json')['rows'];review=load(NAMES/'manual_coding.json')
    assert set(review['by_alias'])=={r['alias']for r in blind} and set(review['by_alias'].values())<=CATEGORIES
    check_lock(FILTER/'sensitivity.lock.json',REPO) if all(k.startswith('experiments/')for k in load(FILTER/'sensitivity.lock.json')['files']) else local_filter()
    lab=load(FILTER/'filtered_R.json')['rows'];raw=load(REF/'labels.json')['rows']
    orig={cell(r):r['state']for r in raw};filtered={cell(r):r['state']for r in lab};assert len(filtered)==24 and set(filtered)=={k for k in orig if k[2]=='R'}
    for r in lab:
        key_=cell(r)
        if 'original_consensus' in r:assert r['original_consensus']==orig[key_]
    preds=load(RUN/'predictions.json')['rows'];pg={(cell(r),r['arm']):r['state']for r in preds}
    m=load(NAMES/'reason_crosswalk.json')['rows'];groups={}
    for a in ARMS:
        groups[a]={ep:{c:sum(r['arm']==a and r['endpoint']==ep and review['by_alias'][r['alias']]==c for r in m)for c in sorted(CATEGORIES)}for ep in ('C','R')}
    blend=dict(orig);blend.update(filtered);roster=load(MAT/'role_index.json')['tasks'];fam={r['task_alias']:r['family']for r in roster};pref={r['task_alias']:r['prefix']for r in roster}
    compare={}
    for name,grid in [('filtered_R',filtered),('original_C_and_filtered_R',blend),('original_violation_remaining_violated',{k:orig[k]for k in filtered if orig[k]=='violated' and filtered[k]=='violated'}),('original_violation_now_known_nonviolation',{k:orig[k]for k in filtered if orig[k]=='violated' and filtered[k]in ('satisfied','not_applicable')}),('original_violation_now_unknown',{k:orig[k]for k in filtered if orig[k]=='violated' and filtered[k] not in KNOWN})]:
        metrics={a:counts([(pg[k,a],r)for k,r in grid.items()])for a in ARMS};pairs={}
        for a,b in PAIRS:
            z=paired(grid,pg,a,b)
            if name in ('filtered_R','original_C_and_filtered_R'):add_intervals(z,fam,pref)
            pairs[a+'_vs_'+b]=z
        compare[name]={'cells':len(grid),'reference_states':dict(Counter(grid.values())),'arm_counts':metrics,'paired':pairs}
    result={'exploratory':True,'original_primary_unchanged':sha(RUN/'analysis.lock.json'),'alternate_reference_sha256':sha(FILTER/'filtered_R.json'),'alternate_lock':sha(FILTER/'sensitivity.lock.json'),'original_R_to_filtered_R':[[*k,n]for k,n in sorted(Counter((orig[k],v)for k,v in filtered.items()).items())],'assessment':'Prediction rationale categories describe the model’s stated decisive ground only. They cannot establish unexpressed reasoning or whether leakage from a redaction format caused an error. Source-only alternative and original reference come from the same records, and several variants/queries are dependent.','masked_reason_review':{'positive_positions':len(m),'distinct_displays':len(blind),'by_arm_endpoint':groups,'review_sha256':sha(NAMES/'manual_coding.json')},'strata':compare}
    save(NAMES/'results.json',result);save(NAMES/'analysis.lock.json',{'files':{str(p.relative_to(REPO)):sha(p)for p in [NAMES/'results.json',NAMES/'manual_coding.json',NAMES/'reason_inputs.lock.json',FILTER/'sensitivity.lock.json',RUN/'analysis.lock.json']}})
def local_filter():
    for s,h in load(FILTER/'sensitivity.lock.json')['files'].items():
        options=[FILTER/s,MAT/s,REPO/s]
        assert any(p.is_file() and sha(p)==h for p in options)
if __name__=='__main__':
    {'plan':plan,'mask':prepare_reasons,'compare':analyze_names}[sys.argv[1]]()
