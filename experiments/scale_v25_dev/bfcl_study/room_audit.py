"""Measure what remains in existing BFCL metadata after the base archive exposure."""

from collections import Counter
from pathlib import Path
import json
from hashlib import sha256

HERE = Path(__file__).resolve().parent
SRC = HERE.parents[1] / "scale_v24_dev" / "bfcl_template_capacity" / "inventory.json"
ROSTER = HERE.parent / "bfcl_batch" / "roster.json"


def hashfile(path):
    return sha256(path.read_bytes()).hexdigest()


def inventory():
    rows = json.loads(SRC.read_bytes())["rows"]
    dev = {r["task"] for r in json.loads(ROSTER.read_bytes())["rows"]}
    now_exposed = [r for r in rows if r["id"] in dev]
    remaining = [r for r in rows if r["id"] not in dev]
    assert dev == {r["id"] for r in now_exposed}
    dev_prompts = {r["question_config_sha256"] for r in now_exposed}
    out = [r for r in remaining if r["question_config_sha256"] not in dev_prompts]
    dev_state = {r["initial_config_sha256"] for r in now_exposed}
    dev_by_suffix = {r["id"].rsplit("_", 1)[1]: r for r in now_exposed}
    paired = [(r, dev_by_suffix.get(r["id"].rsplit("_", 1)[1])) for r in out]
    dev_routes = {tuple(r["tool_sequence"]) for r in now_exposed}
    return {
        "inputs": {p.name: hashfile(p) for p in (SRC, ROSTER)},
        "base_development_ids": len(dev),
        "base_distinct_question_configs": len(dev_prompts),
        "remaining_unopened_outside_base_ids": len(remaining),
        "remaining_exact_base_question_config_matches": len(remaining) - len(out),
        "remaining_without_exact_base_match": len(out),
        "remaining_distinct_question_configs_after_base": len({r["question_config_sha256"] for r in out}),
        "remaining_exact_initial_configs_shared_with_base": sum(r["initial_config_sha256"] in dev_state for r in out),
        "remaining_task_suffixes_shared_with_base": sum(peer is not None for _, peer in paired),
        "remaining_tool_sequence_proxies_shared_with_base": sum(tuple(r["tool_sequence"]) in dev_routes for r in out),
        "remaining_same_suffix_and_exact_tool_sequence": sum(peer is not None and r["tool_sequence"] == peer["tool_sequence"] for r, peer in paired),
        "remaining_same_suffix_and_exact_initial_config": sum(peer is not None and r["initial_config_sha256"] == peer["initial_config_sha256"] for r, peer in paired),
        "remaining_distinct_tool_sequence_proxies_unseen_in_base": len({tuple(r["tool_sequence"]) for r in out} - dev_routes),
        "remaining_after_base_by_source": dict(sorted(Counter(r["category"] for r in out).items())),
        "scope": "Only prior frozen public catalog hashes and structural proxies. A suffix or tool sequence is descriptive and is neither an exclusion nor an independently validated family. No result body, label, or answer key was read for remaining classes.",
    }


if __name__ == "__main__":
    value = inventory()
    output = HERE / "room_audit.json"
    body = (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True)+"\n").encode()
    if output.exists():
        assert output.read_bytes() == body
    else:
        output.write_bytes(body)
    print(body.decode(), end="")
