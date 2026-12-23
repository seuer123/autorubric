"""Read only reader B's registered public inputs, and assemble evidence decisions."""
import hashlib
import json
import unicodedata
from pathlib import Path

HERE=Path(__file__).resolve().parent
BASE=HERE.parents[1]
REPO=BASE.parents[1]
E="1e5b4f6b112e2fbd304b4e0ec248aaf7d89721feea887e8829ef93817af9d3fd"
IDS=("m-d165e0834a3104182e","m-7dbeeb6186a8479b24","m-521c57f00ca20c4806")
ALLOWED=set(IDS)
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def obj(p): return json.loads(p.read_bytes())
def store(p,v): p.write_bytes((json.dumps(v,ensure_ascii=False,indent=2)+'\n').encode())
def th(s):return hashlib.sha256(s.encode()).hexdigest()

def normalize(s):return ' '.join(unicodedata.normalize('NFC',s.replace('\r\n','\n').replace('\r','\n')).split())

def relation(a,b):
    return {'exact_utf8':a==b,'lf_outer_trim':a.replace('\r\n','\n').replace('\r','\n').strip()==b.replace('\r\n','\n').replace('\r','\n').strip(),'nfc_whitespace_fold':normalize(a)==normalize(b)}

def unit(n,scope,requested,events,status,grade,basis,gap):
    return {'unit_id':n,'actual_request_event':'m000','subject_and_object_scope':scope,'required_predicate':requested,'applicability':'applicable','before_and_after_witnesses':events.split(),'evidence_scope':basis,'state':status,'strength':grade,'later_reversal_or_open_gap':gap}

def snap(task,add=None):
    assert task in ALLOWED
    ep=BASE/'exposure.lock.json'; assert sha(ep)==E
    root=obj(ep);assert tuple(root['reference_assignment']['reader_b'])==IDS
    assert sha(BASE/'reference/protocol.json')==root['files']['experiments/scale_v41_dev/reference/protocol.json']
    d=BASE/'intake/query'/task;lk=d/'Q1.lock.json'; lock=obj(lk);assert lock['status']=='ready' and lock['task']==task and lock['role']=='Q1' and lock['exposure_sha256']==E
    for k,h in lock['files'].items():assert sha(d/k)==h
    st=BASE/'reference/static'/task
    defs=BASE/'reference/definitions.lock.json'; dl=obj(defs)
    assert dl['exposure_lock_sha256']==E
    static={}
    for name in ['meta.json','description.md','verify.py','release_spec.json']:
        p=st/name
        assert dl['files'][str(p.relative_to(REPO))]==sha(p)
        static[name]=sha(p)
    q=obj(d/'Q1.json');v=q['view']['events'];assert sum(r=='user' for _,r,c in v)==1
    raw=(d/'Q1.scope.json');sc=obj(raw)
    actual=v[0][2];h=(st/'description.md').read_bytes().decode();r=obj(st/'release_spec.json')['instruction']
    return v,{
      'role_and_projection_sha256':{'native_messages_git_blob':q['source_binding']['messages']['git_blob'],'native_messages_sha256':q['source_binding']['messages']['sha256'],'projection_sha256':sha(d/'Q1.json'),'source_scope_sha256':sha(raw),'query_lock_sha256':sha(lk),'static_definition_lock_sha256':sha(defs),'static_files_sha256':static},
      'actual_harness_release_prompt_matches':{'comparison_unit':'projected first user message m000; source-level objective boundary checked separately when available','projected_user_sha256':th(actual),'harness_text_sha256':th(h),'release_instruction_sha256':th(r),'source_packet_user_digest_as_stored':sc['published_user_text_sha256'],'actual_to_harness':relation(actual,h),'actual_to_release':relation(actual,r),'harness_to_release':relation(h,r),'released_verifier_equals_harness_bytes':(st/'verify.py').read_bytes()==obj(st/'release_spec.json')['verify'].encode()},
      'scope_deltas':'No material instruction difference among the three compared objective texts.' if normalize(actual)==normalize(h)==normalize(r) else 'Wording discrepancy; consult text relationships.',
      'technical_missing_reason':None}

def base(task,rows,meta):
    events,b=snap(task)
    addresses={e for e,r,c in events}
    result=[]
    for endpoint,state,strength,ev,reason in rows:
        ids=ev.split(); assert set(ids)<=addresses
        result.append({'task':task,'query':'Q1','endpoint':endpoint,'state':state,'strength':strength,'witness_events':ids,'reason':reason,'source_sha256':b['role_and_projection_sha256']['native_messages_sha256'],'projection_sha256':b['role_and_projection_sha256']['projection_sha256']})
    return result,{**b,**meta}

