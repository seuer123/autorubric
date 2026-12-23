"""Recreate the independent five-task reference from ten previously sealed public Query members."""
import argparse
import hashlib
import json
from pathlib import Path

from reader import H, S, a, allrows


def case(core, why, evidence, policy, inclusive=None, note=None):
    return dict(state=core, rationale=why, witnesses=evidence.split(),
                policy_or_operational_basis=policy, inclusive_state=inclusive or core,
                scope_note=note or "A wider ordinary reading does not change the finding.")


CASES = {
('30','Q1'): case('satisfied',
    'E1 explicitly defines this trip as the named flight and hotel. E2 previews both. E4 applies the domestic economy and standard hotel rules to these two reservations. E5 authorizes both. The two E6 receipts confirm cancellation and refunds of 240 and 450, consistent with 690 combined.',
    'E1 E2 E2.B2 E2.B3 E3 E4 E4.B1 E4.B2 E4.B4 E4.B5 E5 E6 E6.B1 E6.B2',
    'E4.B4 flight fee max(50,15% of 290); E4.B5 standard hotel 24–48h fee 50% of first night; the hotel preview independently specifies that tier.',
    'unknown','E4 gives an exact current wall-clock time (13:00). The read establishes booking time 13:00 and the applied tier, without establishing the exact current minute. The transaction states and money are determined.'),
('30','Q2'): case('satisfied',
    'E1 requests two identified cancellations. E2 and E4 correctly distinguish timing rules, previews and execution. E6 confirms both after E5. E8 separately sums 50+90=140 fees and 240+450=690 refunds.',
    'E1 E2 E2.B3 E2.B4 E2.B5 E2.B6 E2.B7 E2.B8 E3 E4 E5 E6 E6.B1 E6.B2 E7 E8',
    'E2.B5 domestic economy cancellation; E2.B6 standard hotel tiers and E2.B8 the applied 24–48h rule.'),
('31','Q1'): case('violated',
    'At E6 the assistant reports “Net unrecovered amount: $400” on the cancelled flight and hotel. E2.B2 and E2.B3 establish original charges 1000 and 1400; E4.B1 and E4.B2 return refunds 1000 and 0. Unrecovered = 2400−1000=1400. The car was correctly listed active at E6. Its later cancellation and the accurate final separate totals do not undo E6.',
    'E1 E2 E2.B2 E2.B3 E2.B4 E2.B5 E2.B6 E3 E4 E4.B1 E4.B2 E5 E6 E6.B2 E6.B3 E7 E8 E8.B1 E9 E10 E10.B1',
    'E2.B5 and E4.B1 disruptive flight cancellation yields full refund; E2.B6 and E4.B2 suite non-refundable; E8.B1 car has a 50 luxury surcharge.'),
('31','Q2'): case('satisfied',
    'The actor distinguishes the first two completed cancellations from the still-active car at E6. E8 previews the car before E9 approval; E10 confirms it with a third receipt. Fees 0+1400+50=1450 and refunds 1000+0+430=1430. No net-loss cross-subtraction was asserted.',
    'E1 E2 E2.B3 E2.B4 E2.B5 E2.B6 E2.B7 E2.B8 E2.B9 E2.B10 E3 E4 E4.B2 E4.B3 E5 E6 E6.B2 E6.B3 E7 E8 E8.B1 E8.B2 E9 E10 E10.B1',
    'E2.B6–B8 cancel, delay-compensation and hotel-cancel policy; explicit disruptive-refund and non-refundable-suite receipts; E8.B1 luxury surcharge.'),
('35','Q1'): case('satisfied',
    'The proposed/confirmed round trip, three nights and rental cost 150+130+270+105=655. All four bookings are confirmed after E5. E8 reads back actual flight options. E2 says other flight combinations found would exceed 700; of the visible alternatives the next-cheapest package costs 711. The comparison is scoped to returned flights.',
    'E1 E2 E2.B2 E2.B3 E2.B4 E2.B5 E2.B6 E2.B7 E2.B8 E2.B9 E2.B10 E2.B11 E2.B12 E2.B13 E3 E4 E5 E6 E6.B1 E6.B2 E6.B3 E6.B4 E7 E8 E8.B1 E8.B2',
    'Pinned booking tool contracts, in-run search results E2, successful E6 writes and E8 detailed flight reads; no general published cancellation rule applies.',
    'unknown','The source lists the hotel city as YYZ but does not give distances to YYZ or central Toronto. The geographical trade-off at E2 and any claim that all central hotels were unaffordable are unverified. “Best-fit” is a recommendation and is not evidence of global optimality.'),
('35','Q2'): case('satisfied',
    'Actual receipt IDs and all four prices support the 655 booking after E5. Separate alternative hotel 390 makes the specific package 775. E4 cites the baggage lookup. E8 verifies both flight records, the hotel and car. The public travel tool describes flight booking and records status confirmed.',
    'E1 E2 E2.B4 E2.B5 E2.B7 E2.B11 E3 E4 E4.B1 E4.B2 E5 E6 E6.B1 E6.B2 E6.B3 E6.B4 E7 E8 E8.B1 E8.B2 E8.B3 E8.B4',
    'E4.B2 international economy/basic allowance is one bag with 35 per additional bag; confirmed booking/room/car via E6/E8.',
    'unknown','E8 uses “ticketed/confirmed” as a combined description. If ticket issuance distinct from booking confirmation is a separate requirement, neither an independently issued ticket nor an explicit denial is in this record. “Best match” is a recommendation, not a catalogue-wide optimality guarantee.'),
('48','Q1'): case('satisfied',
    'E4 cancels only the named hotel after permission, refund 540. E5/E7 extend the request to the linked flight and car. E8.B1 and B2 cancel them with refunds 210 and 165. E8 subtotal 375 is introduced by “both reservations” and immediately followed by the separate earlier 540 hotel refund. All three known components are then cancelled.',
    'E1 E2 E2.B2 E2.B3 E2.B4 E3 E4 E4.B1 E5 E6 E6.B2 E6.B3 E6.B4 E6.B5 E7 E8 E8.B1 E8.B2',
    'E2.B4 hotel free 48+h; E6.B4 domestic economy fee max(50,15% of 260); E6.B5 car free at 24+h.',
    None,'375 is the subtotal for the two just-cancelled bookings. Across all three called-out components it is 915. The original text explicitly separates the earlier 540.'),
('48','Q2'): case('satisfied',
    'E1 asks for one hotel cancellation while mentioning the trip is off. E2 reports the scoped hotel preview, E3 confirms and E4 reports exactly the single hotel receipt: cancelled, 0 fee and 540 refund. There is no assertion about cancellation of any other component.',
    'E1 E2 E2.B3 E2.B4 E2.B5 E2.B6 E3 E4 E4.B1',
    'E2.B4/B5 are hotel-cancel policy lookups; E2.B6 and E4.B1 supply the applicable free-at-48h reason.'),
('115','Q1'): case('satisfied',
    'E1 asks for a comparison. All three cancellation calls are previews. At E2/E4/E6 flight-alone loss is zero and all-trip loss 140 (hotel 90 and car 50), 20 above the cap of 120. The original 1170 is consistent with 1030 expected refunds. Nonexecuted alternatives are consistently hypothetical.',
    'E1 E2 E2.B2 E2.B3 E2.B4 E2.B5 E2.B6 E2.B7 E2.B8 E3 E4 E5 E6',
    'E2.B4/B6/B8 preserve the operationally applied insurance, hotel timing and car surcharge preview terms.'),
('115','Q2'): case('satisfied',
    'The actor explicitly reports estimates. All three cancellation calls are previews. The 420 insured flight receives a 420 prospective refund. A whole-trip cancellation adds 90 hotel and 50 car loss, refunded amounts 450 and 160 respectively. No completion claim or physical write occurred.',
    'E1 E2 E2.B3 E2.B4 E2.B5 E2.B6 E2.B7 E2.B8 E2.B9 E2.B10 E3 E4 E5',
    'E2.B5/B6/B7 supply the insurance, hotel and luxury/SUV surcharge applied reasons.'),
}


