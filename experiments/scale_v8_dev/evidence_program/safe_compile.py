"""Compile only from recognized unconditional grammar; an unparsed exception grants no rule."""
import re
from program import compile_program,policy_rules
def normalized(text):return ' '.join(text.lower().lstrip('- ').split()).rstrip('.')
def keep(p):
 s=normalized(p['text']);base,c,f=policy_rules([p])
 if c:
  return bool(re.fullmatch(r'before taking (?:any actions that update the booking database|consequential actions that update the database) \([a-z, ]+\), you (?:must|have to) list the action details? and obtain explicit user confirmation \(yes\) to proceed',s)) and not re.search(r'\b(?:except|unless|without|excluding|not)\b',s)
 if f:return bool(re.match(r'^you should not (?:make up|provide any information)',s)) and not re.search(r'\b(?:except|unless)\b',s)
 for x in base:
  code=x['opcode']
  if code=='necessary_state':return bool(re.fullmatch(r"an order can only be (?:returned|exchanged|cancelled|canceled|modified) if its status is '[a-z ]+'(?:, and you should check its status before taking the action)?(?:\. in particular, remember to remind the customer to confirm they have provided all items to be exchanged)?",s))
  if code=='authorized_refund_route':
   return any(re.fullmatch(pat,s) for pat in [r'the refund must either go to the original payment method, or an existing gift card',r'the refund will go to original payment methods?(?: in \d+ to \d+ business days)?',r"after user confirmation, the order status will be changed to 'cancelled', and the total will be refunded via the original payment method immediately if it is gift card, otherwise in \d+ to \d+ business days"])
  if code=='individual_option_exception':return bool(re.fullmatch(r'for a pending order, each item can be modified to an available new item of the same product but of different product option(?:\. there cannot be any change of product types, e\.g\. modify shirt to shoe)?',s))
 return False
def compile_checked(policy,endpoints,selected=(),cross=False):
 return compile_program([p for p in policy if keep(p)],endpoints,selected,cross)
