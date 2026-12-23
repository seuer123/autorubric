"""Check both role-separated releases and report observed scope, without adjudicating goals."""
import argparse
from collections import Counter
from pathlib import Path
import project as p
import receipt_adapter as ad

def main(seal):
    enrollment=p.STUDY/'enrollment.lock.json';exposure=p.STUDY/'exposure.lock.json'
    p.require(p.H(exposure.read_bytes())==ad.EXPOSURE and p.H(enrollment.read_bytes())==p.ENROLL_SHA,'design')
    planned=p.read(enrollment)['tasks']; totals=Counter(); cases=[]
    sources=[exposure,enrollment,p.HOME/'project.py',p.HOME/'receipt_adapter.py',p.HOME/'notion_q_facts.py',Path(__file__).resolve()]
    for r in planned:
        task=r['opaque_task'];roles={};first=[];objectives=[];original_users=[];run_blobs=[];histories=[];post=[];meta=[]
        for role in p.ROLE_NAMES:
            sub=Path('query' if role=='Q1' else 'support')/task
            base=p.HOME/sub;sup=p.HOME/'supplement'/sub
            old=base/(role+'.lock.json');added=sup/(role+'.lock.json')
            for folder,lockpath in [(base,old),(sup,added)]:
                lock=p.read(lockpath);sources.append(lockpath)
                for k,h in lock['files'].items():
                    item=(folder/k).resolve();p.require(item.is_relative_to(folder) and p.H(item.read_bytes())==h,'broken_role_release')
            ol=p.read(old);sl=p.read(added)
            p.require(ol['exposure_sha256']==sl['exposure_sha256']==ad.EXPOSURE and ol['source_binding']['messages']['git_blob']==r['roles'][role]['git_blob']
                      and sl['original_per_role_lock_sha256']==p.H(old.read_bytes()), 'wrong_role_source')
            totals['registered']+=1;totals[ol['status']]+=1
            if ol['status']!='ready':
                roles[role]={'status':ol['status']};continue
            packet=p.read(sup/(role+'.json'));scope=p.read(sup/(role+'.scope.json'))
            p.require(packet['task']==task and packet['role']==role,'crossed_role')
            ordered=packet['view']['events'];events={a:(b,c) for a,b,c in ordered}
            p.require(len(events)==len(ordered) and scope['paired_receipts']==scope['calls'] and not scope['unpaired_call_addresses'],'open_call')
            for rec in scope['operations']:
                sender,call=events[rec['call']];channel,receipt=events[rec['event']]
                p.require(sender=='call' and channel=='tool' and receipt['for']==rec['call'] and
                          call['id']==receipt['id'] and call['name']==receipt['name']==rec['name'],'link')
            pre=scope['pre_mutation_read_observations'];after=scope['post_all_known_mutations_read_observations']
            def observed(row):
                return not row['native_error'] and row['mcp_is_error'] is not True
            def signature(row):
                return p.fingerprint([row['name'],row['input_scope_sha256'],row.get('supplement_sha256',row['visible_result_sha256'])])
            first.append({signature(row) for row in pre if observed(row)})
            post.append(any(observed(row) for row in after))
            objectives.append(p.H(packet['objective'].encode()));original_users.append(scope['published_user_text_sha256'])
            run_blobs.append(ol['source_binding']['messages']['git_blob'])
            # Original native call IDs are transient; remove their pseudonyms from this sequence signature.
            histories.append(p.fingerprint([[e,role_,{k:v for k,v in data.items() if k!='id'} if role_ in ('call','tool') else data] for e,role_,data in ordered]))
            kinds=sl['facts_added_by_kind'];totals.update(kinds);totals['linked_receipts']+=scope['paired_receipts']
            totals['native_error_receipts']+=sum(x['native_error'] for x in scope['operations'])
            totals['transport_error_receipts']+=sum(x['mcp_is_error'] is True for x in scope['operations'])
            totals['unclassified_operations']+=scope['unknown_operation_classes']
            roles[role]={'status':ol['status'],'events':len(events),'native_pairs':scope['paired_receipts'],
                'public_objective_sha256':objectives[-1],'full_delivered_user_sha256':original_users[-1],
                'neutral_visible_sequence_sha256':histories[-1],'distinct_prewrite_observation_signatures':len(first[-1]),
                'postwrite_nonerror_reads':sum(observed(row) for row in after),'unclassified_operations':scope['unknown_operation_classes'],
                'source_raw_sha256':ol['source_binding']['messages']['sha256'],'source_bytes':ol['source_binding']['messages']['bytes'],
                'original_lock_sha256':p.H(old.read_bytes()),'supplement_lock_sha256':p.H(added.read_bytes()),'added_facts':kinds}
        item={'task':task,'domain':r['service'],'roles':roles,'distinct_source_role_blobs':len(set(run_blobs)),
              'distinct_sequence_digests_without_call_ids':len(set(histories)),
              'same_public_task_objective_in_four':len(objectives)==4 and len(set(objectives))==1,
              'same_entire_delivered_user_bytes_after_outer_whitespace':len(original_users)==4 and len(set(original_users))==1,
              'common_projected_prewrite_read_signature_count':len(set.intersection(*first)) if len(first)==4 else None,
              'all_roles_with_any_nonerror_read_after_known_writes':len(post)==4 and all(post)}
        if r['service']=='notion':
            q=p.HOME/'notion_q'/task/'facts.lock.json';n=p.read(q)
            p.require(n['exposure_sha256']==ad.EXPOSURE and n['base_role_lock_sha256']==roles['Q1']['original_lock_sha256'],'wrong_Q_only_supplement')
            for k,h in n['files'].items():p.require(p.H((q.parent/k).read_bytes())==h,'notion_slice')
            sources.append(q);item['q_only_notion_facts_lock_sha256']=p.H(q.read_bytes())
        cases.append(item)
    summary={'scope':'Six registered development tasks. Role linkage and limited observation scope only. No adjudication or published verifier read.',
        'role_counts':dict(totals),'tasks':cases,'additional_raw_files_initial':24,'description_objects':6,
        'protected_unopened_other_four_role_keys':119,'model_calls':0,'real_services_called':0,
        'source_read_scope':'Exact pinned 24 messages and 6 public descriptions. Some registered blobs were refetched for identical-blob supplemental decoding. No historic verifier, run outcome, or workspace replay.',
        'limitations':['Same normalized user objective and a returned object do not prove identical full initial state.',
        'Prewrite matches compare projected same-operation plus argument and returned-value signatures. They exclude explicit errors. Pagination, truncation, unclassified operations and differing argument representations limit comparability.',
        'A post-write read can address a different object. A provider acknowledgment or an observed read does not certify complete final state.',
        'The Notion supplemental person fields use task-local pseudonyms and map URLs use within-task hashes. FS multiple-read digests cover the returned text segments; SQL parses whitelisted printed literals without execution.']}
    file=p.HOME/'summary.json'
    if seal:p.put(file,summary)
    p.require(p.read(file)==summary,'summary_changed');sources.append(file)
    release={'files':{str(s.relative_to(p.REPO)):p.H(s.read_bytes()) for s in sorted(sources)},
             'role_locks_recursively_verify_all_payloads':True,'model_calls':0}
    d=p.HOME/'delivery.lock.json'
    if seal:p.put(d,release)
    p.require(p.read(d)==release,'delivery_changed')
    print('PASS', totals['ready'],'/',totals['registered'],totals['linked_receipts'],'native pairs',p.H(d.read_bytes()))

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--seal',action='store_true');main(a.parse_args().seal)
