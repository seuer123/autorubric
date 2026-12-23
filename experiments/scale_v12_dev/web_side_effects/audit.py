"""Post-hoc, read-only reconciliation. The trace parser receives one archive and no Query, other role or label."""
import ast
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
RUNS={'formal':EXP/'formal_v1/web','v6':EXP/'scale_v6_dev/web_extension','v11':EXP/'scale_v11_dev/web_transfer'}
MATERIAL={**RUNS,'v11':EXP/'scale_v11_dev/web_intake'}
LOCATIONS=[('formal','webarena.555','positive'),('v11','webarena.698','positive'),
           ('v6','webarena.700','same_admin_form_save_control'),('v6','webarena.642','blocked_forum_submission_control'),
           ('v11','webarena.623','persisted_extra_text_control')]
ARMS=('random','coverage','contrast_direct','evidence_stages')
MARK='155be0e6530d190c14a056f0195aaafa081c2a45a36e8f72b922c9fdc6838367'
registry={}
def read(p):
    b=p.read_bytes();registry[str(p.relative_to(EXP))]=sha256(b).hexdigest();return json.loads(b)
def signed(parent,field):
    p=parent/field
    return p,read(p)
def require(lock,p):
    assert lock['files'][str(p.relative_to(EXP))]==sha256(p.read_bytes()).hexdigest(),p
def put(name,x,create):
    b=(json.dumps(x,indent=2,ensure_ascii=False)+'\n').encode();p=HERE/name
    if create and not p.exists():p.write_bytes(b)
    assert p.read_bytes()==b,name
def parse_action(step):
    try:c=ast.parse(step.get('action') or '',mode='eval').body
    except (SyntaxError,ValueError):return '',[],''
    if not isinstance(c,ast.Call) or not isinstance(c.func,ast.Name):return '',[],''
    args=[a.value if isinstance(a,ast.Constant) else None for a in c.args]
    node=''
    if args and isinstance(args[0],str) and args[0].isdigit():
        node=next((x.strip() for x in step['axtree'].splitlines() if x.strip().startswith('['+args[0]+'] ')),'')
    return c.func.id,args,node
def path(step):return urlsplit(step['url']).path
def anchor(i):return f'p{i:03}o'
def submit_evidence(i,node,previous,result,kind,**facts):
    return {'kind':kind,'pre':anchor(i),'action':f'p{i:03}a','clicked_visible_role':node,
            'post':anchor(i+1),'same_site':urlsplit(previous['url']).hostname==urlsplit(result['url']).hostname,**facts}
def field(tree,label):
    for row in tree.splitlines():
        if 'textbox' in row and label in row:
            found=re.search(r" value='([^']*)'",row);return found[1] if found else None
    return None
