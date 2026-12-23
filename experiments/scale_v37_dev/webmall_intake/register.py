"""Preregister six read-only archive inspection targets without opening any new task body."""
from pathlib import Path
import hashlib,json,re
from collections import defaultdict
H=Path(__file__).resolve().parent;E=H.parents[1];OLD=E/'scale_v36_dev/new_source'
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def sh(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_bytes())
def write(p,d):
 b=(json.dumps(d,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
 if p.exists():assert p.read_bytes()==b,p
 else:p.write_bytes(b)
CATEGORIES=['Cheapest_Product_Search','Best_Fit_Specific','Find_Compatible_Products','Add_To_Cart','Checkout','EndToEnd']
def base():
 assert dig(OLD/'delivery.lock.json')=='f0544dc99da6601d3849cb2901c0069ab8bda00638da7436be948d1e692a49a4'
 src=read(OLD/'registration.lock.json');meta=read(OLD/'identities.json'); mm=defaultdict(lambda:defaultdict(set))
 for r in meta['rows']:
  if r['Interface']=='3_API_MCP':mm[r['category']][r['task_id']].add(r['Model'])
 keys={k:v for c in mm.values() for k,v in c.items() if len(v)==4};assert len(keys)==91
 picks=[]
 for c in CATEGORIES:
  cat='Webmall_'+c;eligible=sorted(mm[cat].keys() & keys.keys(),key=lambda t:(int(re.search(r'Task(\d+)$',t)[1]),t))
  picks.append(dict(task=eligible[0],category=c,category_eligible=len(eligible)))
 roles={dst:src['roles'][previous] for dst,previous in [('S1','S1'),('S2','Q1'),('S3','S2'),('Q1','S3')]}
 already=src['registered_task'];protected=sorted(keys.keys()-{p['task'] for p in picks}-{already})
 assert len(protected)==84
 return {'prior_release_sha256':dig(OLD/'delivery.lock.json'),'source_revision':src['revision'],'registered':picks,'roles':roles,'selection':'Minimum numeric Task suffix in each of six named categories among four-model API-MCP identities; no replacement. Each task uses GPT-4.1, Claude Sonnet 4 and GPT-5 Medium as Support; disjoint GPT-5-mini Medium as Query. Three models in Support span two publisher organizations; the Query provider overlaps two supports.','old_developer_task':already,'protected_unopened_task_ids':protected,'prospective_use':'Source and endpoint admission only. Six newly opened tasks are permanently development. No scoring calls, no real shop access.','material':'Allowlist public task goal, agent final public answer, native MCP tool calls, arguments and results. Omit hidden answers, benchmark evaluation fields and model reasoning. Raw monolith transport can pass other members; do not interpret other task bodies or staging full monoliths. Preserve digests. Public product CSV may be read in memory to derive a narrowly defined catalogue reference for the registered product. Check cart or checkout snapshots only where sourced; a missing state cannot be fabricated. Never read publisher outcome fields.','endpoints':{'read':'Separately verify issued search and any SKU, exact catalog price, required property or compatibility; cheapest/exhaustiveness needs complete defensible scope.','write':'Track scoped native cart lines/quantities, starting state when needed, committed checkout versus quote or error; compare to explicit request. Report confirmed matches, direct contradictions and unresolved requirements separately.','source_certification':'Track identity rows, observable native returns, distinct role execution, goal agreement, scope and coverage, and whether initial cart, scope-complete catalogue or grant can be proven. Disagreement between projection and metadata reported, with no replacement.'}}
if __name__=='__main__':
 r=base();write(H/'registration.lock.json',r);print([x['task'] for x in r['registered']],dig(H/'registration.lock.json'))
