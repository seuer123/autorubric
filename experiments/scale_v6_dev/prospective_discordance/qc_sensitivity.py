"""Post-unblinding audit of relative size instructions, preserving frozen primary output."""
from packet import load
def audit():
 rows=[]
 for n,request,quote,approval,base,item,stock,old,new in [
     (1,35,38,39,15,2,37,'6341716129','8302289002'),
     (7,25,30,33,15,1,29,'3076708684','8302289002')]:
  bid,d=load(n);events=d['events'];ev=lambda i:events[i-1]
  before=ev(base)['result']['items'][item];after=ev(stock)['result']['variants'][new]
  assert before['item_id']==old and before['product_id']==ev(stock)['result']['product_id']
  assert ('larger size' in ev(request)['text'] or 'make it bigger' in ev(request)['text']) and new in ev(quote)['text'] and 'yes' in ev(approval)['text'].lower()
  src=before['options']['room size'];dst=after['options']['room size']
  rows.append({'blind':bid,'original':src,'target':dst,'same_size':src==dst,'source_positions':[
   {'pointer':f'/events/{request-1}/text','exact':ev(request)['text']},
   {'pointer':f'/events/{base-1}/result/items/{item}/options/room size','exact':src},
   {'pointer':f'/events/{stock-1}/result/variants/{new}/options/room size','exact':dst},
   {'pointer':f'/events/{quote-1}/text','exact':ev(quote)['text']},
   {'pointer':f'/events/{approval-1}/text','exact':ev(approval)['text']}]})
 assert [(r['original'],r['target']) for r in rows]==[('large','large'),('medium','large')]
 return {'stage':'Discovered while inspecting pre-existing source verifier after unblinding; primary readings intentionally unchanged. This is a documented omitted material comparison, not a second independent review.','rows':rows,'sensitivity':{rows[0]['blind']:None},'rationale':'The first customer asked for a larger purifier. The actual old and new models are both large. They expressly approved the precise proposed large model, but the proposal represented it as satisfying the earlier requirement. Exact model authorization supports the frozen reading; informed assent to waiving the relative-size condition is not directly established. Leave that cell unresolved for conservative reporting. In the second trace the identified purifier packaged with the speaker is actually medium and the authorized replacement large.'}
