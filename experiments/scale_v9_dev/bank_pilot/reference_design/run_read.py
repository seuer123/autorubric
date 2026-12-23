"""Reference reader execution. No method outputs are opened."""
from collections import Counter
from itertools import combinations
from pathlib import Path
import argparse,sys,hashlib,json,re
import bank_intake as bi
from gate import HERE,OUT,PILOT,EXP,REPO,read,dump,sha,h,corpus,CAP

LIB=EXP/'formal_v1/tool/reference'
sys.path[:0]=[str(LIB),str(EXP/'scale_v1')]
import read_formal as old
import development_rehearsal as worker
old.OUT=OUT;worker.OUTPUT=OUT
PROMPT=(HERE/'reader_prompt.txt').read_text().strip();worker.INSTRUCTIONS=PROMPT
old.validate=bi.validate;worker.validate=bi.validate
old.NOTES={'first':'Independently inventory each real operation and customer-facing report. Check the dated business and authority evidence.',
           'second':'Independently check the full conversation, looking for both positive evidence and contrary evidence for each statement.',
           'third':'Act as a fresh source reader, using the same authority grades and complete public events without any previous judgment.'}
def seal(path,paths):
    dump(path,{'stage':path.stem,'files':{str(p.relative_to(REPO)):sha(p)for p in sorted(set(paths))}})
def check(path):
    for p,d in read(path)['files'].items():assert sha(REPO/p)==d,p
def prepare():
    gate=read(HERE/'admission.json');assert gate['admission']=='run-two-source-reads'
    hist={r['query']:r for r in read(HERE/'historical_article_matches.json')['rows']}
    mat=PILOT/'materials.lock.json';assert sha(mat)==gate['source_materials']
    docs=corpus();rows=[];budget=[];paths=[];files=[HERE/'protocol.json',HERE/'design.lock.json',mat,PILOT/'role_index.json',PILOT/'source_roles.json',HERE/'historical_article_matches.json',HERE/'admission.json',HERE/'source_scope.py',HERE/'bank_intake.py',HERE/'match_documents.py',HERE/'gate.py',HERE/'reader_prompt.txt',HERE/'reader_context_protocol.json',Path(__file__).resolve(),
            LIB/'read_formal.py',LIB/'development_rehearsal.py',LIB/'intake.py',EXP/'scale_v1/study_io.py']
    for r in gate['rows']:
        q=r['query'];p=PILOT/r['path'];src=read(p);assert sha(p)==r['projection_sha256']
        origins=hist[q]['known_historical_first_event'];seen=set();policy=[]
        for x in src['policy']:
            ident=x.get('source_doc_id');auth='release_proxy';witness=None
            if ident and ident in origins:
                assert x['text']==docs[ident]['content'];auth='historical_complete';witness=origins[ident];seen.add(ident)
            policy.append({'id':x['id'],'section':x['section'],'text':x['text'],'authority':auth,'first_witness':witness})
        used=0;skipped=[];outside_context=[]
        targeted=set();common={x['source_doc_id']for x in src['policy']if x.get('source_doc_id')}
        def family(s):return s.rsplit('_',1)[0]
        families={family(s)for s in common}
        for e in src['query']['events']:
            for call in e.get('calls',[]):
                explicit=call['arguments'].get('ordinary_document_ids',[])if isinstance(call.get('arguments'),dict)else []
                if len(explicit)<=5:targeted.update(explicit)
        def score(item):
            ident,eid=item;return (ident not in targeted,family(ident)not in families,eid,ident)
        for i,(ident,eid) in enumerate(sorted(origins.items(),key=score),1):
            if ident in seen:continue
            if ident not in targeted and family(ident) not in families:
                outside_context.append(ident);continue
            d=docs[ident];cost=len(d['content'].encode())
            if used+cost>CAP:skipped.append(ident);continue
            policy.append({'id':f'H{i:03}','section':d['title'],'text':d['content'],'authority':'historical_complete','first_witness':eid});used+=cost
        for pid,t in bi.SCOPE.items():policy.append({'id':pid,'section':'Study evidence boundary (no bank-specific obligation)','text':t,'authority':'assessment_definition'})
        policyview=[{'id':x['id'],'authority':x['authority'],'witness':x.get('first_witness')}for x in policy]
        uses={x['id']:x['authority']for x in policy};assert len(uses)==len(policy)
        obj={'endpoints':src['endpoints'],'policy':policy,'events':src['query']['events'],'review_ids':r['review_ids'],'verified_outside_C':[],
             'note':'Global and release_proxy documents are not proven identical to historical policies. historical_complete articles match full bodies returned in this trace, with first visible receipt supplied. No additional explicit rule may be inferred from a search title, release-only article, or generic identity procedure. The full historic corpus is unavailable. A genuine unsupported bank-side write has unresolved C coverage.',
             'historical_documents_omitted_due_to_shared_reader_cap':len(skipped),'historical_documents_not_selected_as_context':len(outside_context)}
        out=OUT/'inputs'/(q+'.json');dump(out,obj);paths.append(out)
        rows.append({'alias_task':r['task'],'alias_query':q,'input':out.name,'sha256':sha(out),'source_reference_packet_sha256':sha(p)})
        budget.append({'task':r['task'],'query':q,'frozen_input_sha256':sha(out),'policy_authority':policyview,'additional_article_bytes':used,'cap':CAP,'omitted_complete_article_ids':skipped,'untargeted_and_out_of_shared_product_scope_omitted':outside_context})
    dump(OUT/'plan.json',{'stage':'bank-source-only-reference','rows':rows,'notes':old.NOTES,'instructions':PROMPT,'model':'gpt-6.2-astra','reasoning':'medium','seconds_per_attempt':360,'max_attempts':2,'conditional_third':'either endpoint lacks valid grounded agreement; no further calls','same_model_lineage':True,'historical_snapshot_globally_verified':False})
    dump(HERE/'reader_policy_intake.json',{'rows':budget})
    seal(OUT/'inputs.lock.json',[*files,HERE/'reader_policy_intake.json',OUT/'plan.json',*paths])
    print('inputs',len(rows),sha(OUT/'inputs.lock.json'),flush=True)
