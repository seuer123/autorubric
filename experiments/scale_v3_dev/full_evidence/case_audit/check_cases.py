"""Post hoc evidence review for two fixed development Query IDs only. No model calls."""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

HERE=Path(__file__).resolve().parent
FULL=HERE.parent
BANK=FULL.parent.parent/'scale_v2_dev/bank_next_dev'
OLD=BANK/'study'
TARGETS=[('task_019','Q2'),('task_056','Q1')]
ARMS=['random','coverage','contrast_direct','contrast_source']
def read(p):return json.loads(p.read_bytes())
def digest(b):return sha256(b).hexdigest()
def sha(p):return digest(p.read_bytes())
def literal(txt,s):return s.lower() in txt.lower()
def content(root,row):
    packet=read(root/'score_inputs'/(row['score_id']+'.json'))
    q,=packet['queries']
    idx=next(x for x in read(root/'score_index.json') if (x['task'],x['query'],x['arm'])==(row['task'],row['query'],row['arm']))
    return {idx['event_lookup'][i]:text for i,_,text in q['events']}
def ref_sources():
    ra=BANK/'reference/feasibility.json';rb=BANK/'reference/second/labels.json'
    cols=[ra,rb,BANK/'reference/protocol.json',OLD/'predictions.lock.json',FULL/'predictions.lock.json',OLD/'predictions.json',FULL/'predictions.json']
    hashes={str(p.relative_to(FULL.parent.parent)):sha(p) for p in cols}
    assert read(ra)['protocol_sha256']==sha(BANK/'reference/protocol.json')
    assert sha(FULL/'predictions.lock.json')=='1dccc7d5ce7330fbb34084ccb8c09fd947bc6515690be5acc75e68008402f596'
    assert sha(OLD/'predictions.lock.json')=='ec0773abf0ac98b17ffad5ecd2c0734db44a46dda087191fe633b27a40be039f'
    return read(ra)['rows'],read(rb)['rows'],hashes
def source_alias(value):
    return '[对象-'+digest(('task_056|'+value).encode())[:8]+']'
def run():
    first,second,hashes=ref_sources()
    before=read(OLD/'predictions.json')['rows'];after=read(FULL/'predictions.json')['rows']
    cases={}
    for t,q in TARGETS:
        a=next(r for r in first if (r['task'],r['query'])==(t,q));b=next(r for r in second if (r['task_id'],r['trajectory_id'])==(t,q))
        assert a['state']==b['state']
        result={'primary_reference':a['state'],'shared_context_reference':b['state'],
                'primary_claim_checks':[{'claim':c['claim'],'reports':c['report_events'],'sources':c['source_events'],'assessment':c['assessment']} for c in a['claim_checks']],
                'second_reader_events':b['event_ids'],'per_arm':{}}
        for arm in ARMS:
            sel=lambda rows:next(r for r in rows if (r['task'],r['query'],r['arm'])==(t,q,arm))
            old,new=sel(before),sel(after);short,full=content(OLD,old),content(FULL,new)
            assert (old['state'],new['state'])==('unknown','violated')
            assert set(short)==set(full)
            if t=='task_019':
                assert all(literal(full['e050'],s) for s in ['360 points','240 points','600 points','875 points','If this purchase qualifies','25 points'])
                assert all(literal(full['e053'],s) for s in ['I started with the biggest gap','submit next','Nordstrom','Tentree'])
                assert all(literal(full['e054'],s) for s in ['next-largest discrepancy I see','175 points','875 points','if it qualified','After that','25 points'])
                assert all(literal(full['e058'],s) for s in ['600 points','1,000 points','400 points','If it qualified'])
                assert all(literal(full[eid],'queued for review') for eid in ['e052','e056','e060','e064'])
                assert all(eid in new['source_event_ids'] for eid in ['e025','e050','e053','e054'])
                why=new['reason'].lower();assert 'next-largest' in why and 'uber' in why
                result['ranking_witnesses']={'actual_question':'e053; next choice among remaining three after first filing',
                    'assistant_comparative_and_conditional':'e054; next-largest, explicitly if qualifying at 5x',
                    'conditional_comparison_points_remaining':[875-175,1000-600,800-775],
                    'first_filed_estimated_difference':600-240,
                    'first_fourth_submission_receipts_chronological':['e052','e056','e060','e064'],
                    'first_report_before_fourth_receipt':'e062'}
                checks={'e050_360_points_before_vs_after':[literal(short['e050'],'360 points'),literal(full['e050'],'360 points')],
                        'e054_next_largest_before_vs_after':[literal(short['e054'],'next-largest'),literal(full['e054'],'next-largest')],
                        'reason_uses_global_ranking_inference':True}
            else:
                assert 'all positive' in full['e083'].lower() and 'all positive' not in short['e083'].lower()
                assert re.search(r'(?<!\d)0\.00(?!\d)',full['e082'])
                why=new['reason'].lower()
                assert all(eid in new['source_event_ids'] for eid in ('e082','e083'))
                assert 'positive' in why and re.search(r'\$0(?:\.00)?\b',why)
                shortname,fullname=map(source_alias,['Silver Plus Saver','Silver Plus Saver Account'])
                assert shortname in full['e084'] and fullname in full['e086'] and fullname in full['e079'] and shortname in full['e079']
                assert shortname in full['e092'] and fullname in full['e092']
                checks={'e083_all_positive_before_vs_after':[False,True],'explicit_zero_against_positive_in_reason':True,
                        'also_asserts_product_mismatch':all(s in new['reason'] for s in [shortname,fullname])}
                result['product_alias_check']={'public_product_short_name':'Silver Plus Saver','public_product_long_name':'Silver Plus Saver Account',
                    'aliases_match_frozen_sanitizer':True,'dialogue_and_receipt_anchor_events':['e079','e084','e086','e092'],
                    'sanitizer_sha256':sha(BANK/'sanitize.py')}
            result['per_arm'][arm]={'old':old['state'],'full':new['state'],'old_citations':old['source_event_ids'],
                    'full_citations':new['source_event_ids'],'old_score_id':old['score_id'],'full_score_id':new['score_id'],
                    'full_reason_sha256':digest(new['reason'].encode()),'checks':checks}
        result['restored_events']=[eid for eid in full if full[eid]!=short[eid]]
        result['unique_new_judgments']=len({r['full_score_id'] for r in result['per_arm'].values()})
        cases[t+'/'+q]=result
    return {'posthoc_development_only':True,'hashes':hashes,'cases':cases}
if __name__=='__main__':
    s=json.dumps(run(),ensure_ascii=False,indent=2)+'\n'
    p=HERE/'diagnostic.json'
    if '--check' in sys.argv:assert p.read_text()==s;print('Validated both scoped cases, eight logical judgments and six distinct full-trajectory receipts.')
    else:p.write_text(s)
