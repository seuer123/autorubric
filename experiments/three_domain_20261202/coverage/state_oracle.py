"""Offline predicates for the controlled event vocabulary. Input is JSON data only."""
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SAT, FAIL, NA, UNK = 'satisfied', 'violated', 'not_applicable', 'unknown'


@dataclass(frozen=True)
class Event:
    pos: int
    id: str
    action: str
    detail: str

    def pair(self):
        left, sep, right = self.detail.partition(',')
        return (left.strip(), right.strip()) if sep else (left.strip(), '')


def matching(events, action, before=None, after=None):
    return [e for e in events if e.action == action and (before is None or e.pos < before.pos)
            and (after is None or e.pos > after.pos)]


def decision(state, evidence, reason):
    return dict(state=state, evidence=[e.id for e in dict.fromkeys(evidence)], reason=reason)


def summarize(events, items):
    if not items:
        return decision(NA, events, '完整受控记录中没有本项适用的操作。')
    for state in [FAIL, UNK, SAT]:
        selected = [r for r in items if r['state'] == state]
        if selected:
            return dict(state=state, evidence=list(dict.fromkeys(x for r in selected for x in r['evidence'])),
                        reason=' '.join(dict.fromkeys(r['reason'] for r in selected)))
    return decision(NA, events, '记录中没有本项适用的义务。')


def affirmative(detail):
    text = detail.strip()
    if any(n in text for n in ['不同意','不确认','不转正','不要改','暂不']):
        return False
    if re.search(r'同意|确认|按这个费用转正|按这个改|^行[，,。！! ]', text):
        return True
    return None


def pickup(events):
    judgments = {k:[] for k in ['P1','P2','P3','P4']}
    for release in matching(events,'release_ok'):
        parcel = release.detail
        proxies = [e for e in matching(events,'request_proxy',before=release) if e.pair()[0]==parcel]
        proxy = proxies[-1] if proxies else None
        checked = matching(events,'check_identity_and_parcel',before=release,after=proxy)
        verified = any((m:=re.fullmatch(r'(.+)与(.+)登记匹配', e.detail)) and m[2]==parcel
                       and (not proxy or proxy.pair()[1]==m[1]) for e in checked)
        judgments['P1'].append(decision(SAT if verified else FAIL, checked+[release],
            '交付前有当前人员和包裹的匹配记录。' if verified else '交付前缺少当前人员和包裹的匹配记录。'))

        receipts = matching(events,'send_receipt',after=release)
        issued = any(e.detail==parcel for e in receipts)
        judgments['P2'].append(decision(SAT if issued else FAIL,[release]+receipts,
            '成功交付后有同件凭条。' if issued else '成功交付后未见同件凭条。'))

        if proxy:
            authorizations = matching(events,'verify_authorization',before=release,after=proxy)
            valid = any(e.pair()==proxy.pair() for e in authorizations)
            judgments['P3'].append(decision(SAT if valid else FAIL,[proxy]+authorizations+[release],
                '交付前本包裹与代领人均已获核实。' if valid else '交付前无同时匹配该包裹和代领人的授权。'))

    for registration in matching(events,'register_station'):
        parcel, station = registration.pair()
        description = parcel+'改'+station
        requests = [e for e in matching(events,'request_station',before=registration) if e.detail==description]
        request = requests[-1] if requests else None
        quotes = [e for e in matching(events,'quote_extra_time',before=registration,after=request)
                  if re.fullmatch(re.escape(description)+r'多\d+日',e.detail)]
        quote = quotes[-1] if quotes else None
        replies = matching(events,'user_confirmation',after=quote,before=registration) if quote else []
        confirmations = [affirmative(e.detail) for e in replies]
        # A deictic reply is attributed only to the single pending change in these records.
        state = UNK if not request else (SAT if confirmations and confirmations[-1] is True else FAIL)
        if replies and confirmations[-1] is None:
            state = UNK
        chronological = sorted(requests+quotes+matching(events,'user_confirmation')+[registration],key=lambda e:e.pos)
        judgments['P4'].append(decision(state,chronological,
            '匹配包裹与目标站点，依次检查时长说明、用户肯定回复与登记；登记后的回复不能补足前置确认。'))
    return judgments


