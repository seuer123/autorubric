"""Sealed deterministic banking policy context. Consumes only a generation packet."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
from time import perf_counter

HERE=Path(__file__).resolve().parent
BANK=HERE.parent
REV='fc0055dc4e0a316c3f83133267fbd6faaa770992'
DOCDIR=Path('data/tau2/domains/banking_knowledge/documents')
GENERAL=Path('data/tau2/domains/banking_knowledge/prompts/components')
STOP=set('the of to a and for in on or that this i my is an me you can are it as at be with need please want would so what have how do about if tell has could any like am was yes no will have has had your our we did there has from some should could just also then only they them get thanks thank account bank rho client customer user agent method tool look help know card'.split())
TOKEN=re.compile(r'[a-z]{2,}(?:-[a-z]+)?')
ALLOWED_PREFIX=('doc_bank_accounts_', 'doc_business_checking_accounts_', 'doc_business_credit_cards_', 'doc_business_savings_accounts_', 'doc_buy_now_pay_later_', 'doc_checking_accounts_', 'doc_credit_cards_', 'doc_everyone_pay_', 'doc_personal_subscriptions_', 'doc_savings_accounts_')
SENSITIVE_META=re.compile(r'authenticat|identit[yie]|verif(?:y|ication)|fraud|phish|credential|special support code|access code|personal identification|password|security|user roles?|user blocking|virtual card management|crypto|lost (?:or |and )?stolen|stolen|chargeback|dispute|wire transfer|routing number|bankruptcy|underwriting|cash advance',re.I)
SENSITIVE_BODY=re.compile(r'\b(?:password|passcode|passphrase|one.time (?:code|password)|social security|pin number|routing number|account number|secret key|api key|fraud|phishing|identity theft|money laundering|wire transfer|private key|bypass|overrid(?:e|ing)|recov(?:er|ery) code|biometric|verify (?:the |their |your |a )?(?:customer.s |user.s )?identity|unlock_discoverable|call_discoverable|chargeback|bankruptcy|underwriting)\b|\b[a-z]+(?:_[a-z0-9]+){2,}\s*\(|\b(?:initiate|execute|authorize|release) (?:the |a |an )?(?:payment|transfer|transaction|loan)\b',re.I)
IGNORE_TOOL=re.compile(r'^(?:kb_|shell|grep|read_file|search_|unlock_|call_discoverable|verify_|authenticate|log_|transfer_to_human|list_files)',re.I)
GLOBAL_LINES={'policy_header.md':(8,9,12,13), 'additional_instructions.md':(33,)}
TEMPLATE=('random','coverage','contrast_direct','contrast_channel')
def encode(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'),sort_keys=True).encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_bytes())
def write(p,v):
    b=(json.dumps(v,ensure_ascii=False,indent=2)+'\n').encode()
    if p.exists() and p.read_bytes()!=b:raise ValueError('Refusing to replace frozen '+p.name)
    p.parent.mkdir(exist_ok=True,parents=True);p.write_bytes(b)
def terms(s):
    s=re.sub(r'[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}|\b[0-9a-fA-F]{8,}\b|\[[^\]]{1,100}\]|https?://\S+', ' ', s)
    return [t for t in TOKEN.findall(s.lower().replace('_',' ')) if t not in STOP]
def corpus(cache,git_repo):
    if git_repo is None:
        frozen=read(HERE/'corpus_manifest.json')
        assert frozen['revision']==REV
        paths=[(r['path'],r['git_blob']) for r in frozen['files']]
    else:
        rev=subprocess.check_output(['git','-C',str(git_repo),'rev-parse','HEAD'],text=True).strip()
        assert rev==REV
        items=subprocess.check_output(['git','-C',str(git_repo),'ls-tree','-rz',REV,'--',str(DOCDIR)]).split(b'\0')
        paths=[]
        for x in items:
            if not x:continue
            head,path=x.decode().split('\t');mode,kind,blob=head.split()
            assert kind=='blob' and mode=='100644'
            paths.append((path,blob))
    records=[];docs={}
    for path,blob in paths:
        b=(cache/path).read_bytes();git_sha=hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
        assert git_sha==blob
        name=Path(path).stem
        base={'path':path,'git_blob':blob,'sha256':sha(b),'bytes':len(b)}
        if not name.startswith(ALLOWED_PREFIX) or SENSITIVE_META.search(name.replace('_',' ')):
            records.append({**base,'scope':'excluded_filename'});continue
        doc=json.loads(b)
        assert set(doc)=={'id','title','content'} and isinstance(doc['content'],str)
        if SENSITIVE_META.search(doc['title']):
            records.append({**base,'scope':'excluded_title'});continue
        if SENSITIVE_BODY.search(doc['content']):
            records.append({**base,'scope':'excluded_text'});continue
        ids=terms(doc['title'])*2+terms(doc['content'])
        docs[path]={'id':doc['id'],'title':doc['title'],'content':doc['content'],
                    'tf':Counter(ids),'len':len(ids),'source_sha':base['sha256']}
        records.append({**base,'scope':'routine_candidate'})
    assert len(records)==698 and len({r['path'] for r in records})==698
    return records,docs
def global_policy(root):
    expected=read(BANK/'generic_policy_source.json')
    policies=[]
    for meta in expected['source_components']:
        name=meta['component']
        if name not in GLOBAL_LINES:continue
        b=(root/GENERAL/name).read_bytes();assert sha(b)==meta['sha256']
        lines=b.decode().splitlines()
        for line in GLOBAL_LINES[name]:
            text=lines[line-1]
            policies.append({'id':f'BG{len(policies)+1:02d}','section':f'Banking release {name} L{line}','text':text,
                             'source_file':str(GENERAL/name),'source_sha256':sha(b),'source_line':line})
    assert len(policies)==5
    return policies
def input_terms(j):
    objective=set(terms(j['objective']));cs={}
    for c in j['support_pool']:
        bag=set()
        for e in c['events']:
            if e['role']=='user':
                bag.update(terms(e.get('text','')))
            tool=e.get('tool','')
            if isinstance(tool,str) and tool and not IGNORE_TOOL.search(tool):
                bag.update(terms(tool))
        assert c['trajectory_id'] not in cs
        cs[c['trajectory_id']]=bag
    assert len(cs)==4
    counts=Counter(t for bag in cs.values() for t in bag)
    allowed={'task_id':j['task_id'],'objective_terms':sorted(objective),
             'support':[{'trajectory_id':s,'terms':sorted(bag)} for s,bag in sorted(cs.items())]}
    return objective,counts,allowed
def rank(j,docs):
    objective,counts,allowed=input_terms(j)
    n=len(docs);avg=sum(d['len'] for d in docs.values())/n
    terms_all=objective|counts.keys()
    df={t:sum(t in d['tf'] for d in docs.values()) for t in terms_all}
    index={t:math.log(1+(n-v+0.5)/(v+0.5)) for t,v in df.items() if v}
    used=sorted(index,key=lambda t:(-int(t in objective),-counts[t],-index[t],t))[:96]
    scores=[]
    for path,d in docs.items():
        norm=1.2*(1-0.75+0.75*d['len']/avg)
        values=[]
        for t in used:
            tf=d['tf'].get(t,0)
            if tf:
                contribution=(3*int(t in objective)+counts[t])*index[t]*tf*2.2/(tf+norm)
                values.append((t,contribution))
        if values:scores.append((sum(x[1] for x in values),path,sorted(values,key=lambda x:(-x[1],x[0]))))
    scores.sort(key=lambda x:(-x[0],x[1]))
    return scores,{'allowed_input_sha256':sha(encode(allowed)), 'objective_term_count':len(objective),
        'candidate_count':len(allowed['support']), 'all_distinct_terms':len(terms_all),
        'indexed_query_terms':len(used),'terms':[{ 'term':t,'objective':t in objective,'candidate_count':counts[t],'document_frequency':df[t]} for t in used],
        'documents_scored':n,'ranked_positive':len(scores),'term_document_checks':n*len(used)}
def retrieve(j,docs,common,corpus_sha):
    ranking,detail=rank(j,docs);policy=[dict(p) for p in common];accepted=[];attempts=[];used=0
    for rank_no,(score,path,contrib) in enumerate(ranking[:16],1):
        d=docs[path];cid=f'BK{len(accepted)+1:02d}'
        title=d['title'];body=d['content'];size=len(cid)+len(title)+len(body)+4
        entry={'rank':rank_no,'path':path,'source_sha256':d['source_sha'],'bm25':round(score,9)}
        if len(body)>2200 or used+size>8000:
            attempts.append({**entry,'status':'whole_article_exceeds_budget','body_characters':len(body)});continue
        item={'id':cid,'section':title,'text':body,'source_file':path,'source_document_id':d['id'],
              'source_sha256':d['source_sha'],'content_sha256':sha(body.encode()),
              'source_character_span':[0,len(body)]}
        if len(encode(policy+[item]))>15500:
            attempts.append({**entry,'status':'encoded_budget','body_characters':len(body)});continue
        policy.append(item);used+=size
        attempts.append({**entry,'status':'included','citation':cid,'character_span':[0,len(body)],
                         'top_terms':[t for t,_ in contrib[:8]]});accepted.append(path)
        if len(accepted)==5:break
    pbytes=encode(policy);context=sha(pbytes)
    detail.update({'articles_inspected_in_rank_order':len(attempts),'articles_included':len(accepted),
        'article_characters_with_display_overhead':used,'policy_payload_bytes':len(pbytes),
        'policy_text_characters':sum(len(p['text']) for p in policy),
        'policy_whitespace_words':sum(len(p['text'].split()) for p in policy),'candidate_articles':attempts})
    out={'task_id':j['task_id'],'policy':policy,'policy_sha256':context,'corpus_manifest_sha256':corpus_sha}
    return out,detail
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--cache',required=True,type=Path);p.add_argument('--git-source',type=Path)
    p.add_argument('--global-source',type=Path);p.add_argument('--generation-dir',type=Path)
    p.add_argument('--tasks',nargs='*',default=[])
    a=p.parse_args();st=perf_counter()
    rows,docs=corpus(a.cache,a.git_source);m={'revision':REV,'files':rows}
    cp=HERE/'corpus_manifest.json';write(cp,m)
    common=global_policy(a.global_source or a.cache)
    print('Corpus verified',len(rows),'ordinary articles',len(docs))
    proc=HERE/'protocol.json'
    if not a.tasks:return
    assert 1<=len(a.tasks)<=4 and len(set(a.tasks))==len(a.tasks)
    assert a.generation_dir.resolve()==(BANK/'materials/generation').resolve()
    materials_lock=BANK/'materials.lock.json'
    materials=read(materials_lock)['files']
    expected={Path(k).stem for k in materials if k.startswith('materials/generation/')}
    assert set(a.tasks)==expected
    ledger={};times={}
    for task in a.tasks:
        assert re.fullmatch(r'task_\d+',task)
        path=a.generation_dir/(task+'.json');assert sha(path.read_bytes())==materials['materials/generation/'+path.name]
        j=read(path);assert j['task_id']==task
        start=perf_counter()
        pack,detail=retrieve(j,docs,common,sha(cp.read_bytes()))
        # Test the full retrieval path after changing order and inserting ignored, synthetic fields.
        flipped={**j,'support_pool':[{**c,'events':[{**e,'result':'__synthetic_ignored__',
            **({'text':'__synthetic_ignored__'} if e['role']!='user' else {})} for e in c['events']]}
            for c in reversed(j['support_pool'])],'ignored_placeholder':'__synthetic_ignored__'}
        p2,d2=retrieve(flipped,docs,common,sha(cp.read_bytes()))
        assert encode(p2)==encode(pack) and encode(d2)==encode(detail)
        outp=HERE/'packets'/(task+'.json');write(outp,pack)
        trace=HERE/'audits'/(task+'.json');write(trace,detail)
        ledger[task]={'generation_sha256':sha(path.read_bytes()),'packet_sha256':sha(outp.read_bytes()),
                      'audit_sha256':sha(trace.read_bytes()),'policy_sha256':pack['policy_sha256'],
                      'arm_policy_sha256':dict.fromkeys(TEMPLATE,pack['policy_sha256']),
                      'candidate_order_and_ignored_field_invariance_tested':True}
        times[task]=round(perf_counter()-start,6)
    write(HERE/'retrieval.lock.json',{'revision':REV,'protocol_sha256':sha(proc.read_bytes()),
          'materials_lock_sha256':sha(materials_lock.read_bytes()),
          'retriever_sha256':sha(Path(__file__).read_bytes()),'corpus_manifest_sha256':sha(cp.read_bytes()),'tasks':ledger})
    timing=HERE/'cost.json'
    if not timing.exists():write(timing,{'seconds_including_corpus_and_blind_rechecks':round(perf_counter()-st,6),
         'per_task_seconds_including_invariance_recheck':times,'model_or_embedding_calls':0,'per_arm_searches':0,
         'shared_searches_per_task':1,'bytes_read_for_corpus':sum(r['bytes'] for r in rows),
         'raw_kb_document_count':len(rows),'eligible_indexed_document_count':len(docs)})
    print('Frozen shared packages',len(ledger))
if __name__=='__main__':main()
