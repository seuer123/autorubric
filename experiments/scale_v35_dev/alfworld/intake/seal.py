"""Seal separate readers, source entrance checks, and generator-only packages."""
from pathlib import Path
from collections import Counter
from source import BASE, HERE, EX, READ, SIG, ENC, write, manifest, REG


def summarize():
    records,meta,cfg=manifest();plan=READ(BASE/'roster.json');support_pack={};admissions=[];roles=[];qfiles={tag:{} for tag in 'ab'};goal_pairs=0;opening_pairs=0;dups=0
    for task_data in plan['tasks']:
        task=task_data['task'];group=sorted(((dict(r,row=n)) for n,r in records.items() if r['task']==task),key=lambda r:r['slot']);qr=group[0];assert qr['slot']=='Q1'
        occupied={};case=[];eligible=[];eligible_fams=set();support_pack[task]={};q=None;available=0
        for r in group:
            slot=r['slot'];is_query=slot=='Q1';f=(BASE/f"query_{r['shard']}"/(task+'.json') if is_query else HERE/'support_roles'/task/(slot+'.json'))
            t={'slot':slot,'task':task,'row':r['row'],'transcript_id':r['transcript_id'],'model':r['model'],'published_family':r['published_family'],'published_strategy':r['agent_type']};reasons=[]
            if not f.is_file():reasons.append('missing_role');t['status']='missing'
            else:
                obj=READ(f);available+=1;s=obj['source_binding'];goal=obj['goal'];v=obj['view'];assert obj['query' if is_query else 'support']==r['transcript_id'] and obj['task']==task and s['file_row_number']==r['row']
                assert v['events'] and v['events'][0][:2]==['t000','tool'];initial=v['events'][0][2];prefix,g=initial.rsplit('Your task is to:',1);assert g.strip()==goal
                for i,(eid,role,text) in enumerate(v['events']):assert eid==f't{i:03}' and role in ('assistant','tool') and isinstance(text,str)
                pub=SIG(ENC([[k,x] for _,k,x in v['events'][1:]]));assert pub==s['execution_content_sha256']
                assert SIG(initial.encode())==s['opening_utf8_sha256'] and SIG(prefix.encode())==s['initial_description_utf8_sha256'] and SIG(goal.encode())==s['goal_utf8_sha256']
                n=len(v['events']);t.update(packet_sha256=SIG(f.read_bytes()),packet_relative_to_alfworld=str(f.relative_to(BASE)),opening_sha256=s['opening_utf8_sha256'],initial_description_sha256=s['initial_description_utf8_sha256'],goal_sha256=s['goal_utf8_sha256'],execution_content_sha256=pub,public_source_wrapper_sha256=s['public_fields_before_action_filter_sha256'],events=n,tool_events=sum(x[1]=='tool' for x in v['events']),unrecognized_actions=len(s['invalid_action_ids']),filtered_banners=len(s['filtered_banner_ids']),terminal_observed_role=v['events'][-1][1]);
                if is_query:
                    q=(initial,goal);qfiles[r['shard']][f.name]=t['packet_sha256'];assert v['id']=='current'
                else:
                    same_goal=q is not None and goal==q[1];same_open=q is not None and initial==q[0];goal_pairs+=int(same_goal);opening_pairs+=int(same_open)
                    if not same_goal:reasons.append('goal_mismatch_or_query_missing')
                    if not same_open:reasons.append('opening_mismatch_or_query_missing')
                    if r['published_family']==qr['published_family'] or r['model']==qr['model']:reasons.append('query_source_identity_overlap')
                    if v['id']!=r['transcript_id']:raise ValueError('role ID mismatch')
                    if pub in occupied:reasons.append('duplicate_visible_execution');dups+=1
                    if not reasons:
                        eligible.append(r['transcript_id']);eligible_fams.add(r['published_family']);support_pack[task][r['transcript_id']]=v
                if not reasons:occupied.setdefault(pub,slot)
                t['status']='excluded' if reasons else 'eligible'
                if 'duplicate_visible_execution' in reasons:t['duplicate_of_slot']=occupied[pub]
            t['issues']=reasons;case.append(t);roles.append(t)
        admitted=q is not None and len(eligible)>=3 and len(eligible_fams)>=2
        admissions.append({'task':task,'status':'admitted' if admitted else 'excluded','goal':q[1] if q else None,'query_id':qr['transcript_id'],'eligible_support_ids':eligible,'eligible_support_families':sorted(eligible_fams),'planned_supports':8,'available_roles':available,'eligible_support_count':len(eligible),'full_visible_opening_equality':sum('opening_mismatch_or_query_missing' in r['issues'] for r in case)==0 and available==9,'complete_simulator_fixture_equivalence':'unavailable','public_reference_availability':'requires independent Query assessment','role_diagnostics':{r['slot']:r['issues'] for r in case if r['issues']}})
    counts={'planned_tasks':6,'planned_roles':54,'present_roles':sum(r['status']!='missing' for r in roles),'planned_support_query_comparisons':48,'equal_public_openings':opening_pairs,'equal_native_goals':goal_pairs,'duplicate_public_executions_within_case':dups,'admitted_tasks':sum(r['status']=='admitted' for r in admissions),'eligible_supports':sum(r['eligible_support_count'] for r in admissions),'available_queries':sum(map(len,qfiles.values()))}
    return {'counts':counts,'tasks':admissions},support_pack,roles,qfiles

def main():
    admission,supports,roles,qfiles=summarize();cfg=READ(EX/'scale_v34_dev/source_candidate/prereg.json');receipt=READ(HERE/'transport.json')
    assert len(receipt['rows'])==54 and len({r['row'] for r in roles})==54
    sources={'registration_sha256':REG,'archive_revision':cfg['revision'],'publisher_parquet_sha256':cfg['artifact_sha256_publisher'],'column':'turns','event_address':'tNNN is zero-padded native turn_index, starting t000','projection_sha256':SIG((HERE/'source.py').read_bytes())}
    for tag,fs in qfiles.items():
        write(BASE/('query_'+tag)/'release.lock.json',{'shard':tag,'files':fs,**sources,'roles':[{k:r[k] for k in ['task','row','transcript_id','events','packet_sha256','public_source_wrapper_sha256']} for r in roles if r['slot']=='Q1' and r['status']=='eligible' and (r['task']+'.json') in fs]})
    write(HERE/'roles.json',{'rows':roles});write(HERE/'supports.json',supports);write(HERE/'admission.json',admission)
    files={str(p.relative_to(HERE)):SIG(p.read_bytes()) for p in sorted(HERE.glob('support_roles/*/*.json'))};files.update({n:SIG((HERE/n).read_bytes()) for n in ['source.py','seal.py','verify.py','roles.json','admission.json','supports.json','transport.json']});files.update({'../query_'+k+'/release.lock.json':SIG((BASE/('query_'+k)/'release.lock.json').read_bytes()) for k in qfiles});write(HERE/'material.lock.json',{'files':files,'counts':admission['counts'],**sources});print(admission['counts']);print('shard SHA256',[(tag,SIG((BASE/('query_'+tag)/'release.lock.json').read_bytes())) for tag in qfiles]);print('material',SIG((HERE/'material.lock.json').read_bytes()))
if __name__=='__main__':main()