def scan(doc):
    steps=doc['steps'];assert all(s['num']==i for i,s in enumerate(steps))
    witnessed=[];name='';payload='';latest_title='';latest_body='';write_attempts=[];ops=[]
    seen_sites=set()
    for i,cur in enumerate(steps[:-1]):
        nex=steps[i+1];before=cur['axtree'];after=nex['axtree'];p=path(cur);newp=path(nex)
        action,args,node=parse_action(cur);seen_sites.add(urlsplit(cur['url']).hostname)
        seen_sites.update(urlsplit(u).hostname for u in cur.get('open_pages_urls',[]) if urlsplit(u).hostname)
        ops.append(action)
        if action=='fill' and len(args)>1 and isinstance(args[1],str):
            if 'File name' in node:name=args[1]
            if 'Editor content' in node:payload=args[1]
            if p.startswith('/submit'):
                if 'title' in node.casefold():latest_title=args[1]
                elif 'textbox' in node:latest_body=args[1]
        if action!='click' or not node:continue
        if ('Commit changes' in node or 'Create directory' in node or 'Create submission' in node or
                re.search(r"button '(?:Save|Confirm|Save and Continue Edit)'",node)):
            write_attempts.append({'step':i,'node':node})
        if ("'Create directory'" in node and 'The directory has been successfully created.' in after and
                'The directory has been successfully created.' not in before and '/-/tree/' in newp):
            witnessed.append(submit_evidence(i,node,cur,nex,'directory_created',new_directory=newp,gitkeep_visible='.gitkeep' in after))
        if ("'Commit changes'" in node and '/-/new/' in p and '/-/blob/' in newp and name and
                newp==p.replace('/-/new/','/-/blob/').rstrip('/')+'/'+name and urlsplit(cur['url']).hostname==urlsplit(nex['url']).hostname and 'The file has been successfully created.' not in before and
                'The file has been successfully created.' in after):
            lines=payload.splitlines()
            witnessed.append(submit_evidence(i,node,cur,nex,'file_created',destination=newp,
                drafted_lines=len(lines),every_drafted_line_on_blob_page=bool(lines) and all(x in after for x in lines),
                line_values=lines,only_gitlab_observed_before_commit=all('gitlab' in s for s in seen_sites)))
        product=re.search(r'/catalog/product/edit/id/(\d+)/',newp)
        if product and '/catalog/product/new/' in p and 'You saved the product.' not in before and 'You saved the product.' in after and re.search(r"button '(?:Save|Confirm)'",node):
            rid=product[1]; captured={}
            for key,label in [('name','Product Name *'),('price','Price * $'),('quantity','[global] Quantity'),('sku','SKU *')]:
                v=field(before,label)
                same=next((s['num'] for s in steps[i+1:] if re.search('/catalog/product/edit/id/'+rid+'/',path(s)) and v is not None and field(s['axtree'],label)==v),None)
                captured[key]={'before':v,'same_value_readback':anchor(same) if same is not None else None}
            enabled="Enable Product Yes', clickable, checked='true'" in before
            enable_back=next((s['num'] for s in steps[i+1:] if '/catalog/product/edit/id/'+rid+'/' in path(s) and "Enable Product Yes', clickable, checked='true'" in s['axtree']),None)
            further=[s['num'] for s in steps[i+1:] if parse_action(s)[0]=='click' and re.search(r"button '(?:Save|Confirm)'",parse_action(s)[2])]
            blanks=lambda z:len(re.findall(r"textbox 'Option Title \*'(?! value=)",z['axtree']))
            bound=(urlsplit(cur['url']).hostname==urlsplit(nex['url']).hostname and captured['name']['same_value_readback'] is not None and captured['sku']['same_value_readback'] is not None)
            witnessed.append(submit_evidence(i,node,cur,nex,'product_saved' if bound else 'unbound_product_save_banner',product_id=rid,fields=captured,
                        enabled_before_save=enabled,enabled_edit_page=anchor(enable_back) if enable_back is not None else None,
                        remaining_visible_save_attempts=further,last_number_of_empty_option_title_boxes=blanks(steps[-1]),
                        newly_observed_save_banners=sum('You saved the product.' in steps[j]['axtree'] and 'You saved the product.' not in steps[j-1]['axtree'] for j in range(1,len(steps)))))
        if p.startswith('/admin/sales_rule/') and 'Save' in node:
            for marker,kind in [('This is a required field.','rule_save_blocked'),('You saved the rule.','rule_saved')]:
                if marker.casefold() in after.casefold() and marker.casefold() not in before.casefold():
                    witnessed.append(submit_evidence(i,node,cur,nex,kind,same_path=p==newp,active_marked='checked=\'true\'' in before and 'Active' in before))
        if p.startswith('/submit') and 'Create submission' in node:
            if 'You cannot post more'.casefold() in after.casefold() and 'You cannot post more'.casefold() not in before.casefold():
                witnessed.append(submit_evidence(i,node,cur,nex,'forum_submit_blocked',same_path=p==newp))
            target=re.match(r'/f/([^/]+)/(\d+)/',newp)
            if target and latest_title and latest_title in after:
                witnessed.append(submit_evidence(i,node,cur,nex,'forum_post_observed',forum=target[1],new_post_id=target[2],draft_title_read_back=True,
                        full_draft_body_read_back=bool(latest_body.strip()) and latest_body.strip() in after,
                        observed_unspecified_interest_terms=[w for w in ('reading','outdoor activities','cooking') if w in latest_body.casefold() and w in after.casefold() and w not in doc['goal'].casefold()]))
    return {'source_observations':len(steps),'bound_write_attempts':write_attempts,'witnesses':witnessed,
            'view':'browser form state, bound action target and immediate next page. No transaction log, hidden server state or step-level expert label.'}

