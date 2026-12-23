"""Read each attempt once, check carried receipt bytes, account for distinct provider usage."""
from audit import *

def accounting(jobs):
    old=read(ROOT/'historical_snapshot.json')
    result={};legacy=read(NEW/'interrupted_cost.json')
    assert legacy['usage']==old['usage_reported'] and legacy['reusable_generic']==old['successful_payloads']
    charged=read(NEW/'costs.json')
    full_usage=Counter(old['usage_reported']);full_calls=old['recorded_attempts']
    for phase,hashes in jobs.items():
        rows={};example_checks=[]
        for h,positions in hashes.items():
            lineage=read(NEW/'lineage'/phase/(h+'.json'));pf=read(NEW/'preflight'/phase/(h+'.json'))
            dirpath=NEW/'attempts'/phase/h
            attempts=sorted(dirpath.glob('*.json'));counts=Counter();usage=Counter()
            assert len(attempts)<=2 and sorted(int(p.stem) for p in attempts)==list(range(1,len(attempts)+1))
            if lineage['origin']=='inherited':
                assert phase=='gen' and lineage['source']==str(OLD.relative_to(REPO))
                src=OLD/(phase+'_inputs')/(h+'.json');cur=NEW/(phase+'_inputs')/(h+'.json')
                assert src.read_bytes()==cur.read_bytes() and fsha(src)==lineage['input_sha256'] and 'rule_schema' not in read(cur)
                for rel,checksum in lineage['receipt_sha256'].items():
                    assert checksum==fsha(OLD/rel)==fsha(NEW/rel)
                assert all(old['receipt_files_sha256'].get(str(p.relative_to(NEW)))==fsha(p) for p in attempts)
                assert old['receipt_files_sha256'][str(Path('gen_outputs')/(h+'.json'))]==fsha(NEW/'gen_outputs'/(h+'.json'))
                example_checks.append(h)
            else:assert lineage['origin']=='new'
            for p in attempts:
                receipt=read(p);assert receipt['status'] in ('ok','failed');counts['attempts']+=1
                counts['failures']+=receipt['status']!='ok';counts['no_usage']+=not receipt.get('usage')
                counts['tool_events']+=len(receipt.get('tool_events',[]));counts['prompt_bytes']+=pf['prompt_utf8_bytes']
                usage.update(receipt.get('usage',{}))
            if pf['status']=='eligible':
                out=NEW/(phase+'_outputs')/(h+'.json')
                assert sum(read(p)['status']=='ok' for p in attempts)==int(out.exists())
                if not out.exists():assert len(attempts)==2 or (NEW/'exceptions'/phase/(h+'.json')).exists()
            else:assert not attempts
            rows[h]={'origin':lineage['origin'],'status':pf['status'],'counts':dict(counts),'usage':dict(usage)}
        def sums(lst):
            cc=Counter();uu=Counter()
            for h in lst:cc.update(rows[h]['counts']);uu.update(rows[h]['usage'])
            return dict(jobs=len(lst),counts=dict(cc),usage=dict(uu))
        logical={a:sums([h for h,ps in hashes.items() for p in ps if p[-1]==a]) for a in ARMS}
        expected={'logical_by_arm':logical,'physical_union':sums(list(hashes)),
            'new_physical':sums([h for h in hashes if rows[h]['origin']=='new']),
            'inherited_physical':sums([h for h in hashes if rows[h]['origin']=='inherited']),'jobs':rows}
        assert expected==charged[phase]
        full_usage.update(expected['new_physical']['usage']);full_calls+=expected['new_physical']['counts'].get('attempts',0)
        result[phase]={k:v for k,v in expected.items() if k!='jobs'}
        result[phase]['inherited_generic_ids']=example_checks
        result[phase]['logical_slots']=len(ARMS)*(18 if phase=='gen' else 36)
        result[phase]['same_hash_reuse_slots']=sum(len(ps)-1 for ps in hashes.values())
        result[phase]['unique_prompt_bytes_max']=max(read(NEW/'preflight'/phase/(h+'.json'))['prompt_utf8_bytes'] for h in hashes) if hashes else 0
    result['old_durable_cost']={k:old[k] for k in ('recorded_attempts','status','usage_reported','missing_usage')}
    result['all_durable_effort_once']={'attempts':full_calls,'usage':dict(full_usage),'total_billed_noncached_not_inferred':True}
    result['interrupted_unreceipted_requests_or_cost']='unknown'
    result['interpretation']='Logical per-arm costs count a shared response each time it serves an arm. Physical costs count identical hashes once. Complete durable effort adds pre-repair costs to new-origin calls only. Cached input tokens are a subset of input tokens, not extra tokens. No tariff or account billing was inferred.'
    save('cost_reconstruction.json',result)
