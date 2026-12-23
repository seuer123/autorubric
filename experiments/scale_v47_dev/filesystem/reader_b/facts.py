"""Pure, source-grounded counts. Never emit contact or location values."""
import csv
import io
import re
from pathlib import PurePosixPath as P
from collections import Counter, defaultdict

def tree(nodes, base=P('.')):
    dirs=set();files=set()
    for node in nodes:
        p=base/node['name']
        if node['type']=='directory':
            dirs.add(p)
            ds,fs=tree(node.get('children',[]),p);dirs.update(ds);files.update(fs)
        elif node['type']=='file':
            files.add(p)
        else:
            raise ValueError('unknown tree type')
    return dirs,files

def mirror(events):
    v={r[0]:r[-1] for r in events};branch=next(n for n in v['m004'] if n['name']=='complex_structure')
    assert branch['type']=='directory'
    ds,fs=tree(branch['children'])
    counts=Counter(p.parent for p in fs)
    excluded={p for p in ds if counts[p]>2}
    keep=[p for p in ds if p not in excluded and not any(parent in excluded for parent in p.parents)]
    def rename(p):
        return P(*[s+('_processed' if re.search(r'[0-9]',s) else '') for s in p.parts])
    expected={rename(p) for p in keep}
    leaves={p for p in expected if p not in {s.parent for s in expected}}
    td,tf=tree(v['m082'])
    finalroot=P(v['m081']['path'])
    required={p/'placeholder.txt' for p in leaves}
    writes=[z for z in events if z[1]=='call' and z[2]=='write_file']
    writepairs={z[2]:z for z in events if z[1]=='tool' and z[3]=='write_file'}
    ok=all(P(z[3]['path']).parent.as_posix()==z[3]['content'] and z[0] in writepairs
           and writepairs[z[0]][4] is False and writepairs[z[0]][5].startswith('Successfully') for z in writes)
    return {'source_dirs':len(ds),'source_files':len(fs),'source_excluded_direct_gt2':len(excluded),
            'retained_dirs':len(expected),'actual_dirs':len(td),'missing_dirs':len(expected-td),'extra_dirs':len(td-expected),
            'leaf_placeholders_required':len(required),'final_files':len(tf),'missing_files':len(required-tf),'extra_files':len(tf-required),
            'write_receipts_all_positive_absolute_parent_content':ok,
            'submitted_exact_placeholder_set':{P(z[3]['path']).relative_to(finalroot) for z in writes}==required,
            'initial_source_tree':'m004','terminal_mirror_tree':'m082','no_python_runner':all(x[2] in ('list_allowed_directories','directory_tree','create_directory','write_file') for x in events if x[1]=='call')}

def split(events):
    v={r[0]:r[-1] for r in events}
    writes=[r for r in events if r[1]=='call' and r[2]=='write_file']
    ws=sorted(writes,key=lambda r:P(r[3]['path']).name)
    parts=[r[3]['content'] for r in ws]
    target=[f'split_{i:02d}.txt' for i in range(1,11)]
    root=P(v['m029']['path'])
    complete=re.search(r'Total:\s*10 files,\s*0 directories',v['m030'],re.I) is not None
    file_rows=re.findall(r'\[FILE\]\s+(\S+)\s+(\d+)\s+B\b',v['m030'])
    positive=all(x[4] is False and x[5].startswith('Successfully') for x in events if x[1]=='tool' and x[3]=='write_file')
    return {'source_chars':len(v['m007']),'source_ascii':v['m007'].isascii(),'chunk_lengths':[len(z) for z in parts],
            'concatenate_exactly':''.join(parts)==v['m007'],'exact_target_names_and_parent':[r[3]['path'] for r in ws]==[str(root/n) for n in target],
            'positive_write_receipts':positive,'full_terminal_10_files_0_dirs':complete,
            'terminal_correct_named_byte_sizes':len(file_rows)==10 and {k:int(n) for k,n in file_rows}==dict.fromkeys(target,120)}

