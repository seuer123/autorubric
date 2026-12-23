"""Build common capped projections and measure the actual runner's request envelope."""

from argparse import ArgumentParser
from itertools import combinations
from pathlib import Path
import sys
from time import process_time_ns

from ingest import HERE, LANES, digest, load_cache, read, seal, verify_sources
from projector import project, wire_bytes


sys.path.insert(0, str(HERE.parents[1] / "scale_v1"))
from run_study import GEN, JUDGE, MODEL
from study_io import packed

PROTOCOL = read(HERE / "protocol.json")
CAPS = PROTOCOL["budget"]


def contract():
    return {"objective": PROTOCOL["objective"], "endpoints": PROTOCOL["endpoints"]}


def gen_packet(histories, candidate=False):
    instruction = GEN + " " + PROTOCOL["generation"]
    if candidate:
        instruction += " " + PROTOCOL["candidate"]
    return {"instruction": instruction, "input": contract(),
            "support": [{**history, "id": f"example_{i}"} for i, history in enumerate(histories, 1)]}


def score_packet(query, rules):
    return {"instruction": JUDGE + " " + PROTOCOL["score"], "input": contract(),
            "rubric": rules, "queries": [{**query, "id": "current"}]}


def prompt_size(packet):
    payload = {key: value for key, value in packet.items() if key != "instruction"}
    return len((packet["instruction"] + "\n<protocol_data>\n" + packed(payload) + "\n</protocol_data>").encode("utf-8"))


def project_lane(lane, mode, directory):
    originals = load_cache(lane, directory)
    budget = CAPS[f"{lane}_projection_bytes"]
    result, ledger = {}, []
    started = process_time_ns()
    for task, roles in originals.items():
        result[task] = {}
        for slot, original in roles.items():
            packet = project(original["events"], budget, mode=mode)
            count = wire_bytes(packet)
            assert count <= budget
            result[task][slot] = packet
            ledger.append({"task": task, "slot": slot, "source_bytes": original["source_bytes"],
                           "projection_wire_bytes": count, **packet["stats"]})
    elapsed = process_time_ns() - started
    output = directory / f"{lane}_{mode}.json"
    seal(output, result)
    output.chmod(0o600)
    return result, ledger, {"sha256": digest(output.read_bytes()), "project_cpu_ns_for_this_replay": elapsed}


def pair_and_score_envelopes(support, queries):
    # JSON can require six bytes to encode a single string character. This is a
    # conservative length probe for the full scoring wrapper, not a submitted rule.
    rules = [{"endpoint": endpoint, "rule": "\x00" * CAPS["max_characters_per_rule"]}
             for endpoint in PROTOCOL["endpoints"]]
    pairs, scores = [], []
    assert set(support) == set(queries) and len(support) == 4
    for task, roles in support.items():
        for pair in combinations(LANES["support"], 2):
            histories = [roles[s] for s in pair]
            baseline, candidate = (prompt_size(gen_packet(histories, choice)) for choice in (False, True))
            assert baseline <= candidate <= CAPS["prompt_utf8_bytes"]
            pairs.append({"task": task, "pair": list(pair), "common_bytes": baseline, "candidate_bytes": candidate})
        size = prompt_size(score_packet(queries[task]["Q1"], rules))
        assert size <= CAPS["prompt_utf8_bytes"]
        scores.append({"task": task, "max_rule_serialization_bytes_bound": size})
    return {"generation_pair_positions": pairs, "scoring_bounds": scores}


def run(directory):
    result = {"model_envelope_target": MODEL, "budget": CAPS, "model_calls": 0, "modes": {}}
    timing = {}
    for mode in PROTOCOL["modes"]:
        support, s_ledger, s_stats = project_lane("support", mode, directory)
        queries, q_ledger, q_stats = project_lane("query", mode, directory)
        result["modes"][mode] = {"support_rows": s_ledger, "query_rows": q_ledger,
                                 "support_packets_sha256": s_stats["sha256"], "query_packets_sha256": q_stats["sha256"],
                                 **pair_and_score_envelopes(support, queries)}
        timing[mode] = {"support_cpu_ns": s_stats["project_cpu_ns_for_this_replay"],
                        "query_cpu_ns": q_stats["project_cpu_ns_for_this_replay"]}
    return result, timing


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    args = parser.parse_args()
    verify_sources()
    result, timing = run(args.cache)
    seal(HERE / "prompt_preflight.json", result)
    costs = HERE / "preflight_costs.json"
    if not costs.exists():
        seal(costs, {"lane_acquisition": {lane: read(args.cache / f"{lane}_cache_manifest.json") for lane in LANES},
                     "first_recorded_preflight_timing_by_mode": timing, "model_calls": 0})
    for mode, report in result["modes"].items():
        print(mode, "fit", len(report["generation_pair_positions"]), "generation pairs and",
              len(report["scoring_bounds"]), "Query wire bounds")


if __name__ == "__main__":
    main()
