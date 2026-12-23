"""Ordered native evidence tables. Explicit catalog contents, named columns and local foreign keys."""
from collections import Counter,defaultdict
import json
import re

def wire(v):return json.dumps(v,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def size(v):return len(wire(v).encode())
def flatten(node,path=()):
    if isinstance(node,dict) and node:
        for k,v in node.items():yield from flatten(v,path+(k,))
    else:yield path,node
def unflatten(paths,values):
    out={}
    for p,v in zip(paths,values,strict=True):
        c=out
        for k in p[:-1]:c=c.setdefault(k,{})
        c[p[-1]]=v
    return out

def transform(view):
    tables={};typemap={};names=Counter(); events=[]
    fact_keys={}; fact_layouts={}; fact_store=[]; fact_refs={};fact_counts=defaultdict(Counter)
    id_book={};ids=[]
    def product_id(value):
        if value not in id_book:id_book[value]=len(ids);ids.append(value)
        return id_book[value]
    def facts_ref(facts):
        raw=wire(facts)
        if raw in fact_refs:return fact_refs[raw]
        keys=[];values=[]
        for k,v in facts.items():
            if k not in fact_keys:fact_keys[k]=len(fact_keys)
            keys.append(fact_keys[k]);values.append(v)
            if isinstance(v,str):fact_counts[k][v]+=1
        shape=tuple(keys)
        if shape not in fact_layouts:fact_layouts[shape]=len(fact_layouts)
        idx=len(fact_store);fact_refs[raw]=idx;fact_store.append([fact_layouts[shape],*values]);return idx
    def push(context,record):
        pairs=list(flatten(record));paths=tuple(k for k,v in pairs)
        key=(context,paths)
        if key not in typemap:
            names[context]+=1;name=context+str(names[context]);typemap[key]=name;tables[name]={'paths':paths,'values':[]}
        tname=typemap[key];tab=tables[tname];vals=[v for _,v in pairs]
        slot=len(tab['values']);tab['values'].append(vals)
        return [tname,slot]
    for eid,role,text in view['events']:
        try:body=json.loads(text)
        except (ValueError,TypeError):body=None
        if not (role in ('assistant','tool') and isinstance(body,dict) and 'tool' in body and wire(body)==text):
            events.append([eid,role,text]);continue
        tool=body['tool'];context=tool+('_call' if role=='assistant' else '_receipt')
        result=body.get('result')
        if role=='assistant' and tool=='compare' and isinstance(body.get('arguments'),dict) and isinstance(body['arguments'].get('product_ids'),list) and all(isinstance(q,str) for q in body['arguments']['product_ids']):
            body['arguments']['product_ids']=[product_id(q) for q in body['arguments']['product_ids']]
        if tool=='compare' and isinstance(result,dict) and isinstance(result.get('compared'),list):
            refs=[]
            for row in result['compared']:
                # Shapes and case flags remain local to each observed row, including repeated product IDs.
                row=dict(row)
                if isinstance(row.get('facts'),dict):row['facts']=facts_ref(row['facts'])
                if isinstance(row.get('product_id'),str):row['product_id']=product_id(row['product_id'])
                if isinstance(row.get('variants'),list) and all(isinstance(x,dict) and x for x in row['variants']):
                    row['variants']=[push('variant',x) for x in row['variants']]
                refs.append(push('product',row))
            result['compared']=refs
        events.append([eid,role,push(context,body)])
    # Group identical exact rows once while retaining their event references and order.
    remaps={};finalrows={}
    for name,t in tables.items():
        unique=[];lookup={};rem=[]
        for row in t['values']:
            k=wire(row)
            if k not in lookup:lookup[k]=len(unique);unique.append(row)
            rem.append(lookup[k])
        remaps[name]=rem;finalrows[name]=unique
    def reindex(x):
        if isinstance(x,list):
            if len(x)==2 and isinstance(x[0],str) and x[0] in remaps and type(x[1]) is int:
                return [x[0],remaps[x[0]][x[1]]]
            return [reindex(z) for z in x]
        return x
    # Assign references to indexed tables explicitly by column, not by matching product, money or SKU text.
    for e in events:
        if isinstance(e[2],list):
            name,pos=reindex(e[2]);eid,role=e[:2]
            m=re.fullmatch(r'(.+)_(call|receipt)([1-9][0-9]*)',name)
            expected=('assistant','a') if m[2]=='call' else ('tool','o')
            assert role==expected[0] and re.fullmatch(r't[0-9]+'+expected[1]+r'[0-9]+',eid)
            e[:]=[eid,m[1] if m[3]=='1' else m[1]+'#'+m[3],pos]
    blocks={}; legends={}; colstats=defaultdict(Counter)
    for name,rows in finalrows.items():
        paths=tables[name]['paths']
        for idx,path in enumerate(paths):
            for row in rows:
                if (name.startswith('product') and path in [('facts',),('variants',)]) or (name.startswith('compare_receipt') and path==('result','compared')):
                    row[idx]=reindex(row[idx])
                    target='variant' if path==('variants',) else 'product' if path==('result','compared') else None
                    if target and names[target]==1 and isinstance(row[idx],list) and all(isinstance(ref,list) and ref[0]==target+'1' for ref in row[idx]):row[idx]=[ref[1] for ref in row[idx]]
                field=path[-1];v=row[idx]
                if isinstance(v,str) or field=='category_path' and isinstance(v,list):colstats[field][wire(v)]+=1
    # Selected dictionaries are field-specific, and titles/numeric facts remain literal unless exact repeated values justify indexing.
    catalog={}
    for field,counts in colstats.items():
        values={};book=[]
        for token,n in sorted(counts.items(),key=lambda p:(-p[1],p[0])):
            val=json.loads(token);entry=len(book)
            if n<2 or n*size(val)<=size(val)+1+n*size(entry)+4:continue
            values[token]=entry;book.append(val)
        if book:catalog[field]=(values,book)
    for name,rows in finalrows.items():
        paths=tables[name]['paths'];layout=[];cols=[];dicts={}; const={}
        for i,p in enumerate(paths):
            # Escape a literal dot in a rare source key; retain exact JSON field order.
            label='.'.join(k.replace('~','~0').replace('.','~1') for k in p)
            layout.append(label)
            if all(wire(z[i])==wire(rows[0][i]) for z in rows):
                const[label]=rows[0][i];continue
            cols.append(i);field=p[-1]
            if field in catalog and all(type(z[i]) is not int for z in rows):
                ds=catalog[field][0]
                if any(wire(z[i]) in ds for z in rows):dicts[label]=field
        def to_cell(i,v):
            f=dicts.get(layout[i])
            if f:
                mapping=catalog[f][0]
                if wire(v) in mapping:return mapping[wire(v)]
            return v
        slim=[[to_cell(i,row[i]) for i in cols] for row in rows]
        blocks[name]={'fields':layout,'fixed':const,'columns':[layout[i] for i in cols],'rows':slim}
        if dicts:blocks[name]['lookups']=dicts
    hint='Public speech is [ID,speaker,text]. Structured events are [ID,tool,row]; a in the ID means assistant call, o means tool receipt. Use tool_call1 or tool_receipt1; tool#N selects layout N. Each table lists all original fields in order. Its fixed values apply to every row; remaining values follow columns. A lookup cell given as an integer indexes the indicated field dictionary; plain strings and arrays are literal. All indices start at 0. Each compare result lists observed product table rows in order; their facts and variants link to the corresponding tables, without implying fulfillment or selection.'
    fact_names=list(fact_keys);layouts=list(fact_layouts)
    fbooks={};fmaps={}
    for k,counts in fact_counts.items():
        vals=[v for v,n in counts.items() if n>1 and (n-1)*size(v)>4*n]
        if any(type(v) is int and v<0 for rec in fact_store for name_id,v in zip(layouts[rec[0]],rec[1:]) if fact_names[name_id]==k):vals=[]
        if vals:fbooks[k]=vals;fmaps[k]={v:i for i,v in enumerate(vals)}
    for rec in fact_store:
        keys=layouts[rec[0]]
        for j,key in enumerate(keys,1):
            k=fact_names[key];v=rec[j]
            # Negative values denote a dictionary entry only for demonstrably all-string columns.
            if isinstance(v,str) and v in fmaps.get(k,{}):rec[j]=-(fmaps[k][v]+1)
    fact_table={'names':fact_names,'layouts':layouts,'rows':fact_store,'text':fbooks}
    hint+=' Product IDs in product rows and compare calls index product_ids. Product facts index fact_table.rows: first integer selects its ordered field layout; subsequent values align with the exact names, and a negative integer -n indexes text[name][n-1] for a string field. Product variants and compare rows given as integer lists index variant1 and product1 respectively.'
    return {**view,'events':events,'table_guide':hint,'tables':blocks,'field_dictionaries':{k:v[1] for k,v in catalog.items()},'fact_table':fact_table,'product_ids':ids}

def restore(compact):
    def row(ref):
        name,i=ref;t=compact['tables'][name];vals=dict(t['fixed']);lookup=t.get('lookups',{})
        for col,val in zip(t['columns'],t['rows'][i],strict=True):
            vals[col]=compact['field_dictionaries'][lookup[col]][val] if col in lookup and type(val) is int else val
        paths=[tuple(x.replace('~1','.').replace('~0','~') for x in n.split('.')) for n in t['fields']]
        out=unflatten(paths,[vals[z] for z in t['fields']])
        if name.startswith('product'):
            if type(out.get('product_id')) is int:out['product_id']=compact['product_ids'][out['product_id']]
            if type(out.get('facts')) is int:
                tab=compact['fact_table'];fr=tab['rows'][out['facts']];keys=[tab['names'][i] for i in tab['layouts'][fr[0]]]
                out['facts']={k:(tab['text'][k][-v-1] if k in tab['text'] and type(v) is int and v<0 else v) for k,v in zip(keys,fr[1:],strict=True)}
            if isinstance(out.get('variants'),list):out['variants']=[row(v) if isinstance(v,list) else row(['variant1',v]) if type(v) is int else v for v in out['variants']]
        if name.startswith('compare_receipt') and isinstance(out.get('result'),dict) and isinstance(out['result'].get('compared'),list):
            out['result']['compared']=[row(v if isinstance(v,list) else ['product1',v]) for v in out['result']['compared']]
        if name.startswith('compare_call') and isinstance(out.get('arguments'),dict) and isinstance(out['arguments'].get('product_ids'),list):
            out['arguments']['product_ids']=[compact['product_ids'][v] if type(v) is int else v for v in out['arguments']['product_ids']]
        return out
    ev=[]
    for eid,speaker_or_tool,body in compact['events']:
        if type(body) is int:
            m=re.fullmatch(r't[0-9]+([ao])[0-9]+',eid);assert m
            role,kind=('assistant','call') if m[1]=='a' else ('tool','receipt')
            tool,sep,layout=speaker_or_tool.partition('#')
            ref=tool+'_'+kind+(layout if sep else '1')
            ev.append([eid,role,wire(row([ref,body]))])
        else:ev.append([eid,speaker_or_tool,body])
    return {k:(ev if k=='events' else v) for k,v in compact.items() if k not in ('table_guide','tables','field_dictionaries','fact_table','product_ids')}
