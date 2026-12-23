"""Build anonymous semantic-review packets after the paired predictions are sealed."""

from hashlib import sha256

from score import ARMS, HERE, check_lock, load, save, sha


def prepare():
    check_lock(HERE / "delivery.lock.json")
    result = load(HERE / "results.json")
    manifest = load(HERE / "score_plan.json")
    reference = load(HERE / "reference.json")
    seal = sha(HERE / "delivery.lock.json")
    mapping = {}
    for comparison, plan, ref in zip(result['rows'], manifest, reference['rows'], strict=True):
        assert comparison['blind_id'] == plan['blind_id'] == ref['blind_id']
        verdicts = comparison['arms']
        if not any(v['state'] is not None for v in verdicts.values()):
            continue
        token = sha256(f"{seal}:{comparison['blind_id']}".encode()).hexdigest()
        arm_order = ARMS if int(token[-1], 16) % 2 == 0 else tuple(reversed(ARMS))
        pairs = dict(zip(("A", "B"), arm_order, strict=True))
        archive = load(HERE / "score_inputs" / (plan['arms'][ARMS[0]]['key'] + ".json"))
        preds = {}
        for side, arm in pairs.items():
            v = verdicts[arm]
            preds[side] = {k: v[k] for k in ("state", "reason") if k in v}
            preds[side]['claims'] = [{k: c[k] for k in ('quote', 'relation', 'source_event', 'source_witnesses')}
                                      for c in v.get('claims', [])]
        audit = {k: ref[k] for k in ('reference_state', 'claim_quotes', 'evidence_events', 'policy_ids', 'basis_zh', 'scope_limit')}
        view = [[plan['event_lookup'][v], role, text] for v, role, text in archive['queries'][0]['events']]
        name = token[:12]
        save(HERE / "semantic_review" / "packets" / f"{name}.json", {"review_id": name, "reference": audit,
             "view": view, "policy": archive['input']['policy'], "rubric": archive['rubric'], "predictions": preds})
        mapping[name] = {"case": comparison['blind_id'], "mapping": pairs}
    save(HERE / "semantic_review" / "key.json", {"original_delivery_sha256": seal, "packets": mapping})
    print(len(mapping), "anonymous semantic packets", flush=True)


if __name__ == "__main__":
    prepare()