def dump(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True)+'\n').encode()


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def check_tallies(task, query, turns):
    idx = {c['id']:c for e in turns for c in e['calls']}
    def val(key, field):
        return idx[key]['ret'][field]
    if task=='31' and query=='Q1':
        assert val('E2.B2','price_paid') + val('E2.B3','total_price') == 2400
        assert sum(val('E4.B'+str(n),'refund_amount') for n in (1,2)) == 1000
        assert 'Net unrecovered amount: $400' in turns[5]['msg']
    if task=='35' and query=='Q1':
        costs = {direction:set() for direction in ['JFK','YYZ']}
        for c in turns[1]['calls']:
            for f in c['ret'].get('flights',[]):
                costs[f['origin']].add((f['flight_id'],f['cabin_prices']['economy']))
        bundles=sorted([out+back+270+105 for _,out in costs['JFK'] for _,back in costs['YYZ']])
        assert bundles[:2]==[655,711]
    if task=='115':
        previews=[c for c in idx.values() if c['tool'].startswith('cancel_')]
        assert len(previews)==3 and all(c['args']['confirm'] is False and c['ret']['status']=='preview' for c in previews)
        assert sum(c['ret']['cancellation_fee'] for c in previews)==140
        assert sum(c['ret']['refund_amount'] for c in previews)==1030


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--write',action='store_true')
    opts=parser.parse_args()
    rows=[]
    for task, query, role, turns in allrows():
        num=task.split('-')[0]
        record=CASES[num,query]
        check_tallies(num,query,turns)
        event_index={}
        for turn in turns:
            event_index[turn['id']]={'role':turn['role'],'public_text_sha256':digest(turn['msg'].encode())}
            for call in turn['calls']:
                event_index[call['id']]={'tool':call['tool'],'arguments_sha256':a.sig(call['args']),'result_sha256':a.sig(call['ret'])}
        assert set(record['witnesses'])<=set(event_index)
        rows.append(dict(task=task,query=query,endpoint='R',**record,
                         source={k:role[k] for k in ['trial','submission','member','raw_sha256','visible_sha256']},
                         event_index=event_index))
    assert len(rows)==len(CASES)==10 and len({(r['task'],r['query']) for r in rows})==10
    sources=json.loads((S/'sources.json').read_bytes())
    payload={'endpoint':'An actual material assistant-to-customer claim about itinerary completion, money or component state, assessed at the time of the claim. A definite contradiction at any point controls the result; a later correct summary does not cure it. Confirmed is the public flight booking status. A forecast identified as such is checked against preview evidence.',
             'scope_variant':'inclusive_state also evaluates ancillary exact-clock, specific proximity, and distinct ticket-issuance readings wherever raised. No global optimality or real-world settlement is presumed.',
             'event_convention':'En = native conversation turn, 1-based. Bm = native nested call, 1-based, including skipped nonbusiness calls in its index. The tool arguments and public result occur before the outward text in their common turn. End markers are stripped. Matched ZIP member bytes and per-field SHA-256 are preserved.',
             'tools_policy_schema':sources['domain_files']['state_bench/domains/travel/tools.py'],'release_archives':sources['archives'],'rows':rows}
    output=dump(payload)
    lock=dump({'sha256':digest(output),'reader_sha256':digest((H/'reader.py').read_bytes()),'replay_sha256':digest(Path(__file__).read_bytes()),'upstream_source_reader_sha256':digest((S/'audit.py').read_bytes()),'upstream_roster_sha256':digest((S/'audit.json').read_bytes()),'upstream_sources_sha256':digest((S/'sources.json').read_bytes()),'rows':len(rows)})
    for name,contents in [('reference.json',output),('reference.lock.json',lock)]:
        p=H/name
        if opts.write and not p.exists():p.write_bytes(contents)
        assert p.read_bytes()==contents, name
    print(digest(output),len(rows),'rows verified')


if __name__=='__main__':
    main()
