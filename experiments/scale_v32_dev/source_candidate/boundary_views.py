"""Inspect only the initial and terminal native page fields for this fixed four-role witness."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from urllib.request import urlopen,Request
from urllib.parse import unquote, urlsplit
import json,re
from register import HERE,D,write
from native_check import fields,field_offsets,space,can
from explorer import endvalue
SORT = re.compile(r'(?i)(ORDERBYDESC|ORDERBY)([a-z_][a-z0-9_]{0,45})')
SAFE={"name","sys_class_name","class","fulfillment_automation_level","fulfillment_level","automation_level","cat_item_class","cat_item"} 
def flags(tokens):
    return sorted({(a.upper(),b.lower() if b.lower() in SAFE else 'other_column') for a,b in tokens})
def markers(raw):
    return flags(SORT.findall(unquote(unquote(raw))))
class Probe(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.iframes=[];self.sem=Counter();self.struct=[];self.sorts=[]
    def handle_starttag(self,tag,attrs):
        fields=dict(attrs)
        if tag in {'iframe','table','thead','th','tr','tbody','select','option','input','button','a'}:
            self.struct.append((tag,fields.get('role')))
        if tag=='iframe' and fields.get('src'):
            url=unquote(unquote(fields['src']))
            self.iframes.append(D(urlsplit(url).path.encode()))
            self.sorts+=markers(url)
        if 'aria-sort' in fields:
            flag=(fields['aria-sort'] or '').lower()
            self.sem['aria_sort_active' if flag in ('ascending','descending') else 'aria_sort_other']+=1
        if tag in ('th','table','input') and any(key in fields for key in ('sort','sort_dir','data-sort','data-sort-by','data-sort-dir')):
            self.sem['table_sort_attribute']+=1

def getrange(url,a,c,size):
    err=None
    for i in range(3):
        try:
            with urlopen(Request(url+'?v32boundary='+str(a)+'-'+str(c),headers={'Range':f'bytes={a}-{c}','User-Agent':'registered-WorkArena-boundary-projection'}),timeout=30) as f:
                assert f.status==206 and f.headers.get('Content-Range')==f'bytes {a}-{c}/{size}'
                data=f.read(c-a+2)
            assert len(data)==c-a+1
            return data
        except (OSError,AssertionError) as e:err=e
    raise err

def a_step(raw, terminal):
    if not terminal:
        m=re.search(rb'"steps"\s*:\s*\[\s*(\{)',raw);assert m
        start=m.start(1)
    else:
        seq=list(re.finditer(rb'(?m)\{\s*"num"\s*:\s*30\s*,',raw))
        assert seq
        start=seq[-1].start()
    m,_=field_offsets(raw,start)
    obj=fields(raw,m,('axtree','dom','url','num'))
    assert obj['num']==(30 if terminal else 0)
    ax=obj['axtree']
    role_counts=Counter(re.findall(r'(?m)^\s*(?:\[\d+\]\s*)?(columnheader|table|gridcell|rowheader|row|heading|combobox|button|link)\b',ax))
    dom=obj.get('dom','')
    if not isinstance(dom,str):dom=''
    probe=Probe()
    if dom:probe.feed(dom)
    return {'step':obj['num'],'native_field_names':sorted(m),'native_dom_present':bool(dom),'dom_bytes':len(dom.encode()),
            'dom_structural_sha256':D(can(probe.struct)), 'dom_table_tag_count':sum(tag=='table' for tag,_ in probe.struct),
            'iframe_paths_sha256':probe.iframes,'iframe_order_parameters':sorted(set(probe.sorts)),
            'dom_explicit_sort_attributes':dict(probe.sem),'ax_role_counts':dict(role_counts),
            'ax_schema_sha256':D(can(sorted(role_counts.items()))),'ax_has_catalog_label':bool(re.search('catalog items',ax,re.I)),
            'dom_has_catalog_label':bool(re.search('catalog items',dom,re.I)),
            'visible_goal_column_labels_present':{k:bool(re.search(r'(?i)\b'+k+r'\b',ax)) for k in ('name','fulfillment automation level','class')},
            'page_url_order_parameters':markers(obj['url'])}

def one(pair):
    role,meta=pair;s=meta['bytes'];url=meta['static_url']; block=2*1024*1024
    with ThreadPoolExecutor(max_workers=2) as ex:
        a=ex.submit(getrange,url,0,block-1,s);b=ex.submit(getrange,url,s-block,s-1,s)
        start,finish=a.result(),b.result()
    return role,{'first_bytes':len(start),'last_bytes':len(finish),'prefix_sha256':D(start),'suffix_sha256':D(finish),
                 'first':a_step(start,False),'last':a_step(finish,True)}
def main():
    n=json.loads((HERE/'native.json').read_bytes()); pins=json.loads((HERE/'blobs.json').read_bytes())
    assert all(pins[k]['X-Linked-ETag'].strip('"')==v['raw_sha256'] for k,v in n['roles'].items())
    with ThreadPoolExecutor(max_workers=4) as ex:roles=dict(ex.map(one,n['roles'].items()))
    write('boundaries.json',{'roles':roles,'scope':'Fixed earlier task only; native initial and terminal page projection without scoring, expert values, personal names, free text actions, database dumps, or real site interaction.'})
    print([(k,v['first']['native_dom_present'],v['first']['native_field_names'],v['first']['dom_table_tag_count'],len(v['last']['iframe_order_parameters'])) for k,v in roles.items()])
if __name__=='__main__':main()
