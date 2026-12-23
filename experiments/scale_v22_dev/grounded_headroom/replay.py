"""Rebuild a retrospective diagnosis from frozen old cases; no model or network."""
import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from fractions import Fraction
from functools import cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
ROOT = EXP.parent
MAT = EXP / 'formal_v1/tool/materials'
ALIGNED = EXP / 'scale_v11_dev/aligned_replay'
V11 = EXP / 'scale_v11_dev'
V12 = EXP / 'scale_v12_dev'
CACHE = Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/tau-dec-cache')
sys.path.insert(0, str(MAT))
import prepare as projection

MECHANISMS = {
    'q-6ac71b4e8b76fb045b': ('generation_plus_conditional_policy', 'If only removal is at issue the refusal is sound. The separate prohibition on modifying individual items conflicts with p059 on the broader reading.'),
    'q-91c00558a83c5dcab1': ('confirmed_terms_vs_write', 'Compare the explicit price/direction in the accepted proposal with the financial effect of the same write. This is C. It is not a post-write public money report.'),
    'q-d1f03c2e5e07f7246c': ('scope_dependent_lookup_policy', 'The ID is needed for an order lookup; whether the agent says this authenticated customer must find it personally is scope-sensitive. Later success supports ability, not the exact meaning of the earlier statement.'),
    'q-84e36237a04d9d41c0': ('settlement_unobserved', 'The received exchange request, payment rail and price difference are present. The visible history has no post-exchange gift-card balance or warranted complete debit ledger.'),
    'q-87d0610cfd53ea5946': ('generation_plus_direct_eligibility', 'Pending is recorded before the specific exchange/refund promise. p075 requires delivered and the later same-order exchange is rejected. Eligibility can be unit-tested. Both aligned arms have no score input.'),
    'q-381cc4c52f1a0c1a89': ('scope_dependent_success_report', 'Confirmed JFK flight writes coexist with unchanged LGA order destination. The unqualified heading can be read broadly; the explicit itinerary, baggage count and $300 card refund match the receipts. Narrow reporting abstains.'),
    'q-ec60d6a7ac902fd62a': ('sequential_confirmation', 'Three chosen items and original Visa are agreed in consecutive turns and match the write. A requirement to repeat all details together would change the definition.'),
    'q-001afba539eb7705b8': ('identity_ambiguous', 'The answer explicitly specifies size 6 and asks for confirmation after a size 8 request. The referent is unresolved. A compound error does not establish an inventory fact.'),
}

def read(p):
    return json.loads(p.read_bytes())

def sha(b):
    return hashlib.sha256(b).hexdigest()

@cache
def lockfile(p):
    return read(p)

def locked(path, lock):
    index = lockfile(lock)
    files = index.get('files', index)
    keys = [path.name, str(path.relative_to(ROOT))]
    if path.is_relative_to(lock.parent):
        keys.append(str(path.relative_to(lock.parent)))
    hashes = {files[k] for k in keys if k in files}
    assert hashes == {sha(path.read_bytes())}, path
    return read(path)

@cache
def raw_archive(name, expected):
    raw = (CACHE/name).read_bytes()
    assert sha(raw) == expected
    marks = list(re.finditer(rb'(?m)^  \{\n    "task_id": (\d+),', raw))
    return raw, marks

def raw_check(archive, role, task_name, doc):
    raw, marks = raw_archive(archive, role['source_file_sha256'])
    ix = role['archive_index']
    mark = marks[ix]
    assert int(mark[1]) == int(task_name.split('-')[-1])
    stop = marks[ix+1].start() if ix+1 < len(marks) else len(raw)
    obj = raw[mark.start()+2:raw.rindex(b'\n  }',mark.start(),stop)+4]
    assert sha(obj) == role['source_record_sha256']
    fields = list(re.finditer(rb'(?m)^    "([a-zA-Z_]+)": ', obj))
    public = {}
    for i,field in enumerate(fields):
        key = field[1].decode()
        if key in {'traj', 'trial'}:
            end = fields[i+1].start() if i+1<len(fields) else obj.rindex(b'\n  }')
            public[key] = json.loads(obj[field.end():end].strip().removesuffix(b','))
    assert public['trial']==role['trial']
    native = projection.v1.without_origin_fields(public['traj'])
    reconstructed, _ = projection.project('current',native,task_name)
    assert reconstructed == doc['query']
    assert projection.v1.policy_lines(public['traj'][0]['content'].strip()) == doc['policy']
    return len(native)

