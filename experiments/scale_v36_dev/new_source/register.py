"""Freeze a single ordinary read-only goal prior to inspecting any run body."""
from inventory import *
from collections import defaultdict,Counter
TR=json.loads((H/'tree.json').read_bytes());src='results/all_results.csv';b=read_web(BASE+src);assert gitsha(b)==TR['paths'][src]['git_blob']
table=csv.reader(io.StringIO(b.decode('utf-8-sig')));head=next(table);fields=['Interface','Model','task_type','category','task_id'];ix=[head.index(k) for k in fields]
public=[dict(zip(fields,(r[i] for i in ix))) for r in table];save('identities.json',{'source_path':src,'sha256':sha(b),'rows':public})
runs=defaultdict(set);categories=defaultdict(set);cat='Webmall_Single_Product_Search'
for r in public:
 if r['Interface']=='3_API_MCP':runs[r['task_id']].add(r['Model']);categories[r['category']].add(r['task_id'])
eligible={t for t,models in runs.items() if len(models)==4}
selected=min(eligible & categories[cat],key=lambda t:int(re.search(r'Task(\d+)$',t)[1]));assert selected.endswith('_Task1')
paths={'S1':('1_GPT-4.1','results/mcp/gpt4.1/hybrid_execution_history_20250725_104451.json'),'S2':('2_GPT-5-Medium','results/mcp/gpt-5-medium/hybrid_execution_history_20251010_173023.json'),'S3':('3_GPT-5-mini-Medium','results/mcp/gpt-5-mini-medium/hybrid_execution_history_20251014_210040.json'),'Q1':('4_Claude Sonnet 4','results/mcp/sonnet/hybrid_execution_history_20250725_144242.json')}
assert {v[0] for v in paths.values()}==runs[selected]
out={'revision':REV,'interface':'API-MCP','tasks':len(runs),'tasks_with_four_reported_model_ids':len(eligible),'categories':{k:len(v&eligible) for k,v in categories.items()},'metadata_sha256':sha((H/'identities.json').read_bytes()),'registered_task':selected,'rule':'Lowest numerical task number within the public read-only single product search category with four published MCP model identities. No replacement. Do not examine any other run body or expected result. This source witness is developer exposed.','roles':{r:{'model':m,'path':p,**TR['paths'][p]} for r,(m,p) in paths.items()},'protocol':'Inspect only the matching task header, native search tool call/return and public goal through field allowlisting, including evidence with product IDs and store provenance if available. Never read metrics or stored gold results; no inference, contact, ordering, browsing stores or commands. Treat any unbound outcome or snapshot as unknown. Count the fixture identities and task categories separately from independent families.'}
save('registration.lock.json',out);print(selected,len(eligible),out['categories'],sha((H/'registration.lock.json').read_bytes()))
