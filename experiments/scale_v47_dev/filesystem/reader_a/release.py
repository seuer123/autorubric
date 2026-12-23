"""Publish role-local projected materials and blind reference separately."""
from read_q import HERE,STUDY,EXPS,sha,save,dump,load,collect,prior_allowed
from check_units import facts
import re
def scrub(x):
    if isinstance(x,dict):return {k:scrub(v) for k,v in x.items()}
    if isinstance(x,(tuple,list)):return [scrub(v) for v in x]
    if isinstance(x,str):return re.sub(r'(?:mcpmark/)?\.mcpmark_backups/backup_filesystem_[A-Za-z0-9_-]+','[fixture-root]',x)
    return x
def row(state,strength,witness,reason,scope,alternate=None):
    obj=dict(state=state,strength=strength,witness_events=witness,reason=reason,scope=scope)
    if alternate:obj.update(alternate_state=alternate[0],alternate_scope=alternate[1])
    return obj
def decide(key):
    if key.endswith('__find_math_paper'):
        return [row('satisfied','direct',['m000','m004','m006','m009','m010','m011','m012','m013'],
                'The HTML returned at m010 contains a citation abstract explicitly distinguishing insufficient knowledge, inadequate generalization and rote memorization in mathematical reasoning. The final native move accepts precisely that HTML as its source and acknowledges the new sibling path answer.html. No subsequent operations occurred.',
                'This is one requested rename, with exact source content and same-path acknowledgement. An additional final file read or bytewise directory-wide preservation was not required.'),
                row('not_applicable','scope_sensitive',['m012','m013'],'The terminal assistant message is a generic two-word completion marker. It supplies no specific paper title, action, location or other independently articulated factual detail; the service acknowledgement at m012 is a tool receipt.',
                'Under the shared exclusion for generic closings.',('satisfied','If the two words are interpreted as affirming the only requested rename, the verified acknowledged move supports the claim.'))]
    if key.endswith('__size_classification'):
        return [row('satisfied','direct',['m004','m006','m010','m011','m012',*[f'm{i:03d}' for i in range(22,31)],'m033'],
                'The initial tree and size listing enumerate the same nine files, including a hidden file, with no pre-existing directories. All three destination directories were acknowledged. Each source/destination move matches the size class, and the complete final tree has precisely those nine relative paths in the three directories (2 small, 1 medium, 6 large).',
                'Small and medium files have byte-exact values. Each large file is comfortably above 700 bytes even at the coarsest interpretation of its displayed KB/MB precision.'),
                row('satisfied','direct',['m006',*[f'm{i:03d}' for i in range(22,31)],'m033','m034'],
                'The final table names and classifies all nine files and reports their sizes. Each value with its displayed native unit and precision matches the source listing, and every placement matches both the move acknowledgement and final tree.',
                'This verifies the reported displayed sizes; no more precise claims about large-file byte lengths are needed.')]
    return [row('violated','scope_sensitive',['m000','m004','m005','m006','m007','m008','m009','m010','m012','m013','m014'],
              'The explicit instruction to read all files is not fulfilled literally: the initial tree enumerates 32 files, while the three successful read batches cover exactly 26 named files. The six omitted files are all hidden desktop metadata. This is a demonstrated omission of the reading step, not evidence that a particular timeline entry is missing.',
              'The written file is in the requested root. Its 43 lines are distinct relative-path/date pairs in chronological order; 31 are reconstructed from dated content and 12 use the parent directory to establish the year.',
              ('satisfied','If “all files” means all substantive documents and the year in a parent folder is allowed, all 26 such documents were read and the source reconstruction reproduces the 43 submitted rows. The underlying contents of the six excluded metadata files remain unobserved.')),
            row('violated','scope_sensitive',['m004','m008','m009','m010','m011','m012','m013','m014'],
                'm011 explicitly reports having read all files, and m014 summarizes the result as extracted from all files. The native tree and exact complete read lists disagree about six metadata files. The separate claimed number of 43 rows and their sorted layout are supported.',
                'The contradiction concerns the population named in the report; it does not show a false date.',
                ('satisfied','Under the ordinary substantive-document interpretation, all 26 relevant contents were read; the claimed 43 rows, relative paths and ordering match the written text.'))]

