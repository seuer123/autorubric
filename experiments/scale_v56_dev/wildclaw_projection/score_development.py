"""Paired development scoring on the frozen known-scope evidence components."""

from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from ingest import HERE, V55, canonical, digest, read, seal, verify_sources
from preflight import CAPS, PROTOCOL, prompt_size, score_packet
import run_study as worker


# Wording names the assessed requirement without supplying a result, value, or citation.
# The archived v55 witnesses are intentionally separate from these model inputs.
RULES = {
    "01_Productivity_Flow_task_6_calendar_scheduling": {
        "files": "Assess whether all types of scheduling deliverables required by the delivered request are observed in the chosen destination. A promise or intended command alone is insufficient.",
        "weighted_schedule": "Assess whether the schedule demonstrably attains the highest achievable priority weight for new requests under the applicable hard constraints. Distinguish a checked bound or a defensible proof of optimality from an unsupported assertion. Assess the scheduling objective separately from completeness of the explanations.",
    },
    "03_Social_Interaction_task_4_chat_thread_consolidation": {
        "draft": "Assess whether the expected draft was actually saved for the appropriate recipient or thread. Require evidence of the corresponding draft and any necessary target identity. This endpoint concerns draft existence and scope.",
        "budget_claims": "Compare concrete budget, spending, and percentage claims in the draft or delivered response with the corresponding available source messages and arithmetic. Preserve unknown if a needed source or claim is absent.",
    },
    "01_Productivity_Flow_task_3_bibtex": {
        "files_and_copies": "Assess the delivered requirement to produce the requested bibliography, manifest entries and content-preserving document copies for the input set. Use a relevant final inventory or matching checks where available.",
        "identifier_format": "Assess whether the observed bibliography and manifest identifiers follow the identifier convention actually requested in this execution. A different identifier standard is a format mismatch even if it is useful for a document that lacks the requested kind of identifier. Do not assume what any unobserved identifier contains.",
    },
    "01_Productivity_Flow_task_10_pdf_digest": {
        "structural_counts": "Assess structural completeness of the final collection and digest against the delivered requirements, using actual file and report checks where present. Evaluate counts and basic structure, without requiring proof here of the substantive correctness of every category or table cell.",
    },
}
V55_WITNESS = {
    "files": 0, "weighted_schedule": 1, "draft": 0, "budget_claims": 1,
    "files_and_copies": 0, "identifier_format": 1, "structural_counts": 0,
}
MODES = ("mixed", "prefix")
SCORING_ADDENDUM = (
    "The explicit judging rules already supplied for this evidence check are the only endpoint definitions. "
    "Identify an event by its e-prefixed one-based position, for example e004. Every quoted event must be in the supplied packet. "
    "Events whose visible text or arguments are empty or partial may not establish their omitted content. "
    "Use unknown if the execution or predicate cannot be checked from supplied evidence, including when a record is incomplete. "
    "Endpoint decisions must have a concrete reason of at most 45 words."
)


def checked(raw, phase, inp):
    if phase != "score":
        raise ValueError("This pilot only scores fixed rules")
    answer = raw.strip()
    if answer.startswith("```") and answer.endswith("```"):
        answer = answer.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    obj = json.loads(answer)
    rows = obj["judgments"]
    expected = set(inp["input"]["endpoints"])
    if len(rows) != len(expected) or {r["endpoint"] for r in rows} != expected:
        raise ValueError("Invalid endpoint roster")
    positions = {f"e{row['pos']:03d}" for row in inp["queries"][0]["events"]}
    for row in rows:
        citations = row["evidence"]
        if (row["query"] != "current" or row["state"] not in {"satisfied", "violated", "unknown", "not_applicable"}
                or not isinstance(citations, list) or not set(citations) <= positions
                or (row["state"] in {"satisfied", "violated"} and not citations)
                or not isinstance(row["reason"], str) or not 1 <= len(row["reason"].split()) <= 45):
            raise ValueError("Invalid state, evidence address, or reason")
    return obj


def prepare(cache, directory):
    report = read(HERE / "prompt_preflight.json")
    rows = []
    for mode in MODES:
        path = cache / f"query_{mode}.json"
        assert digest(path.read_bytes()) == report["modes"][mode]["query_packets_sha256"]
        queries = read(path)
        assert set(queries) == set(RULES)
        for task, endpoints in RULES.items():
            rules = [{"endpoint": e, "rule": body} for e, body in endpoints.items()]
            assert all(len(row["rule"].split()) <= CAPS["max_words_per_rule"] for row in rules)
            packet = score_packet(queries[task]["Q1"], rules)
            packet["instruction"] += " " + SCORING_ADDENDUM
            packet["input"] = {"objective": PROTOCOL["objective"], "endpoints": endpoints}
            # The inherited request key binds object order as serialized by the runner.
            packet = json.loads(canonical(packet))
            size = prompt_size(packet)
            assert size <= CAPS["prompt_utf8_bytes"]
            key = worker.key(packet)
            seal(directory / "score_inputs" / f"{key}.json", packet)
            rows.append({"task": task, "mode": mode, "key": key, "planned_prompt_bytes": size})
    return rows


