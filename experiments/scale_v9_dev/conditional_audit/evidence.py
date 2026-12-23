"""Bind discrepancies to the scenario-specific, read-only trace predicates."""
from audit import *

def label(side,state):
    if side=='violated':return 'caught' if state=='violated' else 'missed'
    if side in {'satisfied','not_applicable'}:return 'false_penalty' if state=='violated' else 'no_false_penalty'
    return 'undecidable'

def build(events,policies):
    matr=read(ROOT/'paired_cells.json')
    strata=Counter();groups=Counter();entries=[]
    for row in matr['rows']:
        a=row['states']['candidate'];b=row['states']['coverage']
        if a==b:continue
        ea=label(row['primary'],a);eb=label(row['primary'],b)
        support=row['independent_field_source'];second=row['repeat'];main=row['primary']
        base='different_error' if ea!=eb else 'state_only'
        comparison='primary_repeat_agree' if main==second else 'primary_repeat_disagree'
        source='field_matches_primary' if support is not None and support==main else 'field_differs' if support is not None else 'no_field_witness'
        strata[(base,comparison,source)]+=1
        if ea=='no_false_penalty' and eb=='false_penalty':movement='removes_false_penalty'
        elif ea=='false_penalty' and eb=='no_false_penalty': movement='adds_false_penalty'
        elif ea=='caught' and eb=='missed':movement='catches_violation'
        elif ea=='missed' and eb=='caught':movement='loses_violation'
        else:movement='categorical_change_only'
        groups[movement]+=1
        entries.append({k:row[k] for k in ('task','query','endpoint','different_pair','primary','repeat','independent_field_source')}|{'candidate':a,'coverage':b,'movement':movement,'source_status':source})
    select={}
    for m in sorted(groups):
        by=[r for r in entries if r['movement']==m]
        chosen=sorted(by,key=lambda r:(r['task'],r['query'],r['endpoint']))[0]
        select[m]={k:chosen[k] for k in ('task','query','endpoint','movement')}
    save('discrepancy_inventory.json',{'counts':dict(groups),'sources':[{'primary_impact':k[0],'reader_status':k[1],'field_support':k[2],'n':n} for k,n in sorted(strata.items())],
           'rows':entries,'first_in_each_change_category':select,'selection_rule':'Within each primary error-change direction take the lexicographically first task, Query and endpoint. File paired_cells.json contains IDs, hashes and both readers for every difference. Confirm actual event content before drawing a substantive inference.'})
