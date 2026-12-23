"""Load the inherited runner safely and isolate credential-bearing projections."""

from argparse import ArgumentParser
from pathlib import Path
import re
import sys

from cohort import HERE, REPO, V44, need, put, read, sha


# Load the frozen v44 worker before the local selector called method.py. The inherited
# import chain uses that same unqualified name for its v3 worker implementation.
sys.path.insert(0, str(V44))
import trial as frozen_worker  # noqa: E402, F401
sys.modules.pop("method", None)
sys.path.insert(0, str(HERE))
import experiment  # noqa: E402


AUTH = re.compile(r"(?i)(?:\b(?:curl|wget)\b[^\n]{0,1000}?\s(?:-u\s+|--user[= ]|--proxy-user[= ])|\b(?:requests\.[a-z]+\b[^\n]{0,800}?)?\bauth\s*=\s*\(\s*['\"]|\bauthorization\s*:\s*(?:basic|bearer)\s+[A-Za-z0-9./+=_-]{6,})")
VALUE = re.compile(r"(?i)\b(?:password|passwd|access token|api key)\s+is\s+['\"][^'\"\r\n\[]+['\"]")
EXACT = {("pm-send-notification-to-corresponding-user", "Q2"): "reader_flagged_sensitive_account_form"}
ORIGINAL_PROJECTED = experiment.projected


def text_fields(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from text_fields(item)
    elif isinstance(value, dict):
        for item in value.values():
            yield from text_fields(item)


def flags(packet):
    found = []
    for address, _, body in packet["view"]["events"]:
        patterns = set()
        for value in text_fields(body):
            if AUTH.search(value):
                patterns.add("archive_auth_argument")
            if VALUE.search(value):
                patterns.add("archive_literal_credential_statement")
        if patterns:
            found.append({"event": address, "patterns": sorted(patterns)})
    return found


def freeze_runtime():
    registered = experiment.registration()
    lanes = {name: experiment.read_material(name) for name in ("support", *experiment.LANES)}
    marked = []
    for task in registered["tasks"]:
        assigned = {**{slot: "support" for slot in task["support"]}, **task["query_assignment"]}
        for slot, lane in assigned.items():
            original = ORIGINAL_PROJECTED(lanes[lane], task, slot)
            evidence = flags(original) if original else []
            manual = EXACT.get((task["task"], slot))
            if manual or evidence:
                marked.append({"task": task["task"], "slot": slot, "lane": lane, "event_flags": evidence, "reader_flag": manual,
                               "scoring_state": "technical_material_missing"})
    gate = HERE / "runtime_guard.json"
    put(gate, {"scope": "Prospective run erratum before any model requests. Original model, prompts, selection features, roles and gates are frozen. Legacy import resolution is corrected without editing the sealed methods. Projected views showing access arguments or a reader-reported sensitive form are held out of model inputs, retaining all registered technical slots. No flagged values are recorded in this file.",
               "planned_roles": 60, "source_guard_after_projection": True, "isolated_roles": marked})
    lock = HERE / "runtime.lock.json"
    files = [Path(__file__), gate, HERE / "registration.lock.json", *(v[0] for v in lanes.values())]
    put(lock, {"files": {str(p.relative_to(REPO)): sha(p) for p in files}})
    return lock


def configure():
    guard = HERE / "runtime.lock.json"
    if not guard.exists():
        freeze_runtime()
    verified = experiment.verify_files(guard, (REPO,))
    gate = HERE / "runtime_guard.json"
    need(gate in verified and Path(__file__).resolve() in verified, "Missing runtime erratum integrity")
    isolated = {(x["task"], x["slot"]) for x in read(gate)["isolated_roles"]}
    original_lock = experiment.lib.lock

    def safe_projected(material, task, slot):
        if (task["task"], slot) in isolated:
            return None
        packet = ORIGINAL_PROJECTED(material, task, slot)
        need(not packet or not flags(packet), "An unbound restricted source appeared after isolation")
        return packet

    def instrumented_lock(name, paths):
        original_lock(name, [*paths, guard])

    experiment.projected = safe_projected
    experiment.lib.lock = instrumented_lock
    print("Runtime isolated", len(isolated), "of 60 registered role projections", flush=True)


def main(stage):
    configure()
    if stage == "analysis":
        from analysis import analysis
        analysis()
        return
    experiment.activate()
    steps = [("design", experiment.prepare_generation)]
    if stage != "prepare":
        steps.append(("generation", experiment.generate))
    if stage == "all":
        steps.extend([("evaluation_inputs", experiment.prepare_scores), ("predictions", experiment.score)])
    for state, run in steps:
        if (HERE / f"{state}.lock.json").exists():
            experiment.lib.verify(state)
        else:
            run()


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "generate", "all", "analysis"))
    main(parser.parse_args().stage)