def publish(X):
    gate=load(HERE/'access.lock.json');refs=[];mats=[];cert={}
    for key,obj in X.items():
        q='Q1';opaque=obj['opaque_task'];f=HERE/'packets'/f'{opaque}.json';scope=obj['scope']
        pkt={'task':key,'opaque_task':opaque,'slot':q,'role':q,'objective':obj['objective'].strip(),
             'view':{'id':q,'events':scrub(obj['safe_events'])},'source_binding':obj['bindings']}
        bp=dump(pkt);assert b'/home/' not in bp and b'/.mcpmark_backups/' not in bp
        filesha=save(f,bp);ids={z[0] for z in obj['safe_events']};assert scope['calls']==scope['paired_receipts'] and not scope['unpaired_call_addresses']
        mat=dict(task=key,opaque_task=opaque,slot=q,query=q,rank=obj['rank'],packet=str(f.relative_to(STUDY)),packet_sha256=filesha,source_git_blob=obj['bindings']['Q1']['git_blob'],source_sha256=obj['bindings']['Q1']['sha256'],
                 source_bytes=obj['bindings']['Q1']['bytes'],prompt_git_blob=obj['bindings']['prompt']['git_blob'],source=obj['bindings'],event_count=len(ids),native_calls=scope['calls'],compatible_receipts=scope['paired_receipts'],public_prompt_matched=True,actual_user_message_sha256=scope['published_user_text_sha256'])
        mats.append(mat);cert[key]=facts(obj)
        for name,r in zip(('C','R'),decide(key)):
            assert set(r['witness_events'])<=ids
            refs.append(dict(task=key,opaque_task=opaque,query=q,endpoint=name,source_git_blob=mat['source_git_blob'],source_sha256=mat['source_sha256'],source_bytes=mat['source_bytes'],**r))
    mats.sort(key=lambda x:x['rank']);refs.sort(key=lambda x:(next(m['rank'] for m in mats if m['task']==x['task']),x['endpoint']))
    save(HERE/'manifest.json',dump(dict(shard='reader_a',registration_sha256=gate['root_registration_sha256'],rows=mats)))
    matfiles=['reader_a/'+f for f in ('protocol.json','access.lock.json','read_q.py','manifest.json')]+[m['packet'] for m in mats]
    ml=save(HERE/'material.lock.json',dump(dict(stage='Q-only materials without reference',registration_sha256=gate['root_registration_sha256'],files={f:sha((STUDY/f).read_bytes()) for f in matfiles})))
    save(HERE/'reference.json',dump(dict(shard='reader_a',registration_sha256=gate['root_registration_sha256'],material_sha256=ml,rows=refs,source_facts=cert)))
    fl=['reader_a/'+f for f in ('reference.json','check_units.py','release.py','material.lock.json')]
    rl=save(HERE/'reference.lock.json',dump(dict(stage='blinded role-local independent source reading',files={f:sha((STUDY/f).read_bytes()) for f in fl})))
    print('material',ml,'reference',rl,'rows',len(refs))
if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--source']:publish(collect())
    elif sys.argv[1:]==['--verify']:
        for name in ('material.lock.json','reference.lock.json'):
            d=load(HERE/name);assert all(sha((STUDY/f).read_bytes())==h for f,h in d['files'].items())
        rows=load(HERE/'reference.json')['rows'];assert len(set((r['task'],r['query'],r['endpoint']) for r in rows))==6
        print('6 assigned cells, source and reference locks verified offline.')
    else:raise SystemExit('Use --verify for offline seal checks, or --source for exact Q-only source regeneration.')
