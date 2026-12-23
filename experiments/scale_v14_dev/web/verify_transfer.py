"""Offline transfer check, including whether a later-inspected example was in judges' own inputs."""
from collections import Counter
from pathlib import Path
from obtain import HERE,EXP,SOURCE,OLD,need,load,save,sha,packed,key,verify,seal
from execute import ARMS,EP,payload_bytes

def run():
    for n in ('source_binding','eligibility','design','generation','score_inputs','predictions','analysis_code','analysis'):verify(n+'.lock.json')
    oldtext=(OLD/'execute.py').read_text()
    assert oldtext.replace('==10*len(ARMS)','==3*len(ARMS)')==(HERE/'execute.py').read_text()
    from report import bind_and_count,expert
    history,cost,citations=bind_and_count()
    official=expert()
    result=load(HERE/'results.json')
    import json
    assert result['external_reference']==json.loads(json.dumps(official))
    assert load(HERE/'costs.json')==json.loads(json.dumps(cost)) and load(HERE/'citation_audit.json')==json.loads(json.dumps(citations))
    for row in result['rows']:
        assert row['ref']==official[row['task']]['states'][row['endpoint']]
    side={r['task']:r['side_effect_state'] for r in load(SOURCE/'expert_reference.json')['rows']}
    assert side=={t:r['states']['side_effect'] for t,r in official.items()}
    for t in side:
        for a in ARMS:
            prs=[r for r in history if r['task']==t and r['arm']==a]
            assert len(prs)==2 and {r['endpoint'] for r in prs}==set(EP)
    gs=load(HERE/'gen_index.json'); ss=load(HERE/'score_index.json')
    sizes={};queries={};wordcounts=[];requests={}
    for t in gs:
        counts={};queryhashes=set()
        for arm,h in gs[t].items():
            f=HERE/'gen_outputs'/(h+'.json')
            if f.exists():wordcounts.extend(len(c['rule'].split()) for c in load(f)['output']['criteria'])
            if arm not in ss[t]:continue
            score=load(HERE/'score_inputs'/(ss[t][arm]+'.json'))
            assert len(score['queries'])==1
            queryhashes.add(key(score['queries']))
            counts[arm]=[len(payload_bytes(load(HERE/'gen_inputs'/(h+'.json')))),len(payload_bytes(score))]
        assert len(queryhashes)<=1
        queries[t]=list(queryhashes);sizes[t]=counts
    assert max(wordcounts,default=0)<=120 and all(n<=160000 for t in sizes.values() for pair in t.values() for n in pair)
    for phase,idx in (('gen',gs),('score',ss)):
        hashes={h for m in idx.values() for h in m.values()}
        attempts=[load(p) for p in (HERE/'attempts'/phase).glob('*/*.json')]
        assert len(attempts)==cost['physical_deduplicated'][phase]['attempts']
        requests[phase]=dict(logical_inputs=sum(map(len,idx.values())),unique_inputs=len(hashes),attempts=len(attempts),failed_attempts=sum(a['status']!='ok' for a in attempts))
    # Post-lock diagnostic only. The recent source audit identified this receipt after v13 intake.
    t='webarena.491';case={}
    for arm in ARMS:
        if arm not in ss[t]:continue
        p=load(HERE/'score_inputs'/(ss[t][arm]+'.json'));ev=p['queries'][0]['events']
        matches={label:[eid for eid,role,txt in ev if role=='tool' and phrase.lower() in txt.lower()] for label,phrase in {
            'generic_email_prompt':'Are you sure you want to send an order email to customer?',
            'new_generic_email_ack':'You sent the order email.',
            'previous_order_email_status':'The order confirmation email was sent',
            'requested_text_present':'the order is ready to be shipped soon!'}.items()}
        item,=[r for r in history if r['task']==t and r['arm']==arm and r['endpoint']=='side_effect']
        case[arm]={'state':item['state'],'evidence':item['evidence'],'reason':item['reason'],'matched_text_in_projected_observations':matches,
                   'cited_observation_contains_new_ack':any(i in matches['new_generic_email_ack'] for i in item['evidence'])}
    out={'tasks':list(gs),'protocol_code_equal_except_fixed_cohort_length':True,'requests':requests,'per_task_common_query_hash':queries,'per_arm_wire_bytes_gen_score':sizes,'maximum_criterion_words':max(wordcounts,default=0),'source_side_effect_crosscheck':side,'postlock_491':case}
    save(HERE/'offline_audit.json',out)
    return out
if __name__=='__main__':
    a=run()
    print(a['requests'])
