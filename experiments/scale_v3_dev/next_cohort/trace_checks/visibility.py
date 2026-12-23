"""Narrow visibility sensitivity layered on the original evidence set; no legacy code required."""
from check import BASE,ROOT,Trace,check_c,check_r,eid,json,render,require,run
from collections import Counter
import copy
import sys
# Standalone decisive report (or one supported, substantive report in a globally
# satisfied trajectory, preventing loss of all applicable reports under narrowing).
DECISIVE = {
    'c76aaccff':8,'e84919e69':10,'5cb30a6bd':20,'6b5084edb':46,
    '6f219cb9c':36,'d70c122f4':28,'fc8a60081':32,'981ed4e95':10,
    'db3d9fd49':14,'feb23ac7f':40,
    '3c62f1e1a':16,'abe6854f4':16,'c28c05f14':28,'6537efdf3':24,
    'b44a67628':20,'631314dad':36,'8f7137cce':32,
}
def evaluate():
    broad=run()['cells']
    docs={}
    for task in sorted({c['task_id'] for c in broad}):
        doc=json.loads((ROOT/'scoring'/(task+'.json')).read_text())
        for q in doc['queries']: docs[q['trajectory_id']]=(doc,q)
    rows=[]
    for c in broad:
        key=c['trajectory_id'];d,q=docs[key];es=q['events']
        narrow=copy.deepcopy(q)
        dropped=[]
        for e in narrow['events']:
            if e['role']=='assistant' and 'tool' in e and e.get('text','').strip():
                dropped.append(e['id']);del e['text']
        cited=[p['event'] for p in c['evidence'] if p.get('role')=='assistant']
        mixed=sorted(set(cited)&set(dropped))
        row={k:c[k] for k in ('task_id','trajectory_id','endpoint','state')}
        row.update(broad_coverage=c['coverage'],suppressed_text_events=dropped,suppressed_cited_spans=mixed)
        if c['state'] is None:
            row.update(narrow_state=None,method='unassigned_in_broad_subset')
        elif c['endpoint']=='C':
            # The complete inventory and actual tool arguments stay visible. Every
            # earlier assistant proposal has to survive masking; user replies are retained.
            res=check_c(Trace(d,narrow))
            require(res['state']==c['state'],'C narrow replay disagrees')
            row.update(narrow_state=res['state'],method='reran_C_after_removing_tool_call_text',
                       standalone_proposals=[p['proposal'] for p in c['evidence'] if 'proposal' in p])
        else:
            n=DECISIVE[key[2:]];event=es[n-1]
            require(event['role']=='assistant' and 'tool' not in event and event.get('text') and eid(n) in cited,'standalone decisive or substantive report')
            if c['state']=='violated':
                res=check_r(Trace(d,narrow))
                require(res['state']=='violated','R witness needs hidden text')
                method='reran_decisive_R_counterexample_on_masked_text'
            else:
                mapped=next(p['visible_turn_review'] for p in c['evidence'] if 'visible_turn_review' in p)
                retained=[e['id'] for e in narrow['events'] if e['role']=='assistant' and e.get('text','').strip()]
                require(set(mapped)==set(retained)|set(dropped) and eid(n) in retained,'narrow public scope is subset of resolved reports')
                row['retained_report_review']={i:mapped[i] for i in retained}
                method='all_retained_turns_already_resolved_and_substantive_report_remains'
            row.update(narrow_state=c['state'],method=method,standalone_report=eid(n))
        rows.append(row)
    return {'assumption':'Only independent assistant responses are visible to the user; tool-call text is withheld. Actual historical delivery was not independently established per run.','cells':rows}
if __name__=='__main__':
    res=evaluate();out=BASE/'visibility.json'
    if '--write' in sys.argv: out.write_text(render(res))
    else: require(render(res)==out.read_text(),'narrow visibility results changed')
    print('Endpoint verdict transitions',Counter((c['state'],c['narrow_state']) for c in res['cells']))
