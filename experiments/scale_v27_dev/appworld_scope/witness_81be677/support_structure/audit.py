"""Read two documented native log members on each of three fixed Supports; never run their contents."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib,json,re,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent; ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from public_fields import constants,central,get,PRIOR,D
from explorer import field_offsets,space
TASK='81be677_3'
OPS=re.compile(rb'\bapis\.(amazon|api_docs|supervisor|admin)\.([a-z][a-z_]{1,60})\b')
HEAD=re.compile(rb'(?m)^### Environment Interaction (\d+)\s*$')
BLOCK=re.compile(rb'(?ms)^' + rb'```python\s*\n(.*?)^' + rb'```\s*\n\s*^' + rb'```\s*\n(.*?)^' + rb'```[ \t]*$')
# Expose field names only when a scalar-valued response record is visible, not just API documentation.
PAIR=re.compile(rb'''["']([A-Za-z_][A-Za-z0-9_]{0,55})["']\s*:\s*([^\s,}\]]+)''')
DATE=re.compile(rb'\b\d{4}-\d\d-\d\d\b')
KW=('deliver','arrival','order','product','purchase','ship','quantity','status','date','time','item')
STATIC={'amazon','orders','order','history','details','products','items','shipments','shipment','auth','token','login','task_completed','complete_task','customer','users','profile','account','api_docs','supervisor','admin','apis','apps','show','api','docs','search','descriptions','task','complete','verify','passwords','account_passwords','addresses','public','private'}
def clean_url(url):
    path=url.split('?',1)[0];parts=path.split('/');assert not parts[0];words=[]
    for s in parts[1:]:
        if s.isdigit():words.append(':id')
        elif s in STATIC or re.fullmatch(r'(?:show|search|list|complete)_[a-z_]{1,50}',s):words.append(s)
        else:words.append(':other')
    return '/'+('/'.join(words))
def probe(src,c):
    assert src['model'] in ('deepseekcoder','gpt4turbo','llama3')
    b=get(src['immutable_bundle_url'],5500000);assert D(b)==src['bundle_sha256']
    bundle={}; paths={}
    with central(b,c) as z:
        for nm in ('api_calls.jsonl','environment_io.md'):
            paths[nm],=[v.filename for v in z.infolist() if v.filename.endswith('/'+TASK+'/logs/'+nm)]
            bundle[nm]=z.read(paths[nm])
    calls=[];route_fields=set()
    for i,line in enumerate(bundle['api_calls.jsonl'].splitlines(),1):
        if not line.strip():continue
        fields,end=field_offsets(line,space(line,0));assert not line[end:].strip()
        route_fields.add(tuple(sorted(fields)))
        obj={k:json.loads(line[a:f]) for k,(a,f) in fields.items() if k in ('url','method')}
        assert isinstance(obj['url'],str)
        calls.append(dict(line=i,http_method=obj['method'].upper(),normalized_path=clean_url(obj['url'])))
    out=[];log=bundle['environment_io.md'];hs=list(HEAD.finditer(log));assert hs
    for i,head in enumerate(hs):
        stop=hs[i+1].start() if i+1<len(hs) else len(log)
        block=log[head.end():stop];m=BLOCK.search(block);assert m is not None,('block',src['model'],i+1)
        inp,obs=m.group(1),m.group(2); ops=sorted({a.decode()+'.'+f.decode() for a,f in OPS.findall(inp)})
        scalars={};value_types=Counter()
        for key,val in PAIR.findall(obs):
            k=key.decode().lower()
            if not any(s in k for s in KW):continue
            if val.startswith((b'{',b'[')):continue
            typ='date' if DATE.search(val.strip(b'"\'')) else ('numeric' if re.match(rb'[-+]?\d+(?:\.\d+)?(?:$|[\'"])',val.strip(b'"\'')) else 'other_scalar')
            scalars.setdefault(k,set()).add(typ);value_types[typ]+=1
        exc=sorted({x.decode() for x in re.findall(rb'\b[A-Z][A-Za-z]*(?:Error|Exception)\b',obs)})
        if obs.strip().lower() in (b'execution successful.',b'execution successful',b'no output.'):kind='generic_success_or_no_output'
        elif exc or b'Traceback (most recent call last)' in obs:kind='exception'
        elif not obs.strip():kind='empty'
        elif not ops:kind='setup_or_other_without_documented_operation'
        else:kind='other_nonempty'
        out.append(dict(block=int(head[1]),explicit_static_api_operations=ops,output_byte_length=len(obs.strip()),output_kind=kind,exception_types=exc,
                        contains_day_month_token=bool(re.search(rb'(?<!\d)\d{2}/\d{2}(?!\d)',obs)),
                        output_sha256=D(obs.strip()),has_literal_iso_date=bool(DATE.search(obs)),
                        structured_order_related_scalar_types={key:sorted(v) for key,v in sorted(scalars.items())}))
    return src['model'],dict(source_bundle_sha256=D(b),native_members=paths,member_sha256={k:D(v) for k,v in bundle.items()},
                             native_request_field_sets=sorted(map(list,route_fields)),requests=calls,io_blocks=out)
def run():
    p=HERE/'registration.lock.json';assert D(p.read_bytes())=='21c7486dc70c7a9c64beb932d60a3326f177b3e17f9c7a00cf301a39c9a40807'
    reg=json.loads(p.read_bytes());assert D((HERE.parent/'delivery.lock.json').read_bytes())==reg['witness_lock']
    all_src=json.loads((PRIOR/'appworld_metadata.json').read_bytes())['archives'];selected=[s for s in all_src if s['model'] in reg['models']];assert len(selected)==3
    c=constants()
    with ThreadPoolExecutor(max_workers=3) as ex:models=dict(ex.map(lambda s:probe(s,c),selected))
    dest=HERE/'checked_sources.json';raw=(json.dumps(models,indent=2)+'\n').encode()
    if dest.exists():assert dest.read_bytes()==raw
    else:dest.write_bytes(raw)
    for model,m in models.items():
        print(model,Counter((z['http_method'],z['normalized_path']) for z in m['requests']))
        for a in m['io_blocks']:print(a['block'],a['explicit_static_api_operations'],a['output_byte_length'],a['has_literal_iso_date'],a['structured_order_related_scalar_types'])
if __name__=='__main__':run()
