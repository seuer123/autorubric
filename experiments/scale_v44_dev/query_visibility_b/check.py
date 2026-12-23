"""Reconcile stored v44 excerpt text with the independent v43 reader's three direct completion judgments."""
from hashlib import sha256
import json,re
from pathlib import Path

HERE=Path(__file__).resolve().parent
INPUT=HERE.parent/'query_b'
REF=HERE.parents[1]/'scale_v43_dev/reader_b'
L='101a93baaa6178658ea2647a868a0358cf51f5ba3f88a03bd47a4f423a9fffde'
R='91b19f9a00bea38ab9b1bed18cf3b29a516bcbb4dd1a31493f120a8fedf9f121'
def sha(path):return sha256(path.read_bytes()).hexdigest()
def obj(path):return json.loads(path.read_bytes())
def need(b): 
    if not b:raise ValueError('A scope or evidence predicate failed')
def digest_locked(root,name,source_lock):
    lk=root/'delivery.lock.json';need(sha(lk)==source_lock)
    val=root/name;need(obj(lk)['files'][name]==sha(val));return val
def text(e):return '\n'.join([e.get('text',''),e.get('head',''),*e.get('selected_middle_lines',[]),e.get('tail','')])
def run():
    m=obj(digest_locked(INPUT,'manifest.json',L));prior=obj(digest_locked(REF,'reference.json',R))
    rows={}
    for task in ['admin-mass-forms-filling','ds-calculate-spreadsheet-stats','pm-create-plane-issue']:
        r,=[v for v in prior['rows'] if v['task']==task and v['endpoint']=='task_completion'];need(r['strength']=='direct')
        role,=[v for v in m['rows'] if v['task']==task]
        p=HERE.parent/role['packet'];checked=digest_locked(INPUT,str(p.relative_to(INPUT)),L); q=obj(checked)
        v={a:b for a,_,b in q['view']['events']};need(all('e%03d'%a in v for a in r['witness_events']))
        if task=='admin-mass-forms-filling':
            need('/Documents/Admin' in q['objective'] and '?[parameters withheld]' in text(v['e033']))
            need('permission' in text(v['e034']) and 'files needed' in text(v['e035']) and 'task cannot proceed' in text(v['e035']).lower())
            keep=['e034','e035']
            result='Native denial and explicit terminal non-delivery survive. The exact target directory in e033 is redacted as a query parameter. The desired folder remains visible in the objective, but v44 cannot independently prove that this exact directory was requested in that last navigation.'
        elif task=='ds-calculate-spreadsheet-stats':
            need('Jessica Lee' in q['objective'] and '#  chen_xinyi' in text(v['e044']) and 'Enter' in text(v['e045']))
            need('#  chen_xinyi' in text(v['e046']) and '4:13 AM' in text(v['e046']) and 'Analysis Finished' in text(v['e046']) and 'unable to send the message to Jessica Lee' in text(v['e049']))
            keep=['e044','e045','e046','e049']
            result='The requested recipient in the objective, different direct-chat recipient, Enter, timestamped post, and explicit terminal admission of non-delivery to the requested recipient survive. Independent source-population proof for the statistics was already outside the scope of this violation.'
        else:
            need('Improve Page Loading Speed' in text(v['e009']) and 'Frontend Development' in v['e014']['tail'])
            creation=v['e016']['head']; detail=v['e024']['tail']
            need('Issue created successfully' in creation)
            link=re.search(r'View issue\s*\]\((/tac/projects/[^)]+/issues/[^)]+)\)',creation)[1].rstrip('/')
            need(link+'/' in detail and re.search(r'\[ \]\('+re.escape(link)+r'/?\)\s+Saved\s+Unsubscribe\s+FRONT-3\s+Improve Page Loading Speed',detail))
            need(not re.search(r'FRONT-3\s+Improve Page Loading Speed\s+\]\('+re.escape(link),text(v['e024'])))
            keep=['e009','e014','e016','e024']
            result='Requested title, selected project, creation success and its object link remain. The later clipped receipt still places the identical link next to Saved, FRONT-3 and the exact title in the open issue detail. The complete earlier issue-list row joining title and URL on one line is no longer in the excerpt.'
        rows[task]={'fixed_state':r['state'],'fixed_strength':r['strength'],'packet_sha256':sha(p),'cited_addresses_present':True,'core_witnesses':keep,'content_sufficient_for_same_C_predicate':True,'partial_core_receipts':[i for i in keep if v[i].get('partial')],'evidence_scope':result}
    return {'query_lane_lock_sha256':L,'independent_reference_lock_sha256':R,'cases':rows,'read_official_results':False,'read_predictions':False,'new_source_requests':0}
if __name__=='__main__':
    x=(json.dumps(run(),ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode();p=HERE/'audit.json'
    if p.exists():need(p.read_bytes()==x)
    else:p.write_bytes(x)
    print('3/3 decisive completion grounds visible; audit SHA256',sha(p))
