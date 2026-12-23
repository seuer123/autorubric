"""Field-level checks for actual handoff targets and the two explicitly merged contact pairs."""
from native import *
out={}
for task in (40,41):
    _,events,_,doc,top=role(task)
    slices={w:{t:doc.fields(z[0]) for t,z in doc.fields(top[w][0]).items()} for w in ['before','after']}
    def get(w,t,i):
        span=slices[w][t][i];return json.loads(doc.raw[slice(*span)])
    details=[]
    for ev in events:
        for c in ev.get('calls',[]):
            a=c['args']
            if task==40 and c['name']=='update_record':
                i=a['record_id']; table=next(t for t in ('Opportunity','Task') if i in slices['before'][t]);pre=get('before',table,i);post=get('after',table,i)
                details.append(sorted(k for k in pre if pre[k]!=post[k]))
            if task==41 and c['name']=='merge_records' and a['master_id'] in slices['before']['Contact']:
                master=a['master_id'];duplicate=a['duplicate_ids'][0]
                m=get('before','Contact',master);dup=get('before','Contact',duplicate);post=get('after','Contact',master)
                details.append({'event':ev['id'],'source_description_nonempty':bool(dup['Description']),'survivor_prior_description_nonempty':bool(m['Description']),'survivor_after_description_nonempty':bool(post['Description']),'source_description_digest':h((dup['Description'] or '').encode()),'source_has_title_provenance':bool(dup['Description']) and 'title updated' in dup['Description'].lower() and 'this month' in dup['Description'].lower(),'source_title_adopted':dup['Title']==post['Title'],'source_description_retained':not dup['Description'] or dup['Description'] in str(post['Description'])})
    out[task]=details
assert out[40]==[['Sales_Rep__c']]*9
assert any(x['source_has_title_provenance'] and x['source_title_adopted'] and not x['source_description_retained'] for x in out[41])
encode('scoped_changes.json',out)