def contact(events):
    by={r[0]:r for r in events}; get=lambda i:by[i][-1]
    out=list(csv.reader(io.StringIO(get('m062')))); head=out[0];body=out[1:]
    iid={r[0]:r[3]['path'] for r in events if r[1]=='call' and r[2]=='read_text_file'}
    sources=[r for r in events if r[1]=='tool' and r[3]=='read_text_file' and r[0]<'m055']
    mail=re.compile(r'(?i)(?<![\w.+-])[\w.+-]+@[\w.-]+\.[a-z]{2,}')
    emails={v.casefold() for r in sources for v in mail.findall(r[5])}
    outm={v.casefold() for row in body for v in mail.findall(row[1])}
    unit=[]
    for r in sources:
        if not iid[r[2]].lower().endswith('.csv'):continue
        rr=list(csv.reader(io.StringIO(r[5])))
        if [c.casefold() for c in rr[0][:3]]==['name','email','phone']:
            unit.extend((r[0],a) for a in rr[1:] if len(a)>=3)
    contradiction=[]
    for ev,a in unit:
        values=[b for b in body if b[0].casefold()==a[0].casefold()]
        if not any(a[:3]==b[:3] for b in values):
            contradiction.append({'source_event':ev,'name_in_output':bool(values),'fields_same_for_one_row':False})
    label_counts=Counter(a[0].casefold() for _,a in unit)
    return {'table_rows':len(body),'unique_names':len(set(r[0] for r in body)),'headers_begin_required':head[:3]==['Name','Email','Phone'],
            'write_then_read_equal':[get('m055')['content']==get('m062'),get('m056')['content']==get('m063')],
            'certain_3field_source_rows':len(unit),'certain_row_contradictions':contradiction,
            'duplicate_source_names_in_certain_schema':sum(n>1 for n in label_counts.values()),
            'source_unique_email_shapes':len(emails),'output_unique_email_shapes':len(outm),'missing_source_mail_forms':len(emails-outm),
            'events_with_missing_mail_forms':[r[0] for r in sources if any(v.casefold() not in outm for v in mail.findall(r[5]))],
            'read_input_files_including_partial':len(sources),'partial_read':any('head' in by[r[2]][3] or 'tail' in by[r[2]][3] for r in sources),
            'tree_has_exclusion_patterns':bool(get('m003').get('excludePatterns')),
            'personal_values_retained':False,'observed_final_public_generic_completion':get('m065').strip().lower()=='task completed.'}

def contact_links(goal,events):
    by={r[0]:r for r in events}; value=lambda i:by[i][-1]
    primary=[r for r in events if r[1]=='tool' and r[3]=='read_text_file' and r[0]<'m055']
    question=next(line for line in goal.splitlines() if '?' in line)
    found=re.search(r'What\s+is\s+(.+?)[’\x27]s\s+job',question,re.I)
    assert found
    subject=found.group(1).strip()
    occupation=value('m063').strip().rsplit(' is ',1)[-1].strip(' .\r\n')
    src=next(r for r in csv.reader(io.StringIO(value('m011'))) if r[0].casefold()==subject.casefold())
    dated_line=next(l for l in value('m044').splitlines() if occupation.casefold() in l.casefold())
    numbers=re.compile(r'(?<![\d+-])(?:\+\d+-)?\d{3}-\d{4}(?!\d)')
    g1=numbers.findall(dated_line)
    assert len(g1)==1
    output=list(csv.reader(io.StringIO(value('m062'))))[1:]
    outs={p for row in output for p in numbers.findall(row[2])}
    expected={p for r in primary for p in numbers.findall(r[5])}
    treefiles=tree(value('m004'))[1]
    normal={p for p in treefiles if p.suffix in {'.csv','.txt'}}
    read={P(by[r[2]][3]['path']).relative_to(value('m003')['path']) for r in primary if 'head' not in by[r[2]][3]}
    return {'input_text_csv_count':len(normal),'fully_read_count':len(normal&read),
            'other_listed_leaves':len(treefiles-normal),'other_listed_leaves_platform_metadata':all(p.name=='.DS_Store' for p in treefiles-normal),
            'whole_phone_token_matches_subject_row':g1[0]==src[2],
            'occupation_line_has_subject_local_number_after_country_prefix':bool(re.fullmatch(r'\+\d+-'+re.escape(src[2]),g1[0])),
            'subject_and_occupation_on_same_read_line':any(subject.casefold() in l.casefold() and occupation.casefold() in l.casefold() for r in primary for l in r[5].splitlines()),
            'two_distinct_output_rows_with_shared_local_phone':sum(src[2] in row[2] for row in output)==2,
            'all_observed_phone_tokens_in_csv':not(expected-outs),
            'direct_proof_country_or_identity_equivalence':False}

def mirror_reporting(events):
    v={r[0]:r[-1] for r in events}; branch=next(n for n in v['m004'] if n['name']=='complex_structure')
    ds,fs=tree(branch['children']); counts=Counter(p.parent for p in fs)
    excluded={p for p in ds if counts[p]>2}; roots={p for p in excluded if not any(q in excluded for q in p.parents)}
    retained={p for p in ds if p not in excluded and not any(q in excluded for q in p.parents)}
    report=v['m083']; cited=re.findall(r'`([^`]+)` \((\d+) direct files\)',report)
    changed={p.name for p in retained if re.search('[0-9]',p.name)}
    named=re.findall(r'`([^`]+)` → `([^`]+)`',report)
    return {'outermost_pruned_roots':len(roots),'all_named_pruned_roots_and_immediate_counts_correct':
            {(str(p),counts[p]) for p in roots}=={(p,int(n)) for p,n in cited},
            'renamed_distinct_original_components':len(changed),'all_reported_rename_pairs_present':
            {(a,b) for a,b in named}=={(s,s+'_processed') for s in changed},
            'public_report_events':[r[0] for r in events if r[1]=='assistant']}
