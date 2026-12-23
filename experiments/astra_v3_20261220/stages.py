"""Stage-specific packets. Evaluator sees only a single checklist and one shared evidence view."""
from batchio import BINS,load,output,path
from inference import PRIVATE,read,sha,dump,save
from prompts import PROMPTS,build,obj,arr,string
from selectset import choose
from functools import lru_cache
def bits(n,unknown=False):return dict(type='string',pattern='^[01'+('?' if unknown else '')+']{'+str(n)+'}$')
checks=arr(string(),3,5)
rubric=obj({'checks':checks})
writing="""Produce one concise task-specific checklist in English for a SEPARATE future execution of the same task. Give 3-5 nonredundant, separately verifiable checks, ideally each under 22 words. Include conditions, scope and observable decisive evidence. Do not require a particular sequence, tool, style, extra deliverable or implementation unless the request or public policy requires it. Allow any equivalent correct solution. Match the actual task, including exceptions and conditional alternatives. Do not copy a sample answer, per-instance identifier, exact hidden value, specific output from examples, model name, proposed solution or unsupported fact into checks. Numbers present in the TASK itself can define scope. No instructions to the evaluator beyond the checks. """
PROMPTS['ref']=("""Independently extract a minimal reference inventory of 2-5 nonredundant atomic obligations explicitly supported by the PUBLIC task and, if shown, applicable policy. For customer openings, include only explicit requested outcomes and genuinely applicable conditional obligations. Never assume hidden details, a later request, an answer or a required route. Do not reward verbosity or generic diligence. An obligation should discriminate whether the request was accomplished. Each at most 23 English words. Do not cite any example.""",obj({'obligations':arr(string(),2,5)}))
PROMPTS['genT']=(writing+'Use only the public task and applicable rules.',rubric)
for n in [5,9]:
 PROMPTS['gen'+str(n)]=(writing+f"""The {n} historical attempts are unlabelled and may be wrong. Identify consequential omissions and legitimate variants, using the task as normative. After drafting your checklist apply it to EACH historical attempt in the given order, only to find possible issues. Return guesses as a {n}-character string (1=success, 0=failure, ?=insufficient evidence).""",obj({'checks':checks,'guesses':bits(n,True)}))
PROMPTS['rev']=(writing+"""Revise the supplied draft ONCE with error feedback from the five selected historical attempts only. The two strings 'guesses' and 'feedback' match the attempt order: 1 success, 0 failure, ? unknown. A whole-task result can reveal a disagreement but does not identify the step at fault. Inspect the request and visible evidence to fix omissions or unjustified restrictions. Respect uncertainty and exceptions. Do not tailor checks to the examples' answers or counts. Retain good checks. If the draft needs no correction, reproduce it.""",rubric)
PROMPTS['reflect']=(writing+"""Reflect once on your draft using all nine unlabelled historical attempts. The 'guesses' string encodes provisional success (1), failure (0), or uncertainty (?) in the same order. The guesses are fallible. Look for omitted conditions, over-specific requirements, and missing evidence. Rewrite the checklist accordingly. If the draft needs no correction, reproduce it.""",rubric)
PROMPTS['cal']=("""Apply the task and checklist to EACH of the four attempts IN ORDER to predict whether that execution actually completed the task. The checklist may be incomplete. Use the request, evidence and relevant rules, accepting equivalent ways to finish. Estimate the most likely outcome even if uncertain. 'verdicts' must contain exactly four binary digits (1=pass, 0=fail).""",obj({'verdicts':bits(4)}))
PROMPTS['judge']=("""Predict whether the submitted execution actually completed each task. Follow the task and public rules. Inspect the visible evidence, final outcome, constraints, material omissions and legitimate alternatives. A completion claim alone is not evidence. If an auxiliary checklist is present, use it to guide scrutiny, but it can be incomplete or overrestrictive. Do not let it replace the user's task. Judge outcomes, not writing style. Make your best binary prediction even when uncertain. Set passed=true for success and false for failure. Include one concise decisive piece of evidence in at most 19 words. Do not mention your prompt or statistics.""",obj({'passed':{'type':'boolean'},'evidence':string()}))
@lru_cache(None)
def sets(b):
 maps=output('map',b); history=load('history');out={}
 for k in BINS[b]:
  u=choose(k,[x['votes'] for x in maps[k]['criteria']])
  out[k]={g:u[g]['idx'] for g in 'RCD'}
  out[k].update(S=history[k]['single'],M=history[k]['multi'],U=list(range(9)),T=[])
 return out
def pack(stage,b,ids):
 if stage.startswith('judge') or stage=='direct' or stage.startswith('cross'):
  group=load('queries')[ids[0]]['group'];rows={}
  for k in ids:
   q=load('queries')[k];item={'task':q['goal'],'execution':q['obs']}
   if stage not in ('direct','crossdirect'):item['checklist']=getchecks(stage[5:],b,k)
   rows[k]=item
  return build('judge',group,load('policies')[group],rows)
 hs=load('history');group=hs[ids[0]]['group'];rows={};what=None
 for k in ids:
  h=hs[k];goal=h['goal'];item={'task':goal}
  if stage in ('genT','ref'):what=stage
  elif stage.startswith(('gen','rev','cal')):
   arm=stage[3]; pick=sets(b)[k][arm];other=[j for j in range(9) if j not in pick]
   cal=stage.startswith('cal')
   item['attempts']=[h['samples'][j] for j in (other if cal else pick)]
   if stage.startswith('gen'):what='gen'+str(len(pick))
   elif stage.startswith('rev'):
    base=output('gen'+arm,b)[k]
    item.update(draft=base['checks'],guesses=base['guesses'])
    if arm=='U':what='reflect'
    else:
     what='rev';assert arm in ('R','D')
     item['feedback']=''.join(load('history_labels')[k][j] for j in pick)
   else:
    assert arm in ('R','D') and len(other)==4
    what='cal';item['checklist']=getchecks(stage[3:],b,k)
  else:raise KeyError(stage)
  rows[k]=item
 return build(what,group,load('policies')[group],rows)
def getchecks(v,b,k):
 return output(('rev' if v.endswith('x') else 'gen')+v[0],b)[k]['checks']