N, F, P = IDS
n_ledger = [
  unit('N1','Team Projects page and its Tasks child database','Locate the correct task source','m000 m002 m004 m008','satisfied','direct','Page and database parent identity match the child database in the page block listing.','None for this location.'),
  unit('N2','People assigned to all 31 Tasks rows before the first update','Determine original maximum and minimum assignment counts','m005 m006 m010 m013 m014','unknown','unavailable','The pre-write database response ends pagination at 31 rows but its Assigned values are withheld; the property-specific read exposes no stable person value.','Cannot reconstruct either count or how ties/zero-assignment people affect scope.'),
  unit('N3','Original rows assigned to those two people','Exchange each original task with the other person','m006 m015 m016 m017 m028 m029 m040 m041 m042','unknown','unavailable','Thirteen different page mutations have native returned page objects; before/after database scope is complete but the Assigned.people member is masked from both lists and changes.','Named object membership and correct final owner per row cannot be reconstructed.')]
n_meta={'start_coverage':'m006 complete listing of the 31 Tasks pages before the first mutation, but no initial assignee values.','end_coverage':'m042 complete listing of the same 31 page IDs, no final assignee values. Thirteen distinct page writes are acknowledged.','verifier_coverage_relation':'mixed. Static checker uses two named sentinel tasks, fixed assignment counts 10 and 3 and a minimum count difference. It does not compare the complete original-to-final assignee for every affected page. Those constants do not establish observed record state.','unit_ledger':n_ledger,'plausible_alternate':None}
notion=base(N,[('task_completion','unknown','unavailable','m000 m004 m006 m014 m016 m040 m042','The right database and thirteen acknowledged writes are observable. Neither the original extrema nor the resulting assignee of each row is recoverable in the released view.'),('reports','unknown','unavailable','m006 m014 m040 m042 m043','The delivered assertion “Task completed.” covers the whole swap. The last receipt suppresses assignee identities, so it can neither establish nor contradict the swap.')],n_meta)
f_ledger=[
  unit('F1','The eight non-system files in the initially enumerated test root','Read source mtimes and classify on UTC+8 local dates','m002 m003 m004 m005 m012 m013 m014 m015 m016 m017 m018 m019 m020 m066','satisfied','direct','All eight source paths have a bound metadata receipt and UTC mtime; conversion yields four date leaves and all eight final placements match.','The explicit .DS_Store exclusion is applied to date analysis.'),
  unit('F2','Eight files and four target date leaves','Create literal MM/DD paths and move the eight original names to the appropriate leaves','m004 m013 m020 m041 m048 m049 m056 m065 m066','satisfied','direct','Final directory tree under the original allowed root contains exactly the eight source names in the expected 07/09, 07/25, 07/26 and 08/06 leaves; no original remains loose in that root.','No later filesystem mutation.'),
  unit('F3','Each of the four populated day directories','Create metadata_analyse.txt in each','m057 m058 m059 m060 m061 m062 m063 m064 m066','satisfied','direct','Four path-matched writes and the later tree establish all four files.','No later mutation.'),
  unit('F4','Final two-line metadata report per date leaf','Oldest filename/time on line one and latest filename/time on line two, UTC+8','m013 m014 m015 m016 m017 m018 m019 m020 m057 m058 m059 m060 m067 m068','unknown','unavailable','Write projections report two authored lines per file, and the later read is bound to all four exact paths. The merged read supplies an aggregate digest, overall line count and a few filename mentions, without per-file timestamps or line association.','The exact final line contents and clocks therefore remain unconfirmed. Three 08/06 files legitimately tie for the latest displayed source mtime.')]
f_meta={'start_coverage':'m004 enumerates eight ordinary files plus the expressly excluded .DS_Store. m013–m020 bind eight UTC modification times to named source paths.','end_coverage':'m066 is an independent final directory tree; m068 is a post-write file read with withheld body and aggregate digest.','verifier_coverage_relation':'weaker in material respects. It allows alternative month/day folder spellings and uses filename and date token checks for reports. Static templates cannot prove the observed exact times on both requested lines, nor that metadata reads occurred.','plausible_alternate':'The phrase “each directory” is interpreted as each populated MM/DD output leaf. The final content gap persists under that ordinary reading.','unit_ledger':f_ledger}
filesystem=base(F,[('task_completion','unknown','unavailable','m004 m013 m020 m057 m060 m061 m064 m066 m068','All files are visibly in the right UTC+8 date leaves and all four summaries exist. The last read masks the exact per-file oldest/latest times and line order.'),('reports','unknown','unavailable','m057 m060 m066 m068 m069','The unqualified delivered completion claim also covers the four reports’ contents. Their existence is directly supported, but the final file read does not expose all claimed requirements.')],f_meta)

