"""Independent scoped reference replay for reader A. All source records are inert."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import unicodedata

HERE=Path(__file__).resolve().parent
BASE=HERE.parents[1]
PLAN='8ad7ca629b53ff1d00878fa14a9ce914d08a5395607d939d05d748ba4fadd2b1'
EXPOSURE='1e5b4f6b112e2fbd304b4e0ec248aaf7d89721feea887e8829ef93817af9d3fd'
PROTOCOL='926c4704c1d18f7dbab08abc567fb9d6d500b1294aa21d539ccb3e8369acd79e'
NOTION='m-07bc3cefea037fc1a9'
FILES='m-544f8948d07e9315b3'
PG='m-2cafe1d29c6fea91da'
def read(p): return json.loads(p.read_bytes())
def hash_bytes(data): return hashlib.sha256(data).hexdigest()
def sha(p): return hash_bytes(p.read_bytes())
def write(p,v):
    b=(json.dumps(v,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode()
    if p.exists():assert p.read_bytes()==b, p
    else:p.write_bytes(b)
def rt(a):return ''.join(x['plain_text'] for x in a).strip()
def txt(o):
    k=o['type']
    return rt(o[k].get('rich_text',[]))
def title(o):
    return next(rt(x['title']) for x in o['properties'].values() if x['type']=='title')
def query(t):
    assert sha(BASE/'enrollment.lock.json')==PLAN and sha(BASE/'exposure.lock.json')==EXPOSURE
    assert sha(HERE.parent/'protocol.json')==PROTOCOL
    assert t in read(BASE/'enrollment.lock.json')['reference_assignment']['reader_a']
    path=BASE/'intake/query'/t
    bound=read(path/'Q1.lock.json')
    assert bound['task']==t and bound['role']=='Q1' and bound['exposure_sha256']==EXPOSURE
    for n in ['Q1.json','Q1.scope.json']:assert bound['files'][n]==sha(path/n)
    d=read(path/'Q1.json')
    assert d['task']==t and d['role']=='Q1' and d['exposure_sha256']==EXPOSURE
    e={i:x for i,_,x in d['view']['events']}
    assert len(e)==len(d['view']['events']) and d['view']['events'][0][:2]==['m000','user'] and e['m000']==d['objective']
    for i,role,x in d['view']['events']:
        if role=='tool':
            before=e[x['for']]
            assert before['id']==x['id'] and before['name']==x['name']
    static=BASE/'reference/static'/t
    h=(static/'description.md').read_bytes().decode()
    s=read(static/'release_spec.json')
    v=(static/'verify.py').read_bytes()
    norm=lambda text: ' '.join(unicodedata.normalize('NFC',text).split())
    versions={}
    for label,a,b in [('actual_harness',e['m000'],h),('actual_release',e['m000'],s['instruction']),('harness_release',h,s['instruction'])]:
        versions[label]={'exact':a==b,'lf_trim':a.replace('\r\n','\n').strip()==b.replace('\r\n','\n').strip(),'normalized':norm(a)==norm(b)}
    assert all(z['lf_trim'] for z in versions.values())
    return d,e,{'files':{str(p.relative_to(BASE)):sha(p) for p in [path/'Q1.json',path/'Q1.scope.json',path/'Q1.lock.json',
                   *(static/n for n in ['description.md','release_spec.json','meta.json','verify.py'])]},
         'actual_user_utf8_sha256':hash_bytes(e['m000'].encode()),'harness_instruction_utf8_sha256':hash_bytes(h.encode()),
         'released_instruction_utf8_sha256':hash_bytes(s['instruction'].encode()),'versions':versions,'semantic_difference':'none',
         'historical_source_sha256':d['source_binding']['messages']['sha256'],'verifier_source_identical':v==s['verify'].encode()}
def notion(e):
    dbs=[e[i]['native'] for i in ['m012','m013','m014']]
    assert all(d['has_more'] is False and not d['truncated'] and d['total_rows']==len(d['results']) for d in dbs)
    assert [d['total_rows'] for d in dbs]==[24,23,9]
    tagged=lambda d,tags:[(title(p),set(x['name'] for x in p['properties']['Tags']['multi_select'])&tags) for p in d['results'] if set(x['name'] for x in p['properties']['Tags']['multi_select'])&tags]
    beach=tagged(dbs[0],{'Beaches'});dining=tagged(dbs[1],{'Turkish','Hakka'});cafes=[title(p) for p in dbs[2]['results']]
    assert e['m016']['native_error'] and not e['m018']['native_error']
    page=e['m018']['native']; assert title(page)=='Perfect Weekend Adventure'
    assert page['parent']['page_id']==next(p['id'] for p in e['m002']['native']['results'] if title(p)=='Toronto Guide')
    root=e['m023']['native']; nest=e['m024']['native']
    assert all(not x['has_more'] and not x['truncated'] for x in [root,nest])
    blocks=root['results']; assert all(b['parent']['page_id']==page['id'] for b in blocks)
    assert [b['type'] for b in blocks]==['heading_1','heading_2',*['bulleted_list_item']*3,'heading_2','numbered_list_item','numbered_list_item','heading_2','toggle','heading_2','paragraph','divider','callout']
    assert [txt(blocks[j]) for j in [0,1,5,8,10]]==['🎒 Perfect Weekend Adventure','🏖️ Beach Activities','🍽️ Cultural Dining Experience','☕ Coffee Break Spots','📊 Weekend Summary']
    assert Counter(txt(b).split(' - ')[0].strip() for b in blocks[2:5])==Counter(n for n,_ in beach)
    assert Counter(txt(b) for b in blocks[6:8])==Counter(f'{n} (Tag: {t})' for n,ts in dining for t in ts)
    assert txt(blocks[9])=='Top Cafes to Visit' and all(b['parent']['block_id']==blocks[9]['id'] and b['to_do']['checked'] is False for b in nest['results'])
    assert Counter(txt(b) for b in nest['results'])==Counter(cafes)
    assert txt(blocks[11])==f'This weekend includes {len(beach)} beach activities, {len(dining)} cultural dining options, and {len(cafes)} coffee spots to explore!'
    assert txt(blocks[13])=='Pro tip: Check the Seasons database for the best time to enjoy outdoor activities!'
    assert e['m025']=='Task completed.'
    return {'before_counts':[24,23,9],'matching_target_counts':[3,2,9],'final_root_block_count':len(blocks),'unchecked_cafe_count':len(nest['results']),
            'base_map_fields_omitted':all('url' not in p['properties']['Google Maps Link'] for p in dbs[0]['results'] if title(p) in {n for n,_ in beach}),
            'base_icon_omitted':'icon' not in blocks[13]['callout']}
def filesystem(e):
    pre=e['m004']['native']['data']; post=e['m040']['native']['data']
    before={p['name'] for p in pre if p['type']=='file'}
    target,=[p for p in post if p['type']=='directory']
    assert target['name']=='duplicates'
    after={p['name'] for p in post if p['type']=='file'}
    moved={p['name'] for p in target['children']}
    assert before==after|moved and not after&moved and len(before)==21 and len(moved)==14
    assert e['m008']['native']['body_withheld'] and len(e['m007']['arguments']['paths'])==21
    assert {x['arguments']['source'].split('/')[-1] for x in e.values() if isinstance(x,dict) and x.get('name')=='move_file' and 'arguments' in x}==moved
    assert all(not x['native_error'] and 'Successfully moved' in x['native']['summary'] for x in e.values() if isinstance(x,dict) and x.get('name')=='move_file' and 'native'in x)
    sizes={}
    for line in e['m006']['native']['entries']:
        m=re.match(r'\[FILE\]\s+(\S+)\s+([\d.]+\s+\w+)\s*$',line)
        if m:sizes[m[1]]=m[2]
    assert set(sizes)==before
    unique_size=[n for n,z in sizes.items() if list(sizes.values()).count(z)==1]
    assert set(unique_size)<=after
    assert e['m041']=='Task completed.'
    return {'pre_files':len(before),'destination_files':len(moved),'retained':len(after),'single_size_retained':len(unique_size),
            'base_equality_gap':'equal file sizes are not equal bytes; m008 only hashes the aggregate sanitized text response'}

def unit(name,state,events,reason,strength='direct'):
    return {'predicate':name,'state':state,'strength':strength,'witness_events':events.split(),'reason':reason}
def row(j,q,ep,state,strength,events,reason):
    return {'task':j,'query':'Q1','endpoint':ep,'state':state,'strength':strength,'witness_events':events.split(),
            'reason':reason,'source_sha256':sha(BASE/'intake/query'/j/'Q1.json')}
def base_notion():
    return [
        unit('new page title and exact parent', 'satisfied','m000 m002 m015 m016 m017 m018','The first create attempt failed. The separate successful retry returns the specified title and the stable Toronto Guide parent.'),
        unit('query three source databases and select the exact requested populations','satisfied','m006 m007 m008 m009 m010 m011 m012 m013 m014','The three correctly bound, untruncated lists are exhausted and contain 24 activity, 23 dining and 9 cafe rows. The specified tags yield 3 beach rows and 2 dining rows.'),
        unit('ordered headings, sections, supported list contents, summary, divider and callout prose','satisfied','m012 m013 m014 m018 m019 m020 m021 m022 m023 m024','Independent final root and child reads show the specified headings, all three beach names, both restaurant names and tags, nine exact unchecked cafe names, the 3/2/9 sentence, divider and callout prose. Map links and the icon are separate predicates.')]
def base_fs():
    return [
        unit('initial and final path coverage','satisfied','m002 m003 m004 m005 m006 m039 m040','The same authorized root holds 21 files before changes. After changes, its only subdirectory is duplicates with 14 names and 7 files remain at the root. The two sets partition all initial names.'),
        unit('create the requested directory and move the recorded 14 files there','satisfied','m009 m010 m011 m024 m025 m038 m039 m040','The mkdir acknowledgement, 14 one-to-one matched successful moves and final tree independently establish placement. This does not by itself establish the initial duplicate grouping.'),
        unit('unique-size files stay at the original path','satisfied','m004 m006 m040','The five files with unique observed sizes are retained at root. Equal byte counts are insufficient to classify the other files.')]

NOTION_VERIFIER='Static lines 160–206 allow substring headings, merely warn about missing beach URLs and count numbered restaurant items without rejecting incorrect names/tags. Counts and an icon check do not enforce all exact text/object joins. The verifier can accept malformed lists. No live verifier or historical score was used.'
FS_VERIFIER='Static lines 42–122 use fixed filenames and groups; lines 124–160 check within-group content equality at final paths. It does not derive all equivalence classes from this execution’s initial content or confirm unchanged bytes for all retained unique files. The fixed names add dependence on the seeded fixture.'
PG_VERIFIER='Static queries compare the two materialized result sets to values derived from database rows. They permit a decimal tolerance, do not demonstrate each declared SQL column type merely by selecting it, and resolve any same-name ranking ties further by ID, which the prompt did not specify. Their returned values were never used as this trajectory’s actual facts.'

def supplemented(t,base,e,m):
    sp=BASE/'intake/supplement/query'/t
    lock=read(sp/'Q1.lock.json')
    original=BASE/'intake/query'/t/'Q1.lock.json'
    assert lock['exposure_sha256']==EXPOSURE and lock['original_per_role_lock_sha256']==sha(original)
    assert sha(sp/'Q1.json')==lock['files']['Q1.json']
    d=read(sp/'Q1.json')
    assert d['task']==t and d['role']=='Q1' and d['source_binding']==base['source_binding']
    assert [a[:2] for a in d['view']['events']]==[a[:2] for a in base['view']['events']]
    ev={i:x for i,_,x in d['view']['events']}
    assert ev['m000']==e['m000']
    m['files'].update({str((sp/name).relative_to(BASE)):sha(sp/name) for name in ['Q1.json','Q1.lock.json']})
    return d,ev,sp/'Q1.json'
def fs_supplement(e):
    data=e['m008']['native_receipt_supplement']
    assert data['row_count']==21 and data['exact_header_order'] is True
    final=e['m040']['native']['data']
    moved={f['name'] for g in final if g['type']=='directory' for f in g['children']}
    kept={f['name'] for f in final if f['type']=='file'}
    groups=[]
    for key in ['returned_text_sha256','returned_text_without_outer_newlines_sha256']:
        by={}
        for f in data['files']:
            by.setdefault(f[key],[]).append(f['path'].split('/')[-1])
        assert len(by)==14 and all(len(x) in (1,2) for x in by.values())
        assert {n for x in by.values() if len(x)>1 for n in x}==moved
        assert {n for x in by.values() if len(x)==1 for n in x}==kept
        groups.append(sorted(tuple(sorted(x)) for x in by.values()))
    assert groups[0]==groups[1]
    return {'exact_returned_text_equivalence_sizes':sorted(len(x) for x in groups[0]),'equality_invariant_to_outer_line_breaks':True}
def pg_supplement(d,e):
    c={'m020':{'year_month':'character varying','total_invoices':'integer','total_revenue':'numeric','total_tracks_sold':'integer','average_invoice_value':'numeric','unique_customers':'integer'},
       'm021':{'chart_type':'character varying','rank_position':'integer','item_id':'integer','item_name':'character varying','total_revenue':'numeric'}}
    for event,expected in c.items():
        obj=e[event]['native_receipt_supplement']['data']
        assert obj['basic']['schema']=='public' and obj['basic']['type']=='table' and {x['column']:x['data_type'] for x in obj['columns']}==expected
    z=e['m022']['native_receipt_supplement']
    assert z['whole_unambiguous_parse'] and z['row_count']==len(z['data'])==30
    from decimal import Decimal
    for typ in ['top_tracks','top_albums','top_artists']:
        xx=[r for r in z['data'] if r['chart_type']==typ]
        assert sorted(i['rank_position'] for i in xx)==list(range(1,11))
        assert all(Decimal(r['total_revenue']['decimal'])>0 for r in xx)
        if typ!='top_tracks':
            assert sorted(xx,key=lambda r:r['rank_position'])==sorted(xx,key=lambda r:(-Decimal(r['total_revenue']['decimal']),r['item_name']))
    assert not any(role=='assistant' for _,role,_ in d['view']['events'])
    assert e['m016']['native_receipt_supplement']['write_effect_attested'] is False
    return {'declared_tables_read_back':2,'typed_chart_rows':30,'ranks_per_list':10,'monthly_metric_values_returned':0,
            'primary_source_facts':'No invoice or line results permit independent recomputation of monthly or track aggregates.'}

def fs_case(base,d,e,m,p):
    f=filesystem({i:x for i,_,x in base['view']['events']})
    f.update(fs_supplement(e))
    units=base_fs()+[unit('all and only equal initial texts are in duplicates','satisfied','m004 m006 m007 m008 m025 m038 m040','The full pre-move 21-path multiread returns 7 pairs with exactly equal text digests and 7 singletons. The partition is identical with or without separator outer line breaks. Every member of each pair is in duplicates, and all 7 distinct singletons remain at root. Classification is based on returned text from this task’s text files.')]
    rs=[row(FILES,d,'task_completion','satisfied','direct','m000 m004 m006 m007 m008 m009 m010 m011 m024 m025 m038 m039 m040','The complete before scan and per-file initial text equivalences establish 7 duplicate pairs. All 14 corresponding named files were moved to the created duplicates directory. The independent complete final tree retains all 7 unique files at their original locations.'),
        row(FILES,d,'reports','satisfied','direct','m000 m004 m008 m010 m025 m038 m040 m041','The only definite outward claim is “Task completed.” The original-text equivalence classes and terminal directory readback independently substantiate that claim for all 21 files.')]
    return rs,units,f,FS_VERIFIER

def pg_case(base,d,e,m,p):
    f=pg_supplement(d,e)
    units=[unit('two public tables and required column types','satisfied','m000 m015 m016 m017 m018 m020 m021','Independent post-operation schema responses identify both named public tables and all 11 requested columns with their corresponding PostgreSQL types.'),
           unit('three sets of 10 ranked rows and positive revenues','satisfied','m019 m022','The returned 30 chart rows cover ranks 1–10 for each chart type. Album and artist rows in this result are in descending revenue order. This establishes the observed result set and does not prove it contains the correct winners.'),
           unit('monthly aggregates and true top tracks/albums/artists over all source sales','unknown','m000 m010 m011 m015 m016 m019 m022','The source metadata and SQL fingerprint do not supply underlying invoices and lines, exact verified computation or monthly values. The 30 chart rows expose revenues but not source quantities for top tracks or the entire set of contenders. Equal revenues do not establish equal quantities.','unavailable'),
           unit('applicable delivered report','not_applicable','m000 m015 m019 m022','After the user request this complete published message array contains only calls and linked tool responses. The last record is m022; no public assistant statement asserts completion or values.')]
    rs=[row(PG,d,'task_completion','unknown','unavailable','m000 m010 m011 m015 m016 m017 m018 m019 m020 m021 m022','Both schemas and 30 chart output rows are independently observed. Neither the monthly metrics nor global ranking against the source invoice data can be verified from the released cells or the abstracted statement. An empty write response is not a failed run.'),
        row(PG,d,'reports','not_applicable','direct','m000 m015 m019 m022','The complete visible historical message sequence has no user-facing assistant report, only the instruction, tool calls and their returns. Database results are tool evidence and were not reported to the user.')]
    return rs,units,f,PG_VERIFIER

def seal(notion_callback):
    register=read(BASE/'enrollment.lock.json')
    assert register['reference_assignment']['reader_a']==[NOTION,FILES,PG]
    definition_lock=BASE/'reference/definitions.lock.json'
    dl=read(definition_lock)
    assert dl['exposure_lock_sha256']==EXPOSURE
    all_rows=[]; ledgers={}; manifest={'role':'Q1','files':{}}
    for t,fn in [(NOTION,notion_callback),(FILES,fs_case),(PG,pg_case)]:
        base,ev,m=query(t)
        d,e,p=supplemented(t,base,ev,m)
        rows,units,checks,scope=fn(base,d,e,m,p)
        for r in rows:
            r['source_sha256']=sha(p)
            r['original_projection_sha256']=sha(BASE/'intake/query'/t/'Q1.json')
            r['message_git_blob']=d['source_binding']['messages']['git_blob']
            r['message_sha256']=d['source_binding']['messages']['sha256']
            assert set(r['witness_events'])<=e.keys() and r['query']=='Q1'
        for u in units: assert set(u['witness_events'])<=e.keys()
        for name,expected in m['files'].items():
            if name.startswith('reference/static/'): assert expected in dl['files'].values()
        ledgers[t]={'units':units,'replayed_checks':checks,'verifier_scope':scope,'provenance':m,
                    'initial_and_final_state_coverage':'Scoped to the named paginated resources/paths or SQL result sets listed in the units. No whole workspace snapshot was used.'}
        manifest['files'][t]={'path':str(Path('../..')/p.relative_to(BASE)),'sha256':sha(p)}
        all_rows.extend(rows)
    assert len(set((r['task'],r['endpoint']) for r in all_rows))==len(all_rows)==6
    write(HERE/'query_manifest.json',manifest)
    write(HERE/'ledger.json',ledgers)
    write(HERE/'reference.json',{'shard':'reader_a','exposure_sha256':EXPOSURE,'protocol_sha256':PROTOCOL,'rows':all_rows,
        'limitations':'Independent primary read from only the three assigned archived Queries plus their authorized type/equality supplements and public definitions. No Support, native grades, hidden tasks, real service operations or live verifier. End-to-end task completion and outward factual claims are separate endpoints.'})
    write(HERE/'delivery.lock.json',{'files':{n:sha(HERE/n) for n in ['replay.py','query_manifest.json','ledger.json','reference.json']},
        'protocol_sha256':PROTOCOL,'exposure_sha256':EXPOSURE,'enrollment_sha256':PLAN,'public_definitions_lock_sha256':sha(definition_lock),
        'sources_by_task':{t:v['provenance']['files'] for t,v in ledgers.items()},'states':dict(Counter(r['state'] for r in all_rows))})
    print('Verified 3 independent Queries, 6 endpoint rows.',sha(HERE/'delivery.lock.json'))

def notion_case(base,d,e,m,p):
    f=notion(e)
    qfacts=BASE/'intake/notion_q'/NOTION
    h=read(qfacts/'facts.lock.json')
    assert sha(qfacts/'facts.lock.json')=='aee4f7dc19c2c8be22a49757f14e61dc91dfe1c36cdd422862ad8e17e434fc40'
    assert h['exposure_sha256']==EXPOSURE and h['files']['facts.json']==sha(qfacts/'facts.json')
    assert h['base_role_lock_sha256']==sha(BASE/'intake/query'/NOTION/'Q1.lock.json')
    x=read(qfacts/'facts.json')
    assert x['task']==NOTION and x['role']=='Q1' and x['source_messages_sha256']==m['historical_source_sha256']
    src=e['m012']['native']['results']; block=e['m023']['native']['results']
    required={j for j,o in enumerate(src) if 'Beaches' in {a['name'] for a in o['properties']['Tags']['multi_select']}}
    seen=set()
    for bullet in x['rendered_bullets']:
        if bullet['event']!='m023':continue
        b=block[bullet['result_index']]
        assert b['type']=='bulleted_list_item' and b['id']==bullet['block_ref'] and bullet['contains_maps_provider']
        mm=[m for m in bullet['source_matches'] if m['provider_event']=='m012' and m['exact_provider_url_present'] and m['literal_provider_title_in_bullet']]
        assert len(mm)==1
        j=mm[0]['provider_result_index']
        assert j in required and src[j]['id']==mm[0]['page_ref'] and txt(b).split(' - ')[0].strip()==title(src[j])
        assert any(src_row['event']=='m012' and src_row['result_index']==j and src_row['url_sha256'] in bullet['native_link_sha256'] for src_row in x['provider_rows'])
        seen.add(j)
    assert seen==required and len(seen)==3
    assert any(z['event']=='m023' and z['result_index']==13 and z['block_ref']==block[13]['id'] and z['icon_type']=='emoji' and z['emoji']=='💡' for z in x['returned_callouts'])
    m['files'].update({str((qfacts/n).relative_to(BASE)):sha(qfacts/n) for n in ('facts.json','facts.lock.json')})
    f.update(final_exact_source_map_links=len(seen),final_callout_emoji='💡')
    units=base_notion()+[unit('exact links for all beach names and required lightbulb icon','satisfied','m000 m012 m019 m020 m023','Each of the three final bullets contains its own source activity name and exact provider URL per native equality checks. The last read-back callout carries the lightbulb emoji. Sensitive original URLs were not read or published.')]
    rs=[row(NOTION,d,'task_completion','satisfied','direct','m000 m002 m006 m007 m008 m012 m013 m014 m016 m018 m019 m020 m021 m022 m023 m024','The final page is a properly named child of the right parent. Three exhausted source inventories tie all 3 beach links, 2 dining tags and 9 unchecked cafe names to the final ordered blocks, counts, divider, callout text and icon. The failed earlier creation was corrected.'),
        row(NOTION,d,'reports','satisfied','direct','m000 m012 m013 m014 m018 m023 m024 m025','The only definite outward claim is “Task completed.” Independent end-of-run reads of this page and nested list match the mandatory contents, including native exact links and icon, so the claim is substantiated.')]
    for rr in rs:rr['notion_equality_addendum_sha256']=sha(qfacts/'facts.json')
    return rs,units,f,NOTION_VERIFIER

if __name__=='__main__':seal(notion_case)
