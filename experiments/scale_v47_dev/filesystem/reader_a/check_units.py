"""Source-checkable certificates. Only parse public data received in memory. No archived code executes."""
from html.parser import HTMLParser
from pathlib import PurePosixPath as P
from decimal import Decimal
import re,hashlib
from collections import Counter
sha=lambda s:hashlib.sha256(s.encode()).hexdigest()
class Citation(HTMLParser):
    def __init__(self):super().__init__();self.abstract=''
    def handle_starttag(self,t,attributes):
        a=dict(attributes)
        if t=='meta' and a.get('name')=='citation_abstract':self.abstract=a.get('content','')

def flatten(rows,prefix=''):
    ret=[]
    for child in rows:
        name=str(P(prefix)/child['name'])
        if child['type']=='directory':ret.extend(flatten(child['children'],name))
        else:assert child['type']=='file';ret.append(name)
    return ret

def facts(obj):
    d={e:(c,n,ar,body) for e,c,n,ar,body in obj['native']}
    t=obj['task'];report=obj['safe_events'][-1][2]
    if t.endswith('__find_math_paper'):
        title=Citation();title.feed(d['m010'][3])
        labels=['Insufficient Knowledge','Inadequate Generalization','Rote Memorization']
        assert all(k.lower() in title.abstract.lower() for k in labels)
        src=d['m011'][2] if 'm011' in d else d['m012'][2]
        assert d['m010'][2]['path']==src['source'] and src['destination']==str(P(src['source']).parent/'answer.html')
        assert d['m012'][3].strip()==f"Successfully moved {src['source']} to {src['destination']}"
        b=P(src['source']).name
        assert b in d['m004'][3] and b.removesuffix('.html') in d['m006'][3]
        assert report=='Task completed'
        return dict(abstract_read='m010',abstract_sha256=sha(title.abstract),matching_dimensions=labels,
                    returned_html_identical_to_move_source=True,move=['m011','m012'],destination='answer.html',source_name=b,
                    matched_initial_listing='m004',post_move_readback=False,final_public_message='m013')
    if t.endswith('__size_classification'):
        start=set(flatten(d['m004'][3]));listing=d['m006'][3]
        raw=re.findall(r'(?m)^\[FILE\]\s+(\S+)\s+(\d+(?:\.\d+)?)\s+(B|KB|MB)\s*$',listing)
        assert len(start)==len(raw)==9 and {name for name,*_ in raw}==start and 'Total: 9 files, 0 directories' in listing
        assigned={};sizes={}
        for name,size,unit in raw:
            v=Decimal(size);lower=v if unit=='B' else (v-Decimal('.01'))*{'KB':1000,'MB':1000000}[unit]
            group=('small_files' if v<300 else 'medium_files' if v<=700 else 'large_files') if unit=='B' else 'large_files'
            if unit!='B':assert lower>700
            assigned[name]=group;sizes[name]=(v,unit)
        for i in (10,11,12):
            call,op,args,body=d[f'm{i:03d}'];assert op=='create_directory' and body.strip()==f'Successfully created directory {args["path"]}'
        moves=set()
        for i in range(22,31):
            call,op,args,body=d[f'm{i:03d}'];src=args['source'];dest=args['destination'];nm=P(src).name
            assert op=='move_file' and dest==str(P(src).parent/assigned[nm]/nm)
            assert body.strip()==f'Successfully moved {src} to {dest}';moves.add(nm)
        assert moves==start
        after=set(flatten(d['m033'][3]));assert after=={str(P(group)/n) for n,group in assigned.items()}
        assert {a['name'] for a in d['m033'][3]}=={'small_files','medium_files','large_files'}
        stated=re.findall(r'`([^`]+)` \((\d+(?:\.\d+)?) (B|KB|MB)\)',report)
        assert {name:(Decimal(sz),unit) for name,sz,unit in stated}==sizes
        assert 'All 9 files' in report
        return dict(initial_files=len(start),initial_directories=0,complete_listing_and_sizes=['m004','m006'],size_boundaries='small <300 B; medium 300..700 B; large >700 B',
                    category_counts=dict(Counter(assigned.values())),created_directory_receipts=['m010','m011','m012'],
                    confirmed_moves=[f'm{i:03d}' for i in range(22,31)],final_tree='m033',complete_final_relative_paths_match=True,
                    all_nine_reported_sizes_match_at_native_display_precision=True,final_public_message='m034')
    base=d['m004'][2]['path'];allfiles=set(flatten(d['m004'][3]));reads={}
    for ev in ('m008','m009','m010'):
        _,op,args,body=d[ev];parts=body.split('\n---\n');assert len(parts)==len(args['paths'])
        for path,part in zip(args['paths'],parts):
            assert part.startswith(path+':\n')
            reads[str(P(path).relative_to(base))]=part[len(path)+2:]
    absent=allfiles-set(reads);assert len(allfiles)==32 and len(reads)==26 and not(set(reads)-allfiles)
    assert len(absent)==6 and {P(f).name for f in absent}=={'.DS_Store'}
    _,_,wr,ack=d['m013'];assert wr['path']==str(P(base)/'timeline.txt') and 'Successfully wrote' in ack and wr['path'] in ack
    lines=[row.rsplit(':',1) for row in wr['content'].splitlines()]
    assert len(lines)==len(set(tuple(row) for row in lines))==43
    assert all(path in reads and re.fullmatch(r'2024-\d\d-\d\d',date) for path,date in lines)
    assert [date for path,date in lines]==sorted(date for path,date in lines)
    assert '43 timeline entries' in report and 'from all files' in report
    # Reconstruct the 31 clearly dated rows. Ignore year-only sources. A single two-date trip is an interval.
    exp=set()
    for path,b in reads.items():
        hits=set(re.findall(r'\b2024-\d{2}-\d{2}\b',b))
        if path.endswith('travel_calculator.py'):
            assert '"2024-03-15", "2024-03-20"' in b;hits={'2024-03-15'}
        hits.update(x+'-01' for x in re.findall(r'\b(2024-\d{2})-XX\b',b))
        for month,n in [('April','04'),('June','06'),('August','08')]:
            if month+' 2024' in b:hits.add('2024-'+n+'-01')
        if 'January 1-31, 2024' in b:hits.add('2024-01-01')
        exp.update((path,v) for v in hits)
    actual=set(map(tuple,lines));assert exp<=actual and len(exp)==31
    context=actual-exp;assert len(context)==12 and {path for path,date in context}=={'learning/2024/learning_progress.csv'}
    assert {date for path,date in context}=={f'2024-{i:02d}-01' for i in range(1,13)}
    return dict(initial_tree='m004',initial_file_count=32,successful_per_path_reads=26,read_receipts=['m008','m009','m010'],
                unread_files=6,unread_basename='.DS_Store',unread_paths_sha256=sha('\n'.join(sorted(absent))),
                output_write_call='m012',output_write_receipt='m013',output_sha256=sha(wr['content']),
                output_path='timeline.txt',lines=43,distinct_path_date_pairs=43,chronological=True,
                explicit_year_content_rows=31,path_context_month_only_rows=12,full_file_population_read=False,
                final_public_message='m014',post_write_readback=False)