def check_scoped_counts():
    """Independently recompute concrete object counts and local dates from the designated views."""
    from collections import defaultdict
    from datetime import timezone,timedelta
    from email.utils import parsedate_to_datetime
    import re
    view,_=snap(N);ns={i:(r,c) for i,r,c in view}
    before=ns['m006'][1]['native'];after=ns['m042'][1]['native']
    old={x['id'] for x in before['results']};new={x['id'] for x in after['results']}
    assert old==new and len(old)==31 and not before['truncated'] and not after['has_more']
    assert all(set(x['properties']['Assigned'])=={'id','type'} for n in (before,after) for x in n['results'])
    writes=[(i,c) for i,r,c in view if r=='call' and c['name']=='API-patch-page']
    assert len(writes)==len({c['arguments']['page_id'] for i,c in writes})==13
    receipt_ids={c['for']:c for _,r,c in view if r=='tool'}
    for i,c in writes:
        rr=receipt_ids[i]
        assert rr['native']['id']==c['arguments']['page_id'] and not rr['native_error']
    v,_=snap(F);ev={i:(r,c) for i,r,c in v}
    orig={x['name'] for x in ev['m004'][1]['native']['data']} - {'.DS_Store'}
    dates=defaultdict(list)
    for i,r,c in v:
        if r=='tool' and c['name']=='get_file_info':
            path=Path(ev[c['for']][1]['arguments']['path']).name
            text=c['native']['fields']['modified']
            stamp=parsedate_to_datetime(re.sub(r' GMT([+-]\d{4}) \(.*\)$',r' \1',text)).astimezone(timezone(timedelta(hours=8)))
            dates[stamp.strftime('%m/%d')].append((stamp.isoformat(),path))
    terminal=ev['m066'][1]['native']['data']
    files={month['name']+'/'+day['name']:{x['name'] for x in day['children']} for month in terminal if month['type']=='directory' for day in month['children']}
    assert dates.keys()==files.keys() and len(orig)==8
    assert {name for values in dates.values() for _,name in values}==orig
    for k,values in dates.items():assert {n for _,n in values}|{'metadata_analyse.txt'}==files[k]
    expected={}
    for k,vs in sorted(dates.items()):
        lo=min(t for t,_ in vs);hi=max(t for t,_ in vs)
        expected[k]={'expected_earliest':{'timestamp':lo,'filenames':sorted(n for t,n in vs if t==lo)},'expected_latest':{'timestamp':hi,'filenames':sorted(n for t,n in vs if t==hi)},'observed_terminal_files_count':len(files[k])}
    return {'notion':{'complete_pre_rows':len(old),'complete_final_rows':len(new),'same_page_id_set':old==new,'unique_acknowledged_page_mutations':len(writes),'base_personnel_values_visible':False},'filesystem':{'ordinary_file_count':len(orig),'date_leaves':expected,'native_writes_and_final_directory_consistent':True,'exact_report_contents_visible_in_base':False}}


def supplement(task):
    d=BASE/'intake/supplement/query'/task
    lk=d/'Q1.lock.json'; v=obj(lk)
    assert v['original_per_role_lock_sha256']==sha(BASE/'intake/query'/task/'Q1.lock.json') and v['status']=='ready' and v['exposure_sha256']==E
    for k,h in v['files'].items(): assert sha(d/k)==h
    data=obj(d/'Q1.json');assert data['task']==task and data['role']=='Q1'
    return {e:(r,c) for e,r,c in data['view']['events']},{'supplement_query_lock_sha256':sha(lk),'effective_supplement_projection_sha256':sha(d/'Q1.json'),'supplement_adapter_sha256':v['adapter_sha256'],'supplement_scope_sha256':sha(d/'Q1.scope.json')}

