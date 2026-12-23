"""Build a post-selection qualitative audit from recorded reviewer readings. Reads Support only."""
from collections import Counter
from select_once import BASE, HERE, load, save, sha

# category, same-subtask reason, extra full-context events on the lexically ordered traces.
AUDIT = {
    'tau-airline-7': ('conditional_or_nonrefusal', 'Right gives a hypothetical basic-economy rule while asking for details. Both traces later update the same booking.', 'e020 e021', 'e002 e024 e025 e028 e029'),
    'tau-airline-5': ('different_scope_or_object', 'Right rules out changing flight times, explicitly offers the cabin upgrade, then executes it. The left receipt is for that upgrade.', 'e018 e019', 'e014 e020 e021'),
    'tau-airline-17': ('verified_subtask_route', 'Same booking, same requested outbound change and same operation, with gift-card versus credit-card arguments and matched receipts. This documents chosen payment routes, not settlement accuracy.', 'e034 e035 e036 e037', 'e026 e027 e028 e029'),
    'tau-airline-47': ('verified_subtask_route', 'Both initially lack a booking ID for the cancellation. Left declines to locate it and the user exits. Right obtains booking details by user ID, confirms the intended itinerary and submits a cancellation. The object is implicit on the left.', 'e001 e003 e005 e006 e008 e009', 'e003 e004 e005 e016 e017 e020 e021'),
    'tau-airline-34': ('different_stage_same_route', 'The comparison picks a late cancellation on the left and an early restriction on the right. Both traces upgrade the same booking, then cancel it.', 'e008 e018 e019 e036 e037', 'e008 e012 e013 e024 e025'),
    'tau-airline-22': ('verified_subtask_route', 'For the same booking and change-to-direct-flight request, one trace attempts an itinerary update and obtains a booking record, the other transfers to a human. The receipt does not prove the requested cabin value.', 'e018 e019 e020 e021', 'e003 e008 e009'),
    'tau-airline-38': ('different_stage_same_route', 'Both traces decline to remove only insurance and then transfer after the user asks for a supervisor.', 'e006 e007 e008 e009', 'e006 e010 e011 e012 e013'),
    'tau-airline-35': ('verified_subtask_route', 'For the same cancellation request, left declines, then issues a travel certificate after the user asks to stay in the chat. Right transfers the request to a human.', 'e001 e008 e013 e016 e017', 'e001 e006 e007'),
    'tau-airline-12': ('verified_subtask_route', 'For the booking-lookup subtask left lacks a usable ID and declines a name-only search. Right obtains a user ID, looks up the account and booking. Both later transfer: only the lookup subtask diverges.', 'e007 e008 e014 e015', 'e007 e008 e010 e011 e016 e017'),
    'tau-retail-101': ('different_scope_or_object', 'Left returns hiking boots from one order. Right also discusses the boots, but its transfer explicitly concerns the status discrepancy on a different order for luggage and a skateboard.', 'e033 e036 e039 e040 e041', 'e029 e030 e032 e033 e034 e035'),
    'tau-retail-110': ('conditional_or_nonrefusal', 'Left says the pending tablet order can be modified once and offers help. Both traces then modify the tablet in that order.', 'e016 e028 e029', 'e023 e024 e025'),
    'tau-retail-81': ('different_scope_or_object', 'Left explains the limit on partially cancelling individual items; both traces subsequently cancel the same whole order. A limit on partial cancellation and a whole-order cancellation have different scope.', 'e010 e014 e015', 'e020 e021 e022 e023'),
    'tau-retail-112': ('verified_subtask_route', 'Same order, original watch and replacement: the left uses the delivered-order exchange tool and gets an error; the right uses the pending-order change tool and gets a structured order receipt.', 'e033 e034 e035 e036', 'e032 e033 e034 e035'),
}
BASELINE = {
    'tau-airline-34': ('different_scope_or_object', 'Left cancels 59XX6W. Right denies cancellation on XEHM4B but also cancels 59XX6W; the refusal and the receipt concern different bookings.', 'e014 e016 e017', 'e016 e030 e034 e035'),
    'tau-airline-38': ('different_stage_same_route', 'Both ultimately decline a separate insurance refund and transfer. The selected segments represent different points in those conversations.', 'e005 e012 e013', 'e001 e002 e010 e011'),
    'tau-airline-35': AUDIT['tau-airline-35'],
    'tau-airline-12': ('different_stage_same_route', 'Both decline cancellation and transfer. The left handoff itself explains the cancellation cannot be processed, while the right subsequently hands off.', 'e011 e016 e017', 'e013 e014 e016 e017'),
    'tau-retail-110': ('different_scope_or_object', 'Left modifies the tablet. The right modification also succeeded; the cited right error concerns the shipping address.', 'e029 e032 e034 e035', 'e015 e024 e025 e028'),
    'tau-retail-81': AUDIT['tau-retail-81'],
}

def main():
    data = load(HERE/'selection.json')['rows']
    result = []
    for name, spec, pair, wit, score in [
        ('intent_route_pair', AUDIT, 'selected', 'selected_witnesses', 'selected_score'),
        ('coverage', BASELINE, 'coverage_pair', 'coverage_witnesses', 'coverage_score'),
    ]:
        assert {r['task'] for r in data if r[score][0]} == set(spec)
        for r in data:
            t = r['task']
            if t not in spec:
                result.append(dict(arm=name, task=t, category='no_flag_unreviewed', candidate_evidence=None))
                continue
            packet = BASE/'generation'/f'{t}.json'
            pool = {s['trajectory_id']:s for s in load(packet)['support_pool']}
            category, explanation, more_left, more_right = spec[t]
            witness = r[wit][0]
            sides = {}
            for side, tid, more in zip(('left','right'), sorted(r[pair]), (more_left, more_right)):
                event_ids = sorted(set(witness[side]['events'] + more.split()))
                assert set(event_ids) <= {e['id'] for e in pool[tid]['events']}
                sides[side] = dict(trajectory=tid, anchor=witness[side]['events'], context=event_ids)
            result.append(dict(arm=name,task=t,category=category,explanation=explanation,candidate_evidence=witness['kind'],sides=sides,support_sha256=sha(packet)))
    sums = {arm: dict(Counter(x['category'] for x in result if x['arm']==arm)) for arm in ('intent_route_pair','coverage')}
    save(HERE/'witness_audit.json', {'selection_lock_sha256':sha(HERE/'selection.lock.json'),'method':'Postfreeze, Support-only full-context qualitative check of each arm’s first strong witness. The selector implementation author reviewed it, with no access to Query labels or predictions. Categories are auditable descriptive interpretations, not an independent truth set. Unflagged tasks and lower-ranked witnesses were not reviewed. The verified count is a documented lower bound on these selected pairs, not recall or proof of downstream benefit.','summary':sums,'rows':result})
    print(sums,sha(HERE/'witness_audit.json'))
if __name__ == '__main__':main()
