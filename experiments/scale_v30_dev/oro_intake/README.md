# ORO shopping intake for the thirtieth development batch

All 8 preregistered tasks yielded one isolated evaluation episode and 10–16 usable same-task histories apiece. The remaining 19 received no episode-content inspection. Task IDs belong to the published TF8-composed series. The number of independent scenario families is unknown.

## Source and selection

The pinned public release is [oro-ai/orobench-trajectories at fabb8a23](https://huggingface.co/datasets/oro-ai/orobench-trajectories/tree/fabb8a23e51e90b8b8ca6d6ae43340c21986efb3). The environment Parquet identifies native user and assistant dialogue, calls, and ID-linked responses. Reading inference metadata supplies the agent model signature. See registration.lock.json and roster.json for the original 49 IDs, 22 earlier exposures, remaining 27 eligible IDs, fixed hash order and comparison against previous formal rosters.

Each of the 102 accepted histories matches the held-out task ID and its exact initial user text. A held-out agent and canonical source model are excluded within its task. All eight evaluation episode IDs are excluded globally. Cases can share agents and models across tasks. The 278 permissible two-history pairs differ in both agent and model. The archived evidence and coverage selectors return different pairs on six tasks. These counts describe selection capacity. The publisher supplies three eligible historical model identities per task. Extra histories need not be independent policy families.

Filtering accounted for 16 episode/agent overlaps and 41 candidates without a single observed canonical model before decoding historical environment records. One of the resulting 103 historical rows exceeded the 73,000-byte legacy candidate limit. All other 102 survived the visible-hash, starting-request and tool-response linkage checks.

## Inputs

- supports.json provides each complete accepted historical projection under task and S slot. selection.json supplies two slots under each of random, coverage and evidence. support_sources.json preserves identities, digests, omissions, rejected histories and pair contributions. The selector accesses held-out identity and duplication/initial-text digests only.
- query_native/<task>.json contains the complete delivered dialogue, calls and responses of one episode under events. All original responses to 274 compare calls across the eight episodes are available. The reference_parts locks scope each reader to four individual native packets.
- query_projected/<task>.json contains the v24 legacy catalog projection. It preserves event IDs while abbreviating payloads. The eight projections span 18,266–108,041 UTF-8 bytes. Four exceed the 73,000-byte historical candidate cap, which is recorded as a diagnostic for these evaluation episodes. Downstream scoring constructs and hashes its own common view and applies the 160,000-byte total request cap. The standalone projected-view digest is separate from a model-request digest.

## Reproduction and costs

With the cached Parquet files in the path required by the pinned v18 source reader, run the following offline from this directory.

```sh
PYTHONPATH=/tmp/snorkel-v15-duckdb python3 -B verify.py
```

The validator verifies the locks and both source archive hashes, reconstructs 110 accepted records directly from the cache, and checks event IDs, view hashes, role disjointness, selection validity and source receipts. To rebuild, run register.py, query_materials.py and support_materials.py in order with the same Python environment. Each writer checks any existing output for equality.

The two cached files total 141,779,294 bytes, shared across tasks. Intake used zero new trace downloads, model calls or real store operations. Historical extraction and selection took 3.099 seconds elapsed and 6.715 seconds process CPU. A separate timed replay of the eight evaluation episodes took 2.406 seconds elapsed and 3.329 seconds CPU. The original evaluation extraction was untimed. Public license metadata was fetched separately. The versioned dataset card states that no additional dataset-wide license is assigned and that third-party terms apply. The software license does not grant rights to all underlying data. This intake documents provenance for an internal research analysis. Redistribution and blanket licensing clearance have not been established. See source_license.json and the [versioned dataset card](https://huggingface.co/datasets/oro-ai/orobench-trajectories/blob/fabb8a23e51e90b8b8ca6d6ae43340c21986efb3/README.md).
