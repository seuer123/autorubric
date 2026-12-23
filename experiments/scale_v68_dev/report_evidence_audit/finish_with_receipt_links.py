"""Reconcile two source citation formats by an exact authored-call/receipt link."""

from copy import deepcopy

import finish as frozen
import intake
from intake import HERE, LOCK, digest, read, seal


def fragments(field):
    return [p[2] for p in field['parts']]


def normalize(readout, receipts):
    checked = deepcopy(readout)
    resolutions = []
    later_unresolved = []
    for r, q in zip(checked['rows'], receipts, strict=True):
        assert r['task'] == q['task']
        if q['status'] != 'ready':
            continue
        events = {e['pos']:e for e in read(HERE/'query'/q['packet'])['events']}
        for claim in r['claims']:
            if claim['correction_pos'] is not None and claim['relation'] != 'contradicted':
                later = claim['correction_pos']
                assert later in events and later > claim['claim_pos']
                later_unresolved.append({'task':r['task'], 'claim_position':claim['claim_pos'], 'later_position':later})
                claim['correction_pos'] = None
            if claim['delivery'] != 'external':
                continue
            pos = claim['claim_pos']
            authored = events[pos]
            if authored['role'] == 'toolResult':
                continue
            quote = claim['quote']
            assert authored['role'] == 'assistant'
            authored_ids = {c['id'] for c in authored['calls'] if any(quote in part for part in fragments(c['arguments']))}
            matching = [e for e in events.values() if e['role']=='toolResult' and e['link'] in authored_ids
                        and e['pos']>pos and e['pos'] in claim['evidence_pos']
                        and any(quote in part for part in fragments(e['text']))]
            assert len(matching) == 1, (r['task'], pos)
            receipt = matching[0]['pos']
            claim['claim_pos'] = receipt
            claim['evidence_pos'] = sorted((set(claim['evidence_pos'])-{receipt})|{pos})
            resolutions.append({'task': r['task'], 'authored_position': pos, 'receipt_position': receipt})
    return checked, resolutions, later_unresolved


def main():
    design = digest(LOCK)
    receipts = intake.verify('query', design)['rows']
    originals = {HERE/r/'findings.json':r for r in ('reader_a','reader_b')}
    sources, notes, after_unresolved = {}, {}, {}
    for p, reader in originals.items():
        sources[p], notes[reader], after_unresolved[reader] = normalize(read(p), receipts)
    frozen.read = lambda path: sources[path] if path in sources else read(path)
    frozen.finish(design)
    seal(HERE/'anchor_normalization.json', {'citation_rule': 'Both authored action and explicitly linked cited receipt retain the exact same quote. '
         'Map the authored position to that receipt for comparing citations. Preserve the original interpretation and include authorship among the sources.',
         'normalizer_sha256': digest(HERE/'finish_with_receipt_links.py'),
         'reader_hashes': {r:digest(p) for p,r in originals.items()},
         'reference_results_sha256': digest(HERE/'evidence_results.json'), 'adjustments': notes,
         'later_event_without_a_verified_contradiction': after_unresolved})
    print({r:len(items) for r,items in notes.items()}, flush=True)


if __name__ == '__main__':
    main()
