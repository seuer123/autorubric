"""Validate local tar member-header proofs plus both grid counts; no external access."""
import json
from pathlib import Path
from probe import HERE,SIZE,MIB,TARGET,parse,windows,saved_header
from refine import grid

def merged_size(spans):
    n=0;end=0
    for lo,hi in sorted(spans):
        n+=max(0,hi-max(lo,end));end=max(end,hi)
    return n

def stats():
    first=json.loads((HERE/'ranges.json').read_bytes())['rows']
    more=json.loads((HERE/'refinement.json').read_bytes())['rows']
    assert [(r['start'],r['requested_bytes']) for r in first]==windows()
    offsets={o for o,_ in windows()}
    planned=[(r['start'],r['requested_bytes']) for r in first if not r['validated_range']]+[(o+(MIB//4 if o in offsets else 0),n) for o,n in grid()]
    assert [(r['start'],r['requested_bytes']) for r in more]==planned
    both=first+more;headers={}
    for r in both:
        if not r['validated_range']:continue
        lo,n=r['start'],r['requested_bytes'];assert r['http_status']==206 and r['content_range']==f'bytes {lo}-{lo+n-1}/{SIZE}' and r['received_bytes']==n
        for h in r['headers']:
            o=h['offset'];assert lo<=o and o+512<=lo+n
            raw=saved_header(o)
            assert parse(raw,o)==[h] and headers.get(o,h)==h
            headers[o]=h
    budget=sum(r['requested_bytes'] for r in both)
    assert budget<=23*MIB
    valid=[r for r in both if r['validated_range']]
    summary={'archive_bytes':SIZE,'attempts':len(both),'requested_upper_bound_bytes':budget,'received_bytes':sum(r['received_bytes'] for r in both),'valid_206_responses':len(valid),'unique_validated_bytes':merged_size([(r['start'],r['start']+r['requested_bytes']) for r in valid]),'headers_verified':len(headers),'task_groups':len({h['task'] for h in headers.values()}),'same_site_other_tasks':sorted({h['task'] for h in headers.values() if h['task'].startswith('Allrecipes--') and h['task']!='Allrecipes--0'}),'target_directory_headers':[h for h in headers.values() if h['task']=='Allrecipes--0'],'target_image_headers':[h for h in headers.values() if h['target']]}
    summary['unique_offset_coverage_pct']=100*summary['unique_validated_bytes']/SIZE
    summary['tasks_seen_by_offset']=[]
    for o,h in sorted(headers.items()):
        order=summary['tasks_seen_by_offset']
        if not order or order[-1]['task']!=h['task']:order.append({'first_sampled_header_offset':o,'task':h['task']})
    return summary
if __name__=='__main__':
    s=stats();p=HERE/'summary.json'
    if p.exists():assert json.loads(p.read_bytes())==s
    else:p.write_text(json.dumps(s,indent=2,sort_keys=True)+'\n')
    print({k:v for k,v in s.items() if k!='tasks_seen_by_offset'})
