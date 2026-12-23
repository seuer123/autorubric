"""Derived, Q-only Notion fields for assigned-set, link and callout-icon checks."""
import re
from urllib.parse import urlsplit
from pathlib import Path
import receipt_adapter as ad
import project as p

def obj(i):
    return p.alias(i.replace('-','').lower(),'obj') if isinstance(i,str) and i else None
def person(t,i):
    return 'person-'+p.H((t+'|assignee|'+i.replace('-','').lower()).encode())[:20]
def spans(desc,s):
    if not isinstance(s,str) or len(s)<3:return []
    return [[m.start(),m.end()] for m in re.finditer(re.escape(s),desc,re.I)]
def normname(s):return ' '.join(s.casefold().split())
def case_hash(t,s):return p.H((t+'|'+s).encode())
def texts(row):
    return [s.get('plain_text',s.get('text',{}).get('content','')) for s in row if isinstance(s,dict)]
def title(props):
    for a in props.values():
        if isinstance(a,dict) and isinstance(a.get('title'),list):return ''.join(texts(a['title']))
    return ''
def maps_url(s):
    if not isinstance(s,str):return False
    net=urlsplit(s).hostname or ''
    return net in ('maps.app.goo.gl','goo.gl','maps.google.ca','maps.google.com') or (
        (net=='google.com' or net.endswith('.google.com') or net=='google.ca' or net.endswith('.google.ca')) and
        urlsplit(s).path.startswith('/maps'))
def safe_props(o):
    z=p.parse_text(o) if isinstance(o,str) else o
    return z if isinstance(z,dict) else {}
def assignment(t,props):
    value=safe_props(props).get('Assigned',{})
    people=value.get('people') if isinstance(value,dict) else None
    if not isinstance(people,list):return None
    if not all(isinstance(x,dict) and isinstance(x.get('id'),str) for x in people):return None
    return sorted({person(t,x['id']) for x in people})
def item_rows(data):
    if not isinstance(data,dict):return []
    return [(i,x) for i,x in enumerate(data['results']) if isinstance(x,dict)] if isinstance(data.get('results'),list) else [(None,data)]
def run(meta):
    t=meta['opaque_task'];name=meta['key'];r,_,track=p.bind(p.STUDY/'exposure.lock.json',ad.EXPOSURE,t,'Q1');where=p.HOME/'query'/t
    base=p.read(where/'Q1.json');desc=base['objective'];raw=p.fetch(track)
    p.require(p.H(raw)==base['source_binding']['messages']['sha256'],'role_digest')
    sets=[];people={};places=[];bullets=[];icons=[];queries=[]
    for ev,call,op,args,data in ad.narrow_raw(raw):
        queries.append([call,ev,op])
        if name.endswith('__swap_tasks') and op=='API-patch-page':
            target=obj(args.get('page_id'));v=assignment(t,args.get('properties',{}))
            if v is not None:sets.append({'event':call,'paired_receipt':ev,'stage':'proposed_write','page_ref':target,'person_set':v})
        for ordinal,row in item_rows(data):
            rowtype=row.get('object'); oid=obj(row.get('id'));props=safe_props(row.get('properties',{}));label=title(props)
            if name.endswith('__swap_tasks'):
                if rowtype=='user' and isinstance(row.get('id'),str):
                    marker=spans(desc,row.get('name'))
                    if marker:people[person(t,row['id'])]=marker
                v=assignment(t,props)
                if rowtype=='page' and oid and v is not None:
                    sets.append({'event':ev,'call':call,'result_index':ordinal,'stage':'returned_page','page_ref':oid,
                                 'task_title_sha256':case_hash(t,normname(label)) if label else None,
                                 'public_task_title_spans':spans(desc,label),'person_set':v})
            else:
                url=props.get('Google Maps Link',{}).get('url')
                if rowtype=='page' and isinstance(url,str) and label:
                    places.append({'event':ev,'result_index':ordinal,'page_ref':oid,'literal':label,
                                   'title_sha256':case_hash(t,normname(label)),'url_sha256':case_hash(t,url),
                                   'is_maps_provider':maps_url(url)})
                if rowtype=='block' and row.get('type') in ('bulleted_list_item','callout'):
                    typ=row['type'];body=row.get(typ,{})
                    if typ=='callout':
                        icon=body.get('icon') or {};emoji=icon.get('emoji')
                        icons.append({'event':ev,'result_index':ordinal,'block_ref':oid,'icon_type':icon.get('type'),
                            'emoji':emoji if isinstance(emoji,str) and 0<len(emoji)<=12 and any(ord(x)>127 for x in emoji) else None})
                    else:
                        rich=body.get('rich_text',[]);plain=''.join(texts(rich));links=set()
                        for fragment in rich:
                            txt=fragment.get('text') or {}; bridge=txt.get('link') or {}
                            for val in (fragment.get('href'),bridge.get('url')):
                                if isinstance(val,str):links.add(val)
                        for val in re.findall(r'https?://[^\s<>()\]]+',plain):
                            links.add(val.rstrip('.,;'))
                        bullets.append({'event':ev,'result_index':ordinal,'block_ref':oid,'literal':plain,
                            'native_link_sha256':sorted(case_hash(t,z) for z in links),'contains_maps_provider':any(maps_url(z) for z in links)})
    result={'task':t,'role':'Q1','source_messages_sha256':p.H(raw),'events_considered':queries}
    if name.endswith('__swap_tasks'):
        # A record of matched values is possible without inferring an unobserved final workspace.
        result.update(assigned_events=sets, public_objective_named_person_spans=people,
                      scope='Only task-local pseudonyms of Assigned members are retained. An empty array is an observed empty set. Missing/non-list fields add no evidence. Returned pages are observed at their own native event.')
    else:
        matches=[]
        for b in bullets:
            candidates=[x for x in places if normname(x['literal']) in normname(b['literal']) or x['url_sha256'] in b['native_link_sha256']]
            matches.append({**{k:v for k,v in b.items() if k!='literal'},
                'source_matches':[{'provider_event':x['event'],'provider_result_index':x['result_index'],'page_ref':x['page_ref'],
                      'literal_provider_title_in_bullet':normname(x['literal']) in normname(b['literal']),
                      'exact_provider_url_present':x['url_sha256'] in b['native_link_sha256']} for x in candidates]})
        result.update(provider_rows=[{k:v for k,v in x.items() if k!='literal'} for x in places],rendered_bullets=matches,
              returned_callouts=icons,scope='Hashes compare exact native URL strings within this task. Receipt rows alone are used for rendered artifacts. Inferences about the complete final workspace are excluded.')
    d=p.HOME/'notion_q'/t;digest=p.put(d/'facts.json',result)
    return [t,p.put(d/'facts.lock.json',{'files':{'facts.json':digest},'exposure_sha256':ad.EXPOSURE,
              'base_role_lock_sha256':p.H((where/'Q1.lock.json').read_bytes()),'script_sha256':p.H(Path(__file__).read_bytes()),
              'adapter_sha256':p.H(Path(ad.__file__).read_bytes()),'restricted_to':'two registered Q1 Notion trajectories only',
              'raw_names_ids_urls_in_derived_facts':False})]
if __name__=='__main__':
    from concurrent.futures import ThreadPoolExecutor
    rows=[x for x in p.read(p.STUDY/'enrollment.lock.json')['tasks'] if x['service']=='notion']
    assert len(rows)==2
    with ThreadPoolExecutor(max_workers=2) as pool:
        for x in pool.map(run,rows):print(*x,flush=True)