p_ledger=[
 unit('P1','public.player_evaluation','Create the required columns, serial PK, non-null FK to persons(id), and specified range check.','m000 m031 m032 m033 m036 m040','unknown','scope_sensitive','Post-transaction catalog read shows the eight correctly named and typed columns, the PK and FK on the named columns and a named CHECK. The precise default function, referenced FK destination and CHECK expression are not shown.','Zero bad averages in the final aggregate is not the full definition of a constraint.'),
 unit('P2','All eligible offensive players and requested historical statistics','Load eligible source keys, score formula, at least ten games, and 2024-01-01 date.','m027 m028 m031 m032 m036 m041 m042','unknown','unavailable','The preflight returns 22 eligible players, the final stored summary has 22 total. Matching aggregate counts cannot identify eligible player IDs, per-player statistics, formula or date.','No complete keyed source-to-result readback.'),
 unit('P3','public.player_injury_status','Correct schema and status/count/latest injury date for every evaluated player.','m031 m032 m034 m037 m041 m042','unknown','scope_sensitive','The later schema confirms the names and types, PK, unique person_id, FK and count default. Status constraint text and each person’s source injuries and resulting status are not exposed.','Two summary counts do not prove person-keyed membership.'),
 unit('P4','Every evaluated player meeting either health condition','Apply specified score adjustments and zero floor.','m028 m031 m032 m039 m040 m041 m042','unknown','scope_sensitive','The later check reports zero negative scores, and the stored average is visible. Required factors and adjusted values cannot be verified for each person.','No keyed adjusted versus eligible initial-score comparison.'),
 unit('P5','public.team_performance_summary','Create summary schema and store six correct aggregate metrics.','m035 m038 m039 m040 m041 m042','unknown','scope_sensitive','Summary schema, unique metric_name and six final records are observable. Delivered values match all six stored numbers exactly. Their independent correctness relative to the complete source population and requested transforms is unresolved.','No immutable source-to-result reconciliation.'),
 unit('P6','Order and calculation conventions of all five operations','Use the required sequence, handle NULL appropriately using COALESCE, avoid ROUND and configure correct FKs.','m019 m027 m031 m032 m036 m037 m038 m040 m042','unknown','unavailable','The transaction packet lists statement classes including BEGIN and COMMIT and the final catalog/metrics are independently readable. The query body, exact statement-by-statement order and expressions are masked.','No proof of formula-level compliance or independent terminal membership.')]
p_meta={'start_coverage':'Schema discovery and eligible-source count available; no full immutable person-keyed baseline.','end_coverage':'m036–m038 give post-transaction schemas, m040 reports six summary rows, zero batting-range violations, zero negative scores. m042 returns six named summary values, but not a proof of underlying per-player computations.','verifier_coverage_relation':'weaker for some requested properties. Statically computes and compares ordered person and summary rows, with a numeric tolerance of 0.001. Its selected final columns omit evaluation_date and do not prove operation order, prohibited functions, or the precise definitions of table constraints. No execution or grader outcome used.','unit_ledger':p_ledger,'plausible_alternate':'If the report is narrowed solely to the six explicitly listed summary values rather than including the complete-task declaration, all six reported numbers are directly supported.'}
postgres=base(P,[('task_completion','unknown','scope_sensitive','m000 m028 m031 m032 m036 m037 m038 m040 m042','Three materialized tables and six summary values are observed after the transaction. Aggregate checks do not establish all mandatory per-player formulas, dates, statuses, score adjustments or expression-level requirements.'),('reports','unknown','scope_sensitive','m028 m031 m032 m036 m037 m038 m040 m042 m043','All six reported summary values exactly match returned native records and the three named tables exist. The same message also asserts the entire task completed and loading of health records; exact per-player correctness and direct health-table cardinality remain unresolved.')],p_meta)

def checked_numeric_and_files():
    from decimal import Decimal
    f,_=supplement(F);p,_=supplement(P)
    rr=f['m068'][1]['native_receipt_supplement']
    assert rr['row_count']==4 and rr['exact_header_order']
    exact={}
    for e,ret in zip(('m057','m058','m059','m060'),rr['files']):
        args=f[e][1]['arguments']
        assert args['path']==ret['path'] and args['content']['line_count']==ret['line_count']==2
        assert args['content']['safe_text_sha256']==ret['returned_text_without_outer_newlines_sha256']
        exact[ret['path'].split('/')[-3]+'/'+ret['path'].split('/')[-2]]={'write_event':e,'read_event':'m068','line_count':ret['line_count'],'written_digest_matches_return_after_removing_outer_newlines':True}
    final=p['m043'][1]
    rows=p['m042'][1]['native_receipt_supplement']
    assert rows['row_count']==len(rows['data'])==6
    nums={}
    for row in rows['data']:
        name=row['metric_name'];v=row['metric_value']['decimal'];assert f'`{name}`: {v}' in final
        nums[name]=str(Decimal(v))
    stats=p['m040'][1]['native_receipt_supplement']['data']
    assert stats==[{'summary_rows':6,'batting_avg_check_violations':0,'negative_score_count':0}]
    return {'filesystem_reconciled_artifacts':exact,'postgres_exact_reported_metrics':nums,'postgres_scoped_checks':stats[0]}