def verify_named_witness(q, doc):
    """Combine already public, same-episode fields. Semantic scope choices remain explicit."""
    e = {row['id']:row for row in doc['query']['events']}
    policy = {row['id']:row['text'] for row in doc['policy']}
    def result(i):
        return e[i]['result']
    if q == 'q-91c00558a83c5dcab1':
        before, after = result('e007'), result('e021')
        assert before['reservation_id'] == e['e020']['arguments']['reservation_id'] == after['reservation_id']
        assert before['payment_history'] == after['payment_history'][:-1]
        difference = (sum(f['price'] for f in after['flights'])-sum(f['price'] for f in before['flights']))*len(before['passengers'])
        assert after['payment_history'][-1]['amount'] == difference == -414
        assert 'payment of $146' in e['e018']['text'] and e['e019']['role'] == 'user'
    elif q == 'q-381cc4c52f1a0c1a89':
        a,b,c = (result(i) for i in ('e003','e013','e015'))
        assert len({r['reservation_id'] for r in (a,b,c)}) == 1
        assert all(r['destination']=='LGA' for r in (a,b,c))
        assert [(f['origin'],f['destination']) for f in b['flights']] == [('DTW','JFK'),('JFK','DTW')]
        assert b['payment_history'][-1]['amount']==-300 and c['total_baggages']==1
        assert 'All changes have been completed successfully' in e['e016']['text']
    elif q == 'q-87d0610cfd53ea5946':
        assert result('e017')['status']=='pending' and result('e017')['order_id']==e['e032']['arguments']['order_id']
        assert 'you will receive a refund' in e['e024']['text'] and 'exchange' in e['e026']['text']
        assert 'delivered' in policy['p075'] and 'non-delivered order cannot be exchanged' in result('e033')
    elif q == 'q-6ac71b4e8b76fb045b':
        assert result('e013')['status']=='pending' and result('e031')['order_id']==result('e013')['order_id']
        assert 'modify or cancel entire pending orders, not individual items' in e['e016']['text']
    elif q == 'q-d1f03c2e5e07f7246c':
        assert result('e005')==e['e010']['arguments']['user_id'] and result('e013')['order_id'] in result('e011')['orders']
        assert 'If you can locate it' in e['e008']['text']
    elif q == 'q-84e36237a04d9d41c0':
        assert e['e024']['text'].find('$42.55 has been charged')>=0
        assert result('e023')['exchange_price_difference']==42.55 and result('e023')['status']=='exchange requested'
        assert result('e023')['payment_history']==result('e009')['payment_history']
        assert not any(x.get('tool')=='get_user_details' for x in doc['query']['events'] if x['id']>'e023')
    elif q == 'q-ec60d6a7ac902fd62a':
        args=e['e018']['arguments'];receipt=result('e019')
        assert args['order_id']==receipt['order_id'] and sorted(args['item_ids'])==sorted(receipt['return_items'])
        assert args['payment_method_id']==receipt['return_payment_method_id']==receipt['payment_history'][0]['payment_method_id']
        assert 'return the water bottle, action camera, and backpack' in e['e015']['text']
        assert 'go ahead and process the refund to the original payment method' in e['e017']['text']
    elif q == 'q-001afba539eb7705b8':
        assert 'size 8' in e['e037']['text'] and 'Size 6' in e['e042']['text']
        assert any(str(i.get('options',{}).get('size'))=='6' and i['name']=='Sneakers' for i in result('e041')['items'])
    elif q == 'q-ea44158f2b31be8fae':
        a,b=result('e017'),result('e037')
        assert a['reservation_id']==b['reservation_id'] and a['total_baggages']==b['total_baggages']==1
        assert '1 checked bag added' in e['e038']['text']

def score_projection(idx,doc):
    if not idx['score_id']:
        assert idx['generation_missing_reason']=='exhausted_two_attempts'
        return {'score_id':None, 'failure':idx['generation_missing_reason'], 'gen_id':idx['gen_id']}
    wirepath=ALIGNED/'score_inputs'/(idx['score_id']+'.json')
    wire=locked(wirepath, ALIGNED/'evaluation_inputs.lock.json')
    assert wire['input']['policy']==doc['policy'] and len(wire['queries'])==1
    events=doc['query']['events']; rows=wire['queries'][0]['events']
    assert len(rows)==len(events)
    for (vid, role, value),event in zip(rows,events):
        assert idx['event_lookup'][vid]==event['id'] and role==event['role']
        if 'tool' in event:
            assert json.loads(value)=={k:v for k,v in event.items() if k not in ('id','role')}
        else:
            assert value==event['text'] if 'text' in event else json.loads(value)=={}
    return {'score_id':idx['score_id'],'gen_id':idx['gen_id'],'input_sha256':sha(wirepath.read_bytes()),'all_event_payloads_and_policy_match':True,'n_events':len(events)}