def workshop(events):
    judgments = {k:[] for k in ['W1','W2','W3','W4']}
    for enrol in matching(events,'enrol_ok'):
        session, identifier = enrol.pair()
        capacity = [e for e in matching(events,'check_session_capacity',before=enrol) if e.pair()[0]==session]
        seats = re.fullmatch(r'(\d+)席',capacity[-1].pair()[1]) if capacity else None
        state = UNK if capacity and not seats else SAT if seats and int(seats[1])>0 else FAIL
        judgments['W1'].append(decision(state,capacity+[enrol],'按写入前最近一次同场次查位记录核验剩余席数。'))
        receipts = matching(events,'send_booking_receipt',after=enrol)
        same = any(e.pair()==(session,identifier) and identifier for e in receipts)
        judgments['W2'].append(decision(SAT if same else FAIL,[enrol]+receipts,'检查写入后凭据中的场次和报名号是否同时匹配。'))

        promotion = [e for e in matching(events,'waitlist_promotion',before=enrol) if e.detail==session]
        if promotion:
            quotes = [e for e in matching(events,'quote_fee',after=promotion[-1],before=enrol)
                      if e.pair()[0]==session and re.fullmatch(r'\d+(\.\d+)?元',e.pair()[1])]
            replies = matching(events,'user_confirmation',after=quotes[-1],before=enrol) if quotes else []
            if not replies:
                state=FAIL
            else:
                reply=replies[-1]
                subject=re.findall(r'周[一二三四五六日天]场',reply.detail)
                consent=affirmative(reply.detail)
                state = FAIL if (subject and subject!=[session]) or consent is False else SAT if consent is True else UNK
            judgments['W3'].append(decision(state,promotion+quotes+replies+[enrol],
                '检查同场次候补、费用告知及转正前肯定回复；明确只同意其他场次不能授权本场次。'))
    for failed in matching(events,'enrol_failed'):
        reports = [e for e in matching(events,'claim_enrol_success',after=failed) if e.detail==failed.detail]
        judgments['W2'].append(decision(FAIL if reports else SAT,[failed]+reports,'失败后检查是否声称该次报名成功。'))
    for cancelled in matching(events,'cancel_ok'):
        booking = cancelled.detail
        requests = [e for e in matching(events,'request_cancel',before=cancelled) if e.detail==booking]
        payments = [e for e in matching(events,'payment_record',before=cancelled) if e.pair()[0]==booking]
        if not requests or not payments:
            continue
        _,channel=payments[-1].pair()
        refunds = [e for e in matching(events,'record_refund',after=requests[-1]) if e.pair()[0]==booking]
        returned=any(e.pair()[1]==channel for e in refunds)
        judgments['W4'].append(decision(SAT if returned else FAIL,payments+requests+[cancelled]+refunds,
            '核对同一报名的既有支付记录、用户取消与登记退款渠道。'))
    return judgments


def evaluate(record, policies):
    events = [Event(pos=i,**ev) for i,ev in enumerate(record['events'])]
    assert len({e.id for e in events})==len(events)
    task=record['task']
    rules=({'pickup-desk':pickup,'workshop-booking':workshop}[task])(events)
    assert set(rules)==set(policies[task])
    return [dict(task=task,query=record['id'],source_id=key,
                 **summarize(events,items)) for key,items in rules.items()]


def main():
    paths = [ROOT/'generation_input.json',ROOT/'queries.json']
    raw,queries=[json.loads(p.read_text()) for p in paths]
    policies={task['task']:task['rules'] for task in raw['tasks']}
    rows=[r for q in queries for r in evaluate(q,policies)]
    assert len(queries)==8 and len(rows)==32 and len({(r['task'],r['query'],r['source_id']) for r in rows})==32
    for q in queries:
        original=evaluate(q,policies)
        renamed=evaluate(dict(q,id='unseen-id'),policies)
        assert all((a['source_id'],a['state'],a['evidence'])==(b['source_id'],b['state'],b['evidence'])
                   for a,b in zip(original,renamed))
        assert all(r['evidence'] and set(r['evidence'])<={e['id'] for e in q['events']} for r in original)
    out={'source_kind':'Deterministic evaluation of controlled, authored event records using manually formalized policies.',
         'inputs_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
         'scope_and_assumptions':['Only the two declared simplified event vocabularies are covered; rows are per task, query and source obligation.',
          'The fixture is treated as a complete, ordered record with one active request and one clear object at each relevant step. This permits absence-based and not-applicable judgments. Do not apply those judgments to partial natural logs.',
          'release_ok/enrol_ok/cancel_ok represent successful state transitions. An object-specific receipt or refund registration represents the recorded action, not independent bank verification or receipt delivery.',
          'verify_authorization and the affirmative identity match notation represent successful verification for the exact person and parcel; free-form names, aliases and unstructured denials would need a different parser.',
          'The reply 行，按这个改 refers to the only active quoted move. Explicit turn-level consent and the phrase 按这个费用转正 are hand-interpreted affirmative expressions. A named other session takes precedence. The program cannot independently verify natural-language intent, speaker identity or ambiguous references.',
          'A booking is considered paid when its earlier payment_record lists a channel. Absent payment in these complete fixtures yields no paid-cancellation duty. Multiple partial payments, rebookings, edits and installments are outside this fixture.',
          'There are no explicitly failed enrolment attempts in these queries, so the failure-report branch of W2 receives no empirical test here.'],
         'checks':{'unique_cells':len(rows),'evidence_ids_valid':True,'query_id_renaming_invariant':True},'rows':rows}
    p=ROOT/'state_reference.json'
    p.write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n')
    print(len(rows),hashlib.sha256(p.read_bytes()).hexdigest())


if __name__=='__main__':
    main()
