"""Pure inert-text matching: complete ordinary KB body evidence versus titles/snippets/filenames."""
from collections import defaultdict
from pathlib import Path
import json,re,unicodedata
from source_scope import BASE,CMP,read,h

def normalize(text):
    return ' '.join(unicodedata.normalize('NFC',text).split())
def textual_views(text):
    views={text}
    # JSON strings may hold a nested stdout or an actual article. Decode data, never commands.
    def visit(value,depth):
        if depth>4:return
        if isinstance(value,str):
            views.add(value)
            if value.lstrip().startswith(('{','[')):
                try:visit(json.loads(value),depth+1)
                except ValueError:pass
        elif isinstance(value,dict):
            for key,val in value.items():
                if key in {'content','stdout','output','results','documents','result','data'}:visit(val,depth+1)
        elif isinstance(value,list):
            for val in value:visit(val,depth+1)
    visit(text,0)
    # Remove line prefixes only when every nonempty line is explicitly numbered. No text, punctuation, units, or numbers embedded in a line are removed.
    extra=set()
    for s in views:
        lines=s.splitlines();prefix=re.compile(r'^\s*\d+\t(.*)$')
        if len(lines)>1 and all(not l or prefix.match(l) for l in lines):
            extra.add('\n'.join(prefix.match(l)[1] if l else ''for l in lines))
    return {normalize(s)for s in (views|extra)if s.strip()}
def corpus():
    output={}
    for row in read(CMP/'corpus_manifest.json')['files']:
        if row['scope']!='routine_candidate':continue
        p=BASE/'corpus'/row['path'];raw=p.read_bytes();assert h(raw)==row['sha256']
        doc=json.loads(raw);output[doc['id']]={'id':doc['id'],'source_sha256':row['sha256'],'title':doc['title'],'content':doc['content'],
             'body':normalize(doc['content']),'body_sha256':h(normalize(doc['content']).encode()),'path':row['path']}
    return output
def match(text,locator,docs):
    if not isinstance(text,str):return {'full':[],'locator_only':[]}
    views=textual_views(text);known={docid for docid in docs if docid in text or docid in locator}
    bybody=defaultdict(list)
    for docid,doc in docs.items():bybody[doc['body']].append(docid)
    full=[]
    for body,choices in bybody.items():
        if not body or not any(body in v for v in views):continue
        anchored=known.intersection(choices)
        if len(anchored)==1:ident=next(iter(anchored));basis='full_body_and_visible_id'
        elif len(choices)==1:ident=choices[0];basis='unique_complete_body_in_pinned_routine_catalog'
        else:continue
        doc=docs[ident];full.append({'id':ident,'release_file_sha256':doc['source_sha256'],'body_sha256':doc['body_sha256'],'match':basis})
    return {'full':sorted(full,key=lambda d:d['id']),'locator_only':sorted(known-{r['id']for r in full})}
def tests():
    def docs(c):
        return {i:{'body':normalize(body),'body_sha256':h(normalize(body).encode()),'source_sha256':'synthetic'}for i,body in c.items()}
    d=docs({'doc_a':'Ordinary account rules.\nFee is 0 unless X.','doc_b':'Only an approved purchase is at no fee.'})
    assert match('Ordinary account rules.','doc_a',d)=={'full':[],'locator_only':['doc_a']}
    assert len(match('1\tOrdinary account rules.\n2\tFee is 0 unless X.','',d)['full'])==1
    assert not match('Ordinary account rules. Fee is 0.','doc_a',d)['full']
    assert not match('Ordinary account rules. Fee is 10 unless X.','doc_a',d)['full']
    same=docs({'doc_x':'First line and entire text.','doc_y':'First line and entire text.'})
    assert not match('First line and entire text.','',same)['full']
    assert match('First line and entire text.','doc_x',same)['full'][0]['id']=='doc_x'
    assert match(json.dumps({'content':d['doc_a']['body']}),'',d)['full'][0]['id']=='doc_a'
    print('PASS: full bodies/IDs versus snippets, exclusions, amounts, escaped data, and ambiguous shared bodies.')
if __name__=='__main__':tests()