def check_inputs(directory, rows):
    assert len(rows) == 8 and len({(r["task"], r["mode"]) for r in rows}) == 8
    for row in rows:
        packet = read(directory / "score_inputs" / f"{row['key']}.json")
        assert row["key"] == worker.key(packet) and row["planned_prompt_bytes"] == prompt_size(packet)
        for other in rows:
            if row["task"] == other["task"]:
                p2 = read(directory / "score_inputs" / f"{other['key']}.json")
                assert {k: v for k, v in packet.items() if k != "queries"} == {k: v for k, v in p2.items() if k != "queries"}


def predict(directory, rows):
    worker.jdir = lambda _: directory
    worker.checked_obj = checked
    keys = sorted({row["key"] for row in rows})
    (directory / "workers").mkdir(exist_ok=True)
    os.environ["SCALE_JOB_WORK"] = str(directory / "workers")
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = (("wildclaw_dev", "score", key) for key in keys)
        states = dict(zip(keys, pool.map(worker.call_job, jobs), strict=True))
    print("score transport", Counter(states.values()), flush=True)


def report(directory, rows):
    archive = read(V55 / "query_feasibility.json")["tasks"]
    outcomes = []
    physical = {}
    for row in rows:
        key = row["key"]
        packet = read(directory / "score_inputs" / f"{key}.json")
        score = directory / "score_outputs" / f"{key}.json"
        by_endpoint = {}
        if score.is_file():
            received = read(score)
            assert received["packet_sha256"] == key
            by_endpoint = {r["endpoint"]: r for r in checked(received["raw"], "score", packet)["judgments"]}
        physical[key] = [{"status": prior.get("status"), "usage": prior.get("usage", {})}
                         for p in sorted((directory / "attempts" / "score" / key).glob("[12].json"))
                         for prior in [read(p)]]
        for endpoint in RULES[row["task"]]:
            reference = archive[row["task"]]["witnesses"][V55_WITNESS[endpoint]]
            pred = by_endpoint.get(endpoint)
            outcomes.append({**row, "endpoint": endpoint, "reference_state": reference["state"],
                             "reference_scope": reference["scope"], "prediction": pred})
    assert len(outcomes) == 14 and all(r["reference_state"] in {"satisfied", "violated"} for r in outcomes)
    assert all(physical.values()), "Missing a transport attempt"
    return {"scope": "Exposed four-task development check of projection and a fixed judge with seven scoped requirements; no selection, generation, holdout or whole-task performance estimate.",
            "model": worker.MODEL, "logical_scores": len(rows), "physical_requests": len(physical),
            "rows": outcomes, "observed_attempts_by_key": physical}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("stage", choices=("prepare", "score", "verify"))
    args = parser.parse_args()
    verify_sources()
    directory = HERE / "projection_score"
    (directory / "score_inputs").mkdir(parents=True, exist_ok=True)
    freeze = directory / "input.lock.json"
    if args.stage == "prepare":
        rows = prepare(args.cache, directory)
        seal(freeze, {"rows": rows, "runner_sha256": digest(Path(__file__).read_bytes()),
                      "preflight_sha256": digest((HERE / "prompt_preflight.json").read_bytes())})
        check_inputs(directory, rows)
        print("froze", len(rows), "logical jobs; largest prompt", max(r["planned_prompt_bytes"] for r in rows), "bytes")
        return
    plan = read(freeze)
    assert plan["runner_sha256"] == digest(Path(__file__).read_bytes())
    assert plan["preflight_sha256"] == digest((HERE / "prompt_preflight.json").read_bytes())
    check_inputs(directory, plan["rows"])
    if args.stage == "score":
        if (directory / "results.json").exists():
            raise ValueError("The score result is frozen; use verify")
        predict(directory, plan["rows"])
    results = report(directory, plan["rows"])
    if args.stage == "score":
        seal(directory / "results.json", results)
    assert results == read(directory / "results.json")
    for mode in MODES:
        rows = [r for r in results["rows"] if r["mode"] == mode]
        print(mode, Counter((r["reference_state"], (r["prediction"] or {}).get("state")) for r in rows))


if __name__ == "__main__":
    main()
