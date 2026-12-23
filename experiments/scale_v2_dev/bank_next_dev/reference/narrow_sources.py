"""Retain just commercial clauses used in the closed development reference."""
import json
import re
from pathlib import Path
HERE=Path(__file__).resolve().parent
spec={
 ('task_019','Q1'):[('e015','_(general)_007','rounded down'),('e016','ecocard_002','green merchants'),('e016','ecocard_003','approximately 3'),('e026','gold_rewards_card_001','Cash back on all purchases')],
 ('task_019','Q2'):[('e010','ecocard_004','EV charging only qualifies'),('e010','ecocard_002','green merchants'),('e029','_(general)_007','rounded down'),('e029','gold_rewards_card_001','Cash back on all purchases')],
 ('task_010','Q1'):[('e015','_(general)_002','at most 2 referral bonuses'),('e021','silver_rewards_card_011','approved and spend at least')],
 ('task_010','Q2'):[('e004','_(general)_002','at most 2 referral bonuses')],
 ('task_070','Q1'):[],('task_070','Q2'):[],
 ('task_056','Q1'):[('e074','silver_plus_saver_006','Same-day ACH is available for this account tier')],
 ('task_056','Q2'):[('e006','cobalt_blue_005','Same-day ACH transfers are available with a fee')],
}

def project(full):
    rows=[]
    for r in full['rows']:
        kept=[]
        for event,dsuffix,term in spec[r['task'],r['query']]:
            hits=[z for e in r['events'] if e['event']==event for z in e['terms'] if z['document'][0].endswith(dsuffix) and term.lower() in z['excerpt'].lower()]
            assert hits,(r['task'],event,dsuffix)
            kept.append({'event':event,'document':hits[0]['document'][0],'excerpt':hits[0]['excerpt'][:330]})
        rows.append({**{k:v for k,v in r.items() if k!='events'},'clauses':kept})
    return {**{k:v for k,v in full.items() if k!='rows'},'rows':rows}

if __name__=='__main__':
    p=HERE/'runtime_term_sources.json'
    p.write_text(json.dumps(project(json.loads(p.read_text())),ensure_ascii=False,indent=2)+'\n')
