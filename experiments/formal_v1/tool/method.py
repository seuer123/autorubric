"""Add a bounded, auditable index for one contrasting pair of same-task Support traces."""
SUPPLEMENT = (
    "The index is a tentative comparison. Check the exact request, object and subsequent events in "
    "each example. Discard the comparison if a conditional explanation is mistaken for a refusal, "
    "if the actions concern different requests, or if the supposed routes end up the same. State the policy condition and "
    "observable evidence that decide each applicable endpoint on a future run. Check whether the "
    "same object and parameters are established. A historical choice, acknowledgment, or absence "
    "of proof establishes no general obligation. Preserve legitimate alternatives and unresolved cases."
)

def candidate_packet(direct_packet, selected_ids, selection, pool):
    """direct_packet contains example_1/2 in selected_ids order with vNNN event aliases."""
    if len(selected_ids) != 2 or len(set(selected_ids)) != 2 or set(selected_ids) != set(selection['selected']):
        raise ValueError('Candidate must use the matched pair')
    if not selection['selected_score'][0]:
        return direct_packet
    witness = selection['selected_witnesses'][0]
    if witness['strength'] < 3:
        raise ValueError('Unregistered contrast')
    by_id = {t['trajectory_id']:t for t in pool}
    observations = []
    for side, trace_id in zip(('left','right'),sorted(selected_ids),strict=True):
        example = direct_packet['support'][selected_ids.index(trace_id)]
        raw = by_id[trace_id]['events']
        if len(example['events']) != len(raw):
            raise ValueError('Unaligned evidence inventory')
        link = {e['id']:p[0] for e,p in zip(raw, example['events'],strict=True)}
        unit = witness[side]
        observations.append({'example':example['id'],'events':[link[e] for e in unit['events']]})
    return {**direct_packet, 'instruction':direct_packet['instruction']+' '+SUPPLEMENT,
            'contrast_index':{'comparison_to_verify':witness['kind'], 'observations':observations}}