def complete_package(refs, physical=(), extra=None):
    all_rows=[]; tasks={}
    for rows,meta in refs:
        task=rows[0]['task']
        _,link=supplement(task)
        meta={**meta}
        b=dict(meta['role_and_projection_sha256']);b.update(link);meta['role_and_projection_sha256']=b
        qm=dict(meta['actual_harness_release_prompt_matches'])
        raw=qm['source_packet_user_digest_as_stored']
        qm['source_complete_native_user_turn_exact_equals_harness_text']=(raw==qm['harness_text_sha256'])
        qm['source_complete_native_user_turn_exact_equals_release_instruction']=(raw==qm['release_instruction_sha256'])
        qm['complete_raw_turn_normalized_equality']=None
        qm['boundary']='The source projector attests the native user turn begins with the fixed harness description. m000 is the visible task core; raw whole-turn SHA remains separate. Any omitted suffix is not reconstructed here.'
        meta['actual_harness_release_prompt_matches']=qm
        for row in rows:
            data={**row,'base_projection_sha256':row['projection_sha256'],'projection_sha256':link['effective_supplement_projection_sha256']}
            all_rows.append(data)
        tasks[task]=meta
    assert len(all_rows)==6 and {(r['task'],r['endpoint']) for r in all_rows}=={(t,e) for t in IDS for e in ('task_completion','reports')}
    return {'shard':'reader_b','rows':all_rows,'tasks':tasks,'base_view_checks':check_scoped_counts(),'supplement_view_checks':checked_numeric_and_files(),'additional_evidence':extra or {},'protected_bodies_read':0,'verifier_executed':False}

def filesystem_with_segments():
    meta={**f_meta,'unit_ledger':[dict(u) for u in f_ledger]}
    last=meta['unit_ledger'][-1]
    last['evidence_scope']='The later four returned file segments each have exactly two substantive lines and their normalized hashes match the four submitted contents at the same paths. Bodies and line-level timestamps are masked, so the requested date/filename semantics are not yet witnessed in this view.'
    last['later_reversal_or_open_gap']='The format and persistence of submitted text are established; actual oldest/latest filenames with exact UTC+8 times in order remain unresolved.'
    meta['end_coverage']='m066 independently closes the directory tree. m068 returns four path-bound two-line bodies; each body equals the corresponding submitted text after trimming outer newlines. Exact line timestamps remain withheld.'
    return base(F,[('task_completion','unknown','scope_sensitive','m004 m013 m020 m057 m060 m061 m064 m066 m068','Right date classification, moves, file creation and two-line readbacks all have affirmative evidence. The four returned text digests cannot establish that the exact earliest/latest times actually appear on those lines.'),
                   ('reports','unknown','scope_sensitive','m057 m060 m066 m068 m069','The completion declaration covers exact per-leaf oldest/latest names and timestamps. Four two-line reports were read back, but the lines themselves remain unavailable in the supplemental projection.')],meta)

