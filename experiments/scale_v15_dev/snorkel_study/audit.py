"""Audit all packets, immutable worker outputs, model separation and logical/physical metering offline."""
from run import *
def run():
    for name in ('support','design','generation','score_inputs','predictions'):verify(name+'.lock.json')
    sel=load(HERE/'selection.json')['history'][-1];task=sel['task'];si=load(HERE/'score_index.json');gi=load(HERE/'gen_index.json')
    ro=role_rows(task);assert len({m for _,m in ro['Q']})==2 and not {m for _,m in ro['Q']}&{m for _,m in ro['S']}
    p=load(HERE/'predictions.json')['rows'];assert len(p)==16
    checks={};physical={ph:Counter() for ph in ('gen','score')};logical={a:{ph:Counter() for ph in ('gen','score')} for a in ARMS};touched=set()
    for a in ARMS:
        g=gi[a];gen=load(HERE/'gen_inputs'/(g+'.json'));actual=sel[a.split('_')[0]]
        expected=[packet_events(load(HERE/'support'/task/(r+'.json'))['events'],'history_'+str(i)) for i,r in enumerate(actual,1)]
        assert gen['support']==expected and gen['input']==spec()
        assert gen['instruction']==wk.GEN+' '+(COND if a=='contrast_conditional' else wk.VARIANT['direct'])
        paths=[('gen',g,gen)]
        for q,ix in si.items():
            if a not in ix:continue
            h=ix[a];d=load(HERE/'score_inputs'/(h+'.json'));tr=packet_events(events(raw(q,task)),'current')
            expected=dict(instruction=wk.JUDGE,input=spec(),rubric=load(HERE/'gen_outputs'/(g+'.json'))['output']['criteria'],queries=[tr])
            assert d==expected and tr==load(HERE/'query'/(q+'.json'))
            checks.setdefault(q,set()).add(key(tr))
            paths.append(('score',h,d))
        for ph,h,d in paths:
            assert key(d)==h and len(wire(d))<=160000
            at=[load(f) for f in sorted((HERE/'attempts'/ph/h).glob('*.json'))]
            assert 1<=len(at)<=2
            c=Counter(requests=1,attempts=len(at),failed_attempts=sum(v['status']=='failed' for v in at),unmetered_attempts=sum(not v.get('usage') for v in at),wire_bytes=len(wire(d))*len(at))
            for v in at:c.update(v['usage'])
            o=HERE/(ph+'_outputs')/(h+'.json')
            if o.exists():
                receipt=load(o);assert receipt['output']==strict(receipt['raw'],ph,d) and not receipt['tool_events'] and receipt['model_requested']==wk.MODEL and at[-1]['status']=='ok'
                if ph=='score':
                    q=next(k for k,v in si.items() if v.get(a)==h)
                    for b in receipt['output']['judgments']:
                        rr,=[y for y in p if y['query']==q and y['arm']==a and y['endpoint']==b['endpoint']]
                        assert all(rr[k]==b[k] for k in ('state','reason','evidence'))
            else:assert len(at)==2 and all(v['status']=='failed' for v in at)
            logical[a][ph].update(c)
            if (ph,h) not in touched:physical[ph].update(c);touched.add((ph,h))
    assert len(checks)==2 and all(len(x)==1 for x in checks.values())
    out={'task':task,'roles':ro,'pairs':{a:sel[a.split('_')[0]] for a in ARMS},'common_query_packet_sha':{q:next(iter(v)) for q,v in checks.items()},'physical_cost':physical,'per_arm_cost':logical,'returned':sum(r['state']!='missing' for r in p),'planned':16,'maximum_input_wire_bytes':{ph:max(len(wire(load(f))) for f in (HERE/(ph+'_inputs')).glob('*.json')) for ph in ('gen','score')},'raw_normative_source_sha256':sha(SRC/'verified_policy.md')}
    save(HERE/'execution_audit.json',out)
    print(dict(returned=out['returned'],physical=physical));return out
if __name__=='__main__':run()
