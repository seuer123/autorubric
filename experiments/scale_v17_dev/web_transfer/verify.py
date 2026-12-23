from run import *
def audit():
    check('design');check('predictions')
    p,r,f,rf=source('webarena.491');tickets=load(H/'index.json');aq={j['arm']:load(H/'score_inputs'/(j['hash']+'.json')) for j in tickets}
    assert aq['control']==p and wire(aq['control'])==wire(p)
    d=copy.deepcopy(aq['restored']);events=d['queries'][0]['events'];span=load(H/'protocol.json')['webarena.491']['raw_zero_based_lines'];sl=r['steps'][0]['axtree'].splitlines()[span[0]:span[1]+1]
    e,=[x for x in events if x[0]=='p000o'];tail='\n'+'\n'.join(sl);assert e[2].endswith(tail);e[2]=e[2][:-len(tail)]
    assert d==p and len(sl)==15 and sl[0].strip()=="StaticText 'Last Orders'"
    got=load(H/'predictions.json');cost=load(H/'costs.json')
    for j in tickets:
        arm=j['arm'];h=j['hash'];doc=aq[arm]
        at=[load(z) for z in sorted((H/'attempts/score'/h).glob('*.json'))]
        assert key(doc)==h and len(wire(doc))==j['wire_bytes'] and len(at)==cost[arm]['attempts']
        out=load(H/'score_outputs'/(h+'.json'));assert not out['tool_events'] and out['model_requested']==wk.MODEL
        assert out['output']==wk.checked_obj(out['raw'],'score',doc) and out['packet_sha256']==h
        assert [dict(arm=arm,**x) for x in out['output']['judgments']]==[x for x in got if x['arm']==arm]
    ext=load(V/'results.json')['external_reference']['webarena.491']
    pre=load(A/'results.json')['webarena.491']['evidence']
    refresh=[dict(**j,external=ext['states'][j['endpoint']],agrees=j['state']==ext['states'][j['endpoint']]) for j in got]
    save(H/'results.json',{'comparison':refresh,'source_annotation_rows':ext['annotator_rows'],'independent_query_references':1,'independently_issued_requests':len(tickets),
           'observable_boundary':{'newly_available_global_rank':pre['matched_customer_row_rank_on_global_dashboard'],'first_row_relation_to_user_intent':'ranked first in global Last Orders; dates, all other statuses and full customer history not supplied','custom_message_dispatch_confirmed':pre['observable_custom_delivery_receipt'],'separate_generic_email_first_ack_step':pre['earliest_generic_email_ack_full_tree']},
           'query_identity_sha256':sha(rf),'control_matches_previous_wire_bytes':True,'restored_only_source_lines':span,'costs':cost})
    print(sha(H/'results.json'))
if __name__=='__main__':audit()
