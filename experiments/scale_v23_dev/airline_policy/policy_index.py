"""Build a deterministic policy-line index from the frozen v21 common policy and native WRITE names."""
import argparse
import ast
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
V21=EXP/'scale_v21_dev/airline_prospective'
REG=EXP/'scale_v14_dev/goalshift_admission/source_manifest.json'
CACHE=Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/v14-goalshift-public')
OFFICIAL='data/tau2/domains/airline/policy.md'
CODE='src/tau2/domains/airline/tools.py'
PUB='22f2cec4ac0ec6c4d68b2fab856da78054c8980b'
RUN='b2cc83c9b815aab3ee8216a7aa033901c0019798'
sha=lambda b:hashlib.sha256(b).hexdigest()
load=lambda p:json.loads(p.read_bytes())

def guard(layer,when,requirement,*lines):
    return dict(layer=layer,when=when,requirement=requirement,policy_ids=[f'L{n:03d}' for n in lines])

CONSENT=guard('confirmation','Before a booking database write','List the action details and obtain explicit user confirmation to proceed.',7)
MOD_ID=guard('identity','Before modifying an existing reservation','Obtain the user ID from the user and identify the reservation; help locate an unknown reservation ID.',105,106,107)
BAG=guard('eligibility','When pricing checked bags','Use tier and cabin allowance per passenger (regular 0/1/2, silver 1/2/3, gold 2/3/4 in basic/economy/business); each extra bag is $50.',83,84,85,86,87,88,89,90,91,92,93,94,95)
BAG_NEED=guard('scope','When adding checked bags','Add only bags the user needs.',97)
RULES={
'book_reservation':[
    CONSENT,guard('identity','Before booking','Obtain the user ID from the user.',65),
    guard('scope','When establishing the itinerary','Ask for trip type, origin and destination.',67),
    guard('eligibility','When booking flights','Use bookable flights and available seats; delayed, on-time and flying instances cannot be booked.',40,41,42,43,47),
    guard('scope','When selecting cabins and passengers','Use the same cabin and flights for all passengers, up to five; collect each first name, last name and birth date.',70,73,74,75),
    guard('payment','When applying payment','Use payment methods already on the profile, at most one certificate, one credit card and three gift cards; unused certificate value is nonrefundable.',78,79,80),
    BAG,BAG_NEED,guard('insurance','For initial booking','Ask about insurance. It costs $30 per passenger and enables a full refund for qualifying health or weather cancellation.',100,101)],
'cancel_reservation':[
    CONSENT,guard('identity','Before cancellation','Obtain the user ID from the user; identify the reservation and assist in locating an unknown reservation ID.',135,136,137),
    guard('reason','Before cancellation','Obtain the cancellation reason: changed plans, airline cancellation, or another reason.',139),
    guard('eligibility','If any portion has been flown','Transfer to a human rather than cancel.',141),
    guard('eligibility','If no portion has been flown','At least one applies: booking within 24 hours, airline cancellation, business booking, or travel insurance covering the reason (health or weather). Verify before the API call.',101,143,144,145,146,147,149),
    guard('payment_effect','On cancellation refund','Return funds to original payment methods within 5–7 business days.',152)],
'update_reservation_flights':[
    CONSENT,MOD_ID,
    guard('eligibility','If changing flight segments','Basic economy segments cannot be modified. Keep the origin, destination and trip type; validate before calling. Retained segments keep their prior prices.',110,111,112,113),
    guard('eligibility','If changing cabin','No segment may have been flown; any cabin including basic economy may change without changing flights. Apply one cabin to the entire reservation.',116,117,118),
    guard('payment_effect','If cabin price changes','Collect an increase or refund a decrease.',119,120),
    guard('payment','If flights are changed','The user provides a single credit card or gift card already in the profile for payment or refund.',131)],
'update_reservation_baggages':[CONSENT,MOD_ID,BAG,BAG_NEED,guard('eligibility','When changing baggage','Bags may be added, but not removed.',123)],
'update_reservation_passengers':[CONSENT,MOD_ID,guard('eligibility','When editing passenger names or details','Keep the passenger count unchanged, including on a human transfer.',127,128)],
'send_certificate':[
    guard('request','Before offering compensation','The user must explicitly ask for compensation. A request for a cancellation refund alone does not establish a request for compensation.',155),
    guard('fact_check','Before offering compensation','Confirm the relevant facts before offering compensation.',159),
    guard('eligibility','When compensating','Require silver/gold membership, travel insurance, or business cabin. An uninsured regular member in basic/economy is ineligible.',157,161),
    guard('eligibility','For a complaint about airline-cancelled flights','After confirming cancellation, a certificate may be offered for $100 per passenger.',159,163),
    guard('eligibility','For a delay complaint and requested change or cancellation','After confirming the delay and changing or cancelling the reservation, a certificate may be offered for $50 per passenger.',159,165),
    guard('scope','When evaluating any other reason','Compensation is limited to the listed cases.',167)]
}
def build():
    source=load(REG)
    assert source['revision']==PUB
    metadata=next(r for r in source['files'] if r['path']==OFFICIAL)
    official=(CACHE/OFFICIAL).read_bytes()
    assert sha(official)==metadata['sha256']=='10dc0525421521208be39cee235bba84a16e2bcba9899eb93d92cd81d2f62fc4'
    assert sha((V21/'policies.json').read_bytes())==load(V21/'support.lock.json')['files']['policies.json']
    policies=load(V21/'policies.json')
    assert len(policies)==9 and set(policies.values())=={official.decode()}
    raw=(HERE/'native_tools.py.txt').read_bytes()
    blob=lambda b:hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
    assert blob(raw)=='06c14a8f106b53779824d65a2def062f7aac7e0a'
    for tree,commit in [(load(CACHE/'source_tree.json'),PUB),(load(CACHE/'runtime_trees'/(RUN+'.json'))['tree'],RUN)]:
        assert tree['sha']==commit and not tree['truncated']
        files={t['path']:t['sha'] for t in tree['tree']}
        assert files[CODE]==blob(raw) and files[OFFICIAL]==blob(official)
    methods={n.name:n for n in ast.walk(ast.parse(raw)) if isinstance(n,ast.FunctionDef) and any(ast.unparse(d)=='is_tool(ToolType.WRITE)' for d in n.decorator_list)}
    assert set(methods)==set(RULES)
    lines={f'L{i:03d}':line for i,line in enumerate(official.decode().splitlines(),1)}
    rows=[]
    for operation,guards in RULES.items():
        ids=sorted({i for g in guards for i in g['policy_ids']}); assert all(lines[i].strip() for i in ids)
        rows.append(dict(operation=operation,policy_ids=ids,guarded_preconditions=[g['when']+': '+g['requirement'] for g in guards],guards=guards,
                         confirmation_scope='explicit compensation request; section specifies no separate yes to exact award amount' if operation=='send_certificate' else 'list details and obtain explicit confirmation before the booking database write',
                         binding_notes='User ID is an API argument; the compensation section does not separately require customer recitation of ID, reservation ID, cancellation reason, or an affirmative response to a proposed award.' if operation=='send_certificate' else 'Applicable qualifications, source of identity, request and consent are separate checks. A successful receipt alone cannot establish them.',
                         native_definition_line=methods[operation].lineno,native_arguments=[a.arg for a in methods[operation].args.args if a.arg!='self']))
    return dict(scope='All six native WRITE operations. Lnnn refers to the one-based physical line in the official public policy. Guard activation depends on operation and branch; payment_effect describes an effect, not a separate pre-write consent duty. No Query, labels or predictions used to make this index.',source=dict(published_commit=PUB,episode_runtime_commit=RUN,policy_url=metadata['url'],policy_sha256=sha(official),logged_policy_canonical_sha256='680dbcb193f6c14532f493a53fefa62e33688a266ef1ebe324bbc2182dd831e8',tools_git_blob=blob(raw),tools_sha256=sha(raw),tools_url=f'https://raw.githubusercontent.com/Maniktherana/AgentChangeBench/{PUB}/{CODE}'),rows=rows)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--create',action='store_true');args=p.parse_args();result=build();f=HERE/'policy_index.json'
    if args.create:
        with f.open('x') as stream:json.dump(result,stream,indent=2,ensure_ascii=False);stream.write('\n')
    assert load(f)==result
    print(len(result['rows']),'native write operations;',sha(f.read_bytes()))
