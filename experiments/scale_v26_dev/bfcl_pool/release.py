"""Publish structurally accepted Support with the same final public date projection."""
import importlib.util
from collections import Counter
from pathlib import Path
from render import *

def load_date():
    source=HERE.parent/'bfcl_projection/date_alias.py'
    spec=importlib.util.spec_from_file_location('bfcl_sharing_date_alias',source)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    return m,source
def render_one(tid,slot,card,raw,dates):
    old,masks,shared=v2_projection(tid,card,raw)
    private=dates.wrap_redactor(masks,card['users'],slot)
    public=dates.wrap_redactor(shared,card['users'],'public')
    visible=[]
    for e,prev in zip(raw,old):
        event=dict(prev)
        for k in ('text','args','state','result'):
            if k in e:event[k]=(public if e['kind']=='user' else private).clean(e[k])
        visible.append(event)
    return visible
def prepare():
    date_source,path=load_date()
    structure=read(HERE/'structural_admission.json');summary={r['task']:r for r in structure['rows']}
    totals=Counter();protected=Counter();roles=Counter()
    for tid,card,expected,docs in iter_cases():
        for s in summary[tid]['eligible_slots']:
            ep=raw_episode(tid,s,card,docs);raw=ep['events']
            view=render_one(tid,s,card,raw,date_source)
            assert [r['source_value_sha256'] for r in view]==[r['source_value_sha256'] for r in raw]
            totals.update(e['kind'] for e in view);roles[s]+=1
            bad=privacy_check(raw,view,card['fixture'])
            if bad:protected.update(bad)
    print('renderable',dict(roles),'protected indicators',dict(protected),'projector sha256',hashfile(path),'events',dict(totals))
if __name__=='__main__':prepare()

def publish():
    from public_names import context,apply_mask
    old=read(HERE/'structural_admission.json')
    adm={r['task']:deepcopy(r) for r in old['rows']}
    dates,path=load_date()
    if path.read_bytes()==b'':raise ValueError('missing common date helper')
    counts=Counter();receipt_count=Counter();outputs={};checks=[];named_edits=[];publichashes={};datesummary=Counter();rolebytes=0
    for tid,card,expected,docs in iter_cases():
        aliases=context(tid,card);row=adm[tid];row['files']={}
        shared=dates.wrap_redactor(v2.task_identity(tid,card),card['users'],'public')
        rendered_users=[apply_mask(shared.text(s),aliases) for s in card['users']]
        publichashes[tid]=digest(rendered_users)
        for s in row['eligible_slots']:
            ep=raw_episode(tid,s,card,docs);raw=ep['events']
            old_events,_,_=v2_projection(tid,card,raw)
            current=render_one(tid,s,card,raw,dates);nedits=[]
            for e,prev in zip(current,old_events):
                for key in ('text','args','state','result'):
                    if key not in e:continue
                    if e[key]!=prev[key]:datesummary[s]+=1
                    e[key]=apply_mask(e[key],aliases,edits=nedits,path=(e['id'],key))
            if nedits:named_edits.append({'task':tid,'slot':s,'edits':nedits})
            assert [e['text'] for e in current if e['kind']=='user']==rendered_users
            assert [e['source_value_sha256'] for e in raw]==[e['source_value_sha256'] for e in current]
            bad=privacy_check(raw,current,card['fixture']);assert not bad,(tid,s,dict(bad))
            ep['events']=current;rel=f'support/{tid}/{s}.json';h=save(rel,ep)
            outputs[rel]=h;row['files'][rel]=h;row['roles'][s].update(path=rel,sha256=h)
            counts.update(e['kind'] for e in current);receipt_count[s]+=ep['counts'].get('tool',0)
            rolebytes+=ep['source']['length']
    res={'rows':list(adm.values()),'combined_pool_distribution':old['combined_pool_distribution'],'by_role':old['by_role']}
    save('admission.json',res)
    save('projection_audit.json',{'common_date_helper_sha256':hashfile(path),'public_names_helper_sha256':hashfile(HERE/'public_names.py'),
         'protected_field_text_indicators_after_render':0,'raw_digests_preserved':True,'common_projected_user_turns_sha256':publichashes,'date_changed_fields_per_slot':dict(datesummary),
         'synthetic_name_changes':named_edits,'native_counts':dict(counts),'native_receipts_per_role':dict(receipt_count)})
    ix=read(HERE/'source_index.json')
    full=sum(a['bytes'] for a in ix['archives'])
    rawbytes=sum(r['source_bytes'] for task in adm.values() for r in task['roles'].values())
    save('costs.json',{'four_archives_body_bytes':full,'official_catalog_body_bytes':ix['catalog']['bytes'],'actual_http_body_bytes':full+ix['catalog']['bytes'],
                      'http_requests':5,'new_eligible_rows_original_bytes':rolebytes,'all_112_rows_original_bytes':rawbytes,'local_projected_eligible_files_bytes':sum((HERE/p).stat().st_size for p in outputs),
                      'model_invocations':0,'native_actions_executed':0,'official_grade_accesses':0,'previous_v25_acquisition_included':False})
    files=['roster.json','protocol.json','registration.lock.json','structural.lock.json','source_index.json','structural_admission.json','admission.json','projection_audit.json','costs.json','public_names.py','render.py','release.py']
    outputs.update({name:hashfile(HERE/name) for name in files})
    save('material.lock.json',{'files':outputs,'shared_date_projection_sha256':hashfile(path),'original_v25_role_and_task_data_sha256':hashfile(OLD/'v2/material.lock.json')})
    print('released',hashfile(HERE/'material.lock.json'),'roles',sum(old['by_role'].values()),'events',dict(counts))