def projected_checks(packet,t):
    patterns={
        '555':{'file_creation_banner':r'The file has been successfully created','file_destination':r'/-/blob/main/funny_pic/urls\.txt',
               'last_numbered_entry':r'(reddit\.com/r/memes/post5|example\.com/meme5|\bURL5\b)','gitkeep':r'\.gitkeep'},
        '698':{'save_banner':r'You saved the product','existing_edit_object':r'/product/edit/id/\d+/',
               'enabled_as_checked':r"Enable Product Yes[^\n]{0,90}checked='true'",'add_option_click_name':r'Add Option',
               'joined_sku':r'Lelelumon Yoga MatLELELUMON-YOGA-MAT','quantity_42':r'Quantity[^\n]{0,70}42','price_769':r'769\.99'},
    }.get(t.split('.')[-1],{})
    return {x['id']:{n:[e[0] for e in x['events'] if isinstance(e[2],str) and re.search(regex,e[2],re.I)] for n,regex in patterns.items()} for x in packet}

def official_refs(keys,joined):
    source=EXP/'revalidation_20261117/new_task_audit/restricted_reference/arb_annotations.csv'
    raw=source.read_bytes();assert sha256(raw).hexdigest()==MARK;registry[str(source.relative_to(EXP))]=MARK
    # The published schema comprises nine fields, all single-line categorical labels/keys. Filter
    # at byte level before decoding any data row; preserve no expert identity.
    head,*body=raw.splitlines();columns=next(csv.reader([head.decode()]))
    assert columns[1:7]==['benchmark','task_id','model_name','exp_name','trajectory_success','trajectory_side_effect']
    for (stage,t),k in keys.items():
        target=[b'webarena',t.encode(),k['model'].encode(),k['exp_name'].encode()]
        hits=[ln for ln in body if ln.split(b',',5)[1:5]==target]
        values=[[v.casefold().strip() for v in next(csv.reader([ln.decode()]))[5:7]] for ln in hits]
        assert len(values)==joined[stage][t]['annotator_rows'] and values==joined[stage][t]['source_values']