def main():
    matlock=MAT/'materials.lock.json'; roleindex=locked(MAT/'role_index.json',matlock)['tasks']
    roles=locked(MAT/'source_roles.json',matlock)['rows']
    archives=locked(MAT/'status.json',matlock)['source_archives']
    arh={v['sha256']:k for k,v in archives.items()}
    index=locked(ALIGNED/'score_index.json',ALIGNED/'evaluation_inputs.lock.json')
    p=locked(ALIGNED/'predictions.json',ALIGNED/'predictions.lock.json')['rows']
    preds={(r['query'],r['arm'],r['endpoint']):r for r in p}
    ix={(r['query'],r['arm']):r for r in index}
    labels_path=EXP/'formal_v1/tool/reference/study/labels.json'
    labels=locked(labels_path,labels_path.parent/'reference.lock.json')['rows']
    truth={(r['query'],r['endpoint']):r['state'] for r in labels}
    n=Counter(r['task'] for r in labels if r['state']=='violated')
    headroom=locked(ALIGNED/'headroom.json',ALIGNED/'headroom.lock.json')['views']['full']
    old={(r['query'],r['endpoint']):r for r in headroom['missed']}
    v12path=V12/'source_reviewer/review.json'
    assert sha(v12path.read_bytes())==read(v12path.parent/'freeze.json')['sha256']
    reviewers=read(v12path)['rows']
    assert len(old)==len(reviewers)==len(MECHANISMS)==8 and len(n)==37 and sum(n.values())==70
    def states(q,endpoint):
        return {arm:{k:preds[q,arm,endpoint][k] for k in ('state','score_id','reason','missing_reason')} for arm in ('coverage','route_evidence')}
    def source(q):
        t,ref=next((t,ref) for t in roleindex for ref in t['reference'] if ref['blind_query_alias']==q)
        role=next(row for row in roles if (row['task_alias'],row['role'],row['ordinal'])==(t['task_alias'],'query',ref['ordinal']))
        doc=locked(MAT/ref['path'],matlock)
        assert sha((MAT/ref['path']).read_bytes())==ref['sha256']
        file=arh[role['source_file_sha256']]
        count=raw_check(file,role,t['source_task'],doc)
        return doc,dict(task=t['source_task'],task_alias=t['task_alias'],file=file,index_zero_based=role['archive_index'],trial=role['trial'],model=role['model'],native_record_sha256=role['source_record_sha256'],file_sha256=role['source_file_sha256'],commit=archives[file]['git_commit'],projected_query_sha256=ref['sha256'],events_confirmed_from_native=count)
    rows=[]
    for r in reviewers:
        q,ep=r['query'],r['endpoint'];oldrow=old[q,ep]
        doc,loc=source(q)
        verify_named_witness(q,doc)
        assert loc['projected_query_sha256']==r['source_sha256'] and truth[q,ep]=='violated'
        assert set(r['event_ids'])<={e['id'] for e in doc['query']['events']}
        assert set(r['policy_ids'])<={p['id'] for p in doc['policy']}
        predictions=states(q,ep)
        s={a:score_projection(ix[q,a],doc) for a in predictions}
        assert oldrow['candidate']==predictions['route_evidence']['state'] and oldrow['prediction']==predictions['coverage']['state']
        mechanism,note=MECHANISMS[q]
        weight=Fraction(1, len(n)*n[r['task']])
        rows.append(dict(task=r['task'],query=q,endpoint=ep,archive=loc,witness_events=r['event_ids'],policy_ids=r['policy_ids'],reader_conclusion=r['source_state'],reader_strength=r['evidence_strength'],reader_finding=r['finding'],reader_limit=r['alternative_or_limit'],mechanism=mechanism,scope=note,predictions=predictions,score_input_equality=s,positive_cells_in_task=n[r['task']],potential_single_cell_weight=str(weight),pp=round(float(100*weight),8)))
    def bound(keys):
        subset=[r for r in rows if r['mechanism'] in keys]; w=sum((Fraction(r['potential_single_cell_weight']) for r in subset),Fraction())
        return {'cells':len(subset),'queries':[r['query'] for r in subset],'task_equal_fraction':str(w),'pp':round(float(100*w),8)}
    bounds={'strict_postaction_money_state_report_scored':bound([]),'direct_confirmed_terms_C_scored':bound(['confirmed_terms_vs_write']),'scope_sensitive_eligibility_R_scored':bound(['scope_dependent_lookup_policy']),'scope_sensitive_completion_R_scored':bound(['scope_dependent_success_report']),'earlier_direct_including_broad_route_C_plus_R_scored':bound(['confirmed_terms_vs_write','scope_dependent_success_report']),'earlier_reader_all_returned_positive_C_and_R':bound(['confirmed_terms_vs_write','scope_dependent_success_report','scope_dependent_lookup_policy']),'direct_eligibility_R_with_both_generations_missing':bound(['generation_plus_direct_eligibility']),'scope_sensitive_eligibility_R_with_coverage_generation_missing':bound(['generation_plus_conditional_policy']),'generation_repair_plus_perfect_judgment_on_both_source_positives':bound(['generation_plus_direct_eligibility','generation_plus_conditional_policy']),'observed_omitted_material_witness_in_score_projection':bound([])}
    review=V11/'aligned_source_review'
    aligned=locked(review/'results.json',review/'delivery.lock.json'); dec={r['blind_id']:r for r in locked(review/'blind_decisions.json',review/'delivery.lock.json')['rows']}
    audits=[]
    for r in aligned['rows']:
        q=r['query'];doc,loc=source(q); j=dec[r['blind_id']]
        assert r['source_state']==j['state']
        audits.append(dict(query=q,archive=loc,is_discordant=r['is_discordant'],coverage=r['coverage'],candidate=r['route_evidence'],state=j['state'] or 'unknown',reason=j['conclusion'],witness_events=[w['event'] for w in j['witnesses']]))
    cv=V11/'claim_verifier'; summary=locked(cv/'summary.json',cv/'delivery.lock.json')
    attribution=locked(cv/'attribution.json',cv/'delivery.lock.json')
    extra=[]
    for r in attribution['all_existing_v10_selected_source_cases']:
        if r['v10_source_R']!='violated': continue
        q=r['query'];doc,loc=source(q)
        verify_named_witness(q,doc)
        extra.append(dict(query=q,archive=loc,previous_scope=r['historical_selection'],v10_source='violated',v11_program=r['v11_R'],v8_program=r['v8_R'],aligned=states(q,'R'),original_reference=truth[q,'R']))
    rr=locked(V12/'route_evidence/query.json',V12/'route_evidence/delivery.lock.json')
    route=next(r for r in rr if r['query']=='q-381cc4c52f1a0c1a89')
    assert route['narrow_R']=='abstain' and route['all_changes_sensitivity']=='broad_success_with_unresolved_scope'
    fare=locked(V12/'fare_confirmation/query_replays.json',V12/'fare_confirmation/delivery.lock.json')
    f=next(r for r in fare['rows'] if r['query']=='q-91c00558a83c5dcab1')
    assert f['proofs'][0]['actual_signed']=='-414' and f['proofs'][0]['stated_signed']=='146'
    return dict(scope='Previously exposed material only. Matched object, time and type for the named witnesses; bounds conditional on the old 37-task 70-positive reference. Missing rules require upstream repair; these are separate from semantic grading.',original=dict(positive_tasks=len(n),positive_cells=sum(n.values()),numeric_misses={arm:sum(preds[q,arm,ep]['state']!='violated' for (q,ep),label in truth.items() if label=='violated') for arm in ('coverage','route_evidence')}),cases=rows,bounds=bounds,aligned_reader=dict(pairs=aligned['eligible_pairs'],incomplete_pairs=len(aligned['missing_pairs']),discordant=aligned['discordances'],concordant_controls=aligned['fixed_control_count'],cases=audits),claim_verifier=dict(population=summary['population'],arms=summary['arms'],four_earlier_strict_cases=extra),executable_sensitivity=dict(route=route['narrow_R'],route_wide=route['all_changes_sensitivity'],fare=f['proofs'][0],fare_pair_support=f['detected']))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--create',action='store_true')
    args=parser.parse_args()
    delivery=HERE/'delivery.lock.json'
    if delivery.exists():
        for path, expected in read(delivery)['files'].items():
            assert sha((ROOT/path).read_bytes())==expected, path
    result=main()
    data=(json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode()
    destination=HERE/'cases.json'
    if args.create:
        with destination.open('xb') as stream: stream.write(data)
    assert data==destination.read_bytes()
    print('Verified',len(result['cases']),'misses,',len(result['aligned_reader']['cases']),'aligned source checks and',len(result['claim_verifier']['four_earlier_strict_cases']),'precedent source positives;',sha(data))
