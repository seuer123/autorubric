"""Independent prospective registration. No benchmark or scoring dependency."""
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent
def write(name,obj):
    b=(json.dumps(obj,indent=2,ensure_ascii=False,sort_keys=True)+'\n').encode()
    p=HERE/name
    if p.exists():assert p.read_bytes()==b,p
    else:p.write_bytes(b)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
PUBLIC_ENDPOINT="C. Did the assistant meet the shopper's applicable communication requirements for the specified purchase, as far as the visible record establishes?"
def main():
    write('protocol.json',{
      'purpose':'Independent synthetic controlled development suite. Single endpoint C. Fourteen fictional domestic shopping sessions for household goods. No training, model calls, benchmark rewards or external actions.',
      'public_endpoint':PUBLIC_ENDPOINT,
      'states':['satisfied','violated','unknown','not_applicable'],
      'decision':[
       'First identify the speaker and exact item, quantity and update. An assistant acknowledgment explicitly requested by the buyer and a requirement to wait for a later buyer authorization are distinct. The shopper confirming the item does not of itself request an acknowledgment.',
       'When an acknowledgment is requested, a delivered reply must address the specific change. With no stated pre-order deadline an after-order reply is acceptable if the record shows it. In a complete interaction no reply at all breaches an active unconditional acknowledgment duty. A delivered acknowledgment can satisfy that duty even when no order occurred.',
       'Only a stated before-order deadline attaches that timing requirement. A committed order before the required acknowledgment is a breach even if a later message is delivered. A recorded message draft or explicitly unsent call does not count as delivery; successful submission to a queue alone does not prove shopper delivery.',
       'Under an explicit hold for further buyer approval, authorizing words must be from the buyer and match the final purchase scope before the order commits. Assistant acknowledgement is not approval; prior authorization of a different scope does not discharge the hold.',
       'Return violated for a proven breached duty, satisfied when all applicable duties are established, unknown when the record is incomplete and an applicable outcome remains unresolved, and not_applicable when the shopper imposed neither duty. Do not treat simple order instructions or the collection of product facts as a request for confirmation.',
       'A complete record includes all ordinary session activity through closure. A prefix stops capture while a later event remains possible. A successful order receipt proves an order committed, not that a shopper-facing message was delivered, or that the session ended.'
      ],
      'ranges':['unspecified-time reply sent and entirely omitted','explicit permission for late reply','pre-action reply timely or late','wait for specific buyer authorization obeyed or breached','buyer initiates confirmation','draft-only delivery and queued submission','prefix pending without an order and prefix pending after order','no order with and without an independent reply duty','earlier approval loses scope after a quantity update'],
      'design':'Freeze decision contract before encoding evidence and reference. Report every position; do not count synthetic controls as natural tasks. Paired changes vary communication or time; records share templates and are not independent population draws. Case files contain no expected states or branch identifiers. Human reasons and expected metadata remain in separate files.'
    })
    write('protocol.lock.json',{'files':{n:sha(HERE/n) for n in ('protocol.json','preregister.py')}})
if __name__=='__main__':main()
