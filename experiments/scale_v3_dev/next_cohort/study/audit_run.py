"""Offline post-lock structural and usage check; never loads an external reference."""
from collections import Counter,defaultdict
from pathlib import Path
import hashlib
import json
import sys

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[3]
def load(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,obj):
    data=(json.dumps(obj,indent=2,ensure_ascii=False)+'\n').encode()
    if p.exists():
        assert p.read_bytes()==data
    else:p.write_bytes(data)
def main():
    locks={}
    for suffix in ['design','generation','evaluation_inputs','predictions']:
        name=suffix+'.lock.json';lp=HERE/name
        assert all(sha(REPO/p)==v for p,v in load(lp)['files'].items());locks[name]=sha(lp)
    gi=load(HERE/'gen_index.json');si=load(HERE/'score_index.json');pred=load(HERE/'predictions.json')['rows']
    arms=['random','coverage','grounded_direct','grounded_ledger']
    assert len(gi)==18 and all(set(x)==set(arms) for x in gi.values()) and len(si)==144 and len(pred)==288
    assert len({(a['task'],a['query'],a['arm']) for a in si})==144
    assert len({(a['task'],a['query'],a['arm'],a['endpoint']) for a in pred})==288
    pos={(r['task'],r['query'],r['arm']):r for r in si}
    assert set(r['endpoint'] for r in pred)=={'C','R'} and all(r['source_event_ids']==[] and r['missing_reason'] or r['state'] in ('satisfied','violated','not_applicable','unknown') and set(r['source_event_ids'])<=set(pos[r['task'],r['query'],r['arm']]['event_lookup'].values()) for r in pred)
    totals={}
    for phase in ('gen','score'):
        jobs=[x.stem for x in (HERE/'preflight'/phase).glob('*.json')]
        tr=Counter();usage=Counter();size=[];failures=[];warnings=[];tool_records=[]
        for h in sorted(jobs):
            pre=load(HERE/'preflight'/phase/f'{h}.json');size.append(pre['prompt_utf8_bytes'])
            assert (pre['prompt_utf8_bytes']<=160000)==(pre['status']=='eligible')
            if pre['status']=='oversize':
                assert not (HERE/f'{phase}_outputs'/f'{h}.json').exists();tr['oversize']+=1;continue
            pack=load(HERE/f'{phase}_inputs'/f'{h}.json')
            assert hashlib.sha256(json.dumps(pack,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()==h
            prompt=pack['instruction']+'\n<protocol_data>\n'+json.dumps({k:v for k,v in pack.items() if k!='instruction'},ensure_ascii=False,separators=(',',':'))+'\n</protocol_data>'
            assert len(prompt.encode())==pre['prompt_utf8_bytes']
            files=sorted((HERE/'attempts'/phase/h).glob('*.json'));assert len(files)<=2
            for p in files:
                x=load(p);tr['attempts']+=1;tr[x['status']+'_attempts']+=1
                if x.get('usage'):usage.update(x['usage'])
                else:tr['missing_usage']+=1
                if x.get('transport_notes'):warnings.append({'job':h,'attempt':p.stem,'notes':len(x['transport_notes'])})
                if x.get('tool_events'):tool_records.append({'job':h,'attempt':p.stem,'tool_events':x['tool_events']})
                if x['status']!='ok':failures.append({'job':h,'attempt':p.stem,'error':x.get('error'),'known_token_usage':bool(x.get('usage'))})
            exists=(HERE/f'{phase}_outputs'/f'{h}.json').exists();tr['valid_receipts']+=int(exists)
            if exists:
                out=load(HERE/f'{phase}_outputs'/f'{h}.json');assert out['packet_sha256']==h and out['model_requested']=='gpt-6.2-astra' and out['tool_events']==[]
        orig=load(HERE/'costs.json')[phase]['physical_union'];assert dict(usage)==orig['observed_usage_sum'] and tr['attempts']==orig['counts']['attempts']
        totals[phase]={'physical_input_hashes':len(jobs),'prompt_bytes_range':[min(size),max(size)] if size else [],'counts':dict(tr),'observed_provider_usage':dict(usage),'failed_attempts':failures,'attempts_with_transport_notes':warnings,'attempts_with_prohibited_tool_events':tool_records}
    out={'cohort':'extended-eight-v1; only these 18 developmental task IDs, no six-task result pooled','locks':locks,'task_count':18,'logical_generation_positions':72,'logical_scoring_positions':144,'logical_endpoint_predictions':288,'missing_predictions':sum(x['state'] is None for x in pred),'phases':totals}
    write(HERE/'execution_audit.json',out)
    print('execution audit',sha(HERE/'execution_audit.json'),out['missing_predictions'],{p:t['counts'] for p,t in totals.items()})
if __name__=='__main__':main()