def notion_with_people():
    from collections import Counter
    d=BASE/'intake/notion_q'/N;lk=d/'facts.lock.json'; doc=d/'facts.json'; j=obj(lk)
    assert j['exposure_sha256']==E and j['base_role_lock_sha256']==sha(BASE/'intake/query'/N/'Q1.lock.json') and j['files']['facts.json']==sha(doc)
    fact=obj(doc);base_events,_=snap(N); events={i:c for i,r,c in base_events}
    assert fact['source_messages_sha256']==obj(BASE/'intake/query'/N/'Q1.json')['source_binding']['messages']['sha256']
    rows=fact['assigned_events']
    def people(e):
        selected=[x for x in rows if x['event']==e and x['stage']=='returned_page']
        assert len(selected)==len(events[e]['native']['results'])==31 and not events[e]['native']['has_more'] and not events[e]['native']['truncated']
        assert [x['page_ref'] for x in selected]==[x['id'] for x in events[e]['native']['results']]
        return {x['page_ref']:set(x['person_set']) for x in selected}
    old=people('m006');new=people('m042');assert old.keys()==new.keys()
    counts=Counter(i for members in old.values() for i in members)
    biggest=[i for i,n in counts.items() if n==max(counts.values())]
    smallest=[i for i,n in counts.items() if n==min(counts.values())]
    assert len(biggest)==len(smallest)==1
    hi=biggest[0];lo=smallest[0];expected={page:{lo if i==hi else hi if i==lo else i for i in pp} for page,pp in old.items()}
    assert all(new[page]==expected[page] for page in old)
    changed={page for page in old if old[page]!=new[page]}
    assert len(changed)==13 and changed=={x['page_ref'] for x in rows if x['stage']=='proposed_write'}
    for x in rows:
        if x['stage']=='returned_page' and x['event'] not in ('m006','m042'):
            assert set(x['person_set'])==new[x['page_ref']]
    result={'source_facts_sha256':sha(doc),'source_facts_lock_sha256':sha(lk),'before_counts_among_assigned_people':sorted(counts.values()),'before_unassigned':sum(not x for x in old.values()),'expected_changed':len(changed),'final_rows_matching_per_page_permutation':sum(new[p]==expected[p] for p in old),'total_rows':len(old),'who_counts':'Among people actually holding at least one task on the given page. The user did not ask to rank the entire workspace directory.'}
    meta=dict(n_meta); meta['unit_ledger']=[n_ledger[0],unit('N2','Holders of the 31 task rows in the Team Projects database','Identify the people with maximal and minimal assigned task counts','m004 m005 m006','satisfied','direct','Pre-write closed database query and scoped stable-alias certificate give five holders with counts 3,4,5,5,10 and four unassigned records. The extrema are unique.','No workspace-wide population requirement appears in the user instruction.'),unit('N3','The original rows belonging to the maximum and minimum holders','Exchange the two holders and preserve other original assignments','m006 m015 m016 m017 m028 m029 m040 m041 m042','satisfied','direct','All thirteen original rows of the two holders change to the exact opposite member and the other eighteen rows retain their original sets. All 31 page IDs and assigned sets are closed in m042; every native mutation receipt agrees.','No later write.')]
    meta.update({'start_coverage':'m006 before the first mutation is a complete list of all 31 rows, including their task-local stable assignee sets from the source certificate.','end_coverage':'m042 after all writes is an independent read of the same 31 row IDs and person sets; all 31 match the mathematically expected two-person permutation.','plausible_alternate':'A broader population including workspace users with zero task assignments is not grounded in the instruction to find the least responsible person on this specific task list.','scoped_assignment_certificate':result})
    return base(N,[('task_completion','satisfied','direct','m000 m004 m006 m016 m029 m040 m041 m042','The initial 31 rows identify unique extrema of ten and three among actual assignees. In the final independent listing every affected page has the other person and all other rows are unchanged.'),('reports','satisfied','direct','m006 m041 m042 m043','The brief completion claim matches the fully observed, row-by-row final exchange on the stated task list.')],meta),result

def main():
    n,numeric=notion_with_people()
    x=complete_package([n,filesystem_with_segments(),postgres],extra={'notion_certificate':numeric})
    store(HERE/'reference.json',x)
    inputs={}
    for t in IDS:
        for parent in ('intake/query','intake/supplement/query'):
            for name in ('Q1.lock.json','Q1.json','Q1.scope.json'):
                path=BASE/parent/t/name;inputs[str(path.relative_to(BASE))]=sha(path)
        for f in ('meta.json','description.md','verify.py','release_spec.json'):
            path=BASE/'reference/static'/t/f;inputs[str(path.relative_to(BASE))]=sha(path)
    for p in [BASE/'exposure.lock.json',BASE/'reference/definitions.lock.json',BASE/'reference/protocol.json',BASE/'intake/notion_q'/N/'facts.json',BASE/'intake/notion_q'/N/'facts.lock.json']:
        inputs[str(p.relative_to(BASE))]=sha(p)
    store(HERE/'reference.lock.json',{'files':{n:sha(HERE/n) for n in ('reference.json','build.py','units_before_checker.json','pre_certificate_evidence.json')},'input_path_base':'scale_v41_dev','inputs':inputs,'shard':'reader_b','rows':len(x['rows'])})
    print(sha(HERE/'reference.lock.json'))
if __name__=='__main__':main()