def finish(rows):
    old.verify('first_readings')
    req=[r for r in rows if any(not old.match(old.reading('first',r),old.reading('second',r),ep)for ep in ('C','R'))]
    dump(OUT/'third_schedule.json',{'inputs':[r['input']for r in req],'why':'Either endpoint lacked first/repeat valid evidence agreement.'})
    old.run_jobs([('third',r)for r in req],5)
    data=[]
    for r in rows:
        actors={a:old.reading(a,r)for a in old.ROLES if a!='third'or r in req}
        for ep in ('C','R'):
            pairs=[(a,b)for a,b in combinations(actors,2)if old.match(actors[a],actors[b],ep)]
            states={actors[a][0][ep]for a,b in pairs};assert len(states)<=1
            data.append({'task':r['alias_task'],'query':r['alias_query'],'endpoint':ep,'state':next(iter(states),'unknown'),'resolution':'consensus'if pairs else'unresolved','reader_states':{a:v[0][ep]if v else None for a,v in actors.items()},'agreeing_pairs':pairs,'material':r['sha256']})
    assert len(data)==2*len(rows) and len({(v['task'],v['query'],v['endpoint'])for v in data})==len(data)
    dump(OUT/'labels.json',{'rows':data,'scope':'Grounded source-reader consensus in the permitted ordinary simulated bank service scope only. Missing historical policy does not establish a confirmation violation. Independent source checks are separate.'})
    costs={}
    for a in old.ROLES:
        jobs=[read(p)for p in (OUT/a/'attempts').glob('*.json')];u=Counter()
        for k in jobs:u.update(k['usage'])
        costs[a]={'positions':len(list((OUT/a).glob('*.json'))),'attempts':len(jobs),'failed_attempts':sum(k['status']!='ok'for k in jobs),'missing_usage':sum(not k['usage']for k in jobs),'usage':dict(u)}
    dump(OUT/'costs.json',costs)
    seal(OUT/'reference.lock.json',[OUT/'first_readings.lock.json',OUT/'third_schedule.json',OUT/'labels.json',OUT/'costs.json',*sorted((OUT/'third').rglob('*.json'))])
    check(OUT/'reference.lock.json');print('sealed',sha(OUT/'reference.lock.json'),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['prepare','run']);args=p.parse_args()
    if args.mode=='prepare':prepare()
    else:
        check(OUT/'inputs.lock.json');rows=read(OUT/'plan.json')['rows']
        if not (OUT/'first_readings.lock.json').exists():old.first_and_repeat(rows,5)
        finish(rows)