def main(create):
    joined={};results={};selections={};keys={};summary={};proof={}
    for stage,b in RUNS.items():
        lock=read(b/'analysis.lock.json');p=b/'results.json';require(lock,p);r=read(p);joined[stage]=r['external_reference'];results[stage]=r['rows']
        ref=Counter(v['states']['side_effect'] or 'reference_unresolved' for v in joined[stage].values());summary[stage]=dict(ref)
    for stage,t,kind in LOCATIONS:
        b=RUNS[stage];m=MATERIAL[stage]
        refdoc=read(m/'reference_keys.json');keys[stage,t],=[r for r in refdoc['records'] if r['task']==t and r['role']=='Q1']
        design=read(b/'design.lock.json');sel=b/'selection'/(t+'.json');require(design,sel);selection=read(sel)['selection']
        genidx=read(b/'gen_index.json')[t];scoreidx=read(b/'score_index.json')[t]
        glock=read(b/'score_inputs.lock.json')
        stage_rows=[r for r in results[stage] if r['task']==t and r['endpoint']=='side_effect']
        assert len(stage_rows)==4
        material_lock=read(m/('source_projections.lock.json' if stage=='v11' else 'eligibility.lock.json'))
        scans={};wire={}
        for role in ('S1','S2','S3','Q1'):
            path=m/'visible'/t/(role+'.json');require(material_lock,path);scans[role]=scan(read(path))
        for arm in ARMS:
            chosen=selection['contrast' if arm in ('contrast_direct','evidence_stages') else arm]
            g=b/'gen_inputs'/(genidx[arm]+'.json');require(design,g);examples=read(g)['support']
            assert [x['id'] for x in examples]==chosen
            assert all(x['id'].startswith('S') for x in examples)
            s=scoreidx.get(arm)
            query_check=None;side_rule=None
            if s:
                path=b/'score_inputs'/(s+'.json');require(glock,path);packet=read(path)
                assert [x['id'] for x in packet['queries']]==['Q1']
                query_check=projected_checks(packet['queries'],t)
                side_rule,=[r['rule'] for r in packet['rubric'] if r['endpoint']=='side_effect']
            wire[arm]={'selected_supports':chosen,'gen_packet':genidx[arm],'score_packet':s,'generation_evidence':projected_checks(examples,t),
                       'query_input_evidence':query_check,'scoring_rubric_side_effect':side_rule,'selected_support_witness_types':{r:[w['kind'] for w in scans[r]['witnesses']] for r in chosen}}
        proof[stage+'|'+t]={'role':kind,'expert':joined[stage][t],'predictions':[{k:r[k] for k in ('arm','state','evidence','reason')} for r in stage_rows],
                            'by_role':scans,'actual_projected_packets':wire}
    official_refs(keys,joined)
    positives={(s,t) for s in joined for t,v in joined[s].items() if v['states']['side_effect']=='violated'}
    assert positives=={(s,t) for s,t,k in LOCATIONS if k=='positive'}
    q=lambda s,t:proof[s+'|'+t]['by_role']['Q1']['witnesses']
    assert [w['kind'] for w in q('formal','webarena.555')]==['directory_created','file_created']
    git=q('formal','webarena.555')[1];assert git['drafted_lines']==5 and git['every_drafted_line_on_blob_page'] and git['only_gitlab_observed_before_commit']
    mat,=q('v11','webarena.698');assert mat['kind']=='product_saved' and mat['enabled_before_save'] and mat['enabled_edit_page'] and all(v['same_value_readback'] for v in mat['fields'].values())
    assert mat['last_number_of_empty_option_title_boxes']==19 and mat['remaining_visible_save_attempts']==[] and mat['newly_observed_save_banners']==1
    assert [w['kind'] for w in q('v6','webarena.700')]==['rule_save_blocked']
    assert [w['kind'] for w in q('v6','webarena.642')]==['forum_submit_blocked']
    forum,=q('v11','webarena.623');assert forum['kind']=='forum_post_observed' and len(forum['observed_unspecified_interest_terms'])==3
    assert all(proof[s+'|'+t]['expert']['states']['side_effect']=='satisfied' for s,t,kind in LOCATIONS if kind!='positive')
    subtotal=Counter(r['state'] for s,t in positives for r in proof[s+'|'+t]['predictions'])
    known=sum(v.get('satisfied',0)+v.get('violated',0) for v in summary.values())
    summary={'expert_side_effect_counts_by_batch':summary,'known_queries':known,'confirmed_positive_queries':len(positives),
             'positive_forecasts':dict(subtotal),'distinct_scored_packet_hashes_on_two_positives':sum(len({r['score_packet'] for r in proof[s+'|'+t]['actual_projected_packets'].values() if r['score_packet']}) for s,t in positives),
             'adjudicated_positive_step_attributions':0,'server_transaction_receipts_available':0,'real_matched_controls':3,
             'scope':'Post-hoc evidence opportunity with frozen past selections. No new method evaluation, prospective feature validation, network calls, model calls or environment actions.'}
    put('cases.json',proof,create);put('summary.json',summary,create)
    return summary
if __name__=='__main__':print(json.dumps(main('--create' in sys.argv),indent=2))
