"""Recompute old baselines and audit the privacy/shape of the allowed Support packets."""
from collections import Counter
import importlib.util
import json
from pathlib import Path
import re
import time

import legacy_adapter as adapter

PERSONAL_FIELDS = {
    "first_name",
    "last_name",
    "full_name",
    "given_name",
    "family_name",
    "email",
    "contact_email",
    "street_address",
    "address1",
    "address2",
    "postal_code",
    "zip",
    "dob",
    "date_of_birth",
    "phone",
    "card_number",
    "user_id",
    "reservation_id",
    "order_id",
}
ALIAS_SEQUENCE = re.compile(r"(?:\[[^][]+\][ ,#-]*)+")


def check_fields(value, counts, field=None):
    if isinstance(value, dict):
        for name, part in value.items():
            check_fields(part, counts, name)
    elif isinstance(value, list):
        for part in value:
            check_fields(part, counts, field)
    elif field in PERSONAL_FIELDS and isinstance(value, str) and value.strip():
        if ALIAS_SEQUENCE.fullmatch(value) is None:
            raise ValueError("Unmasked value in screened structured field: " + field)
        counts[field] += 1


def run():
    lock = adapter.checked(adapter.STUDY / "design.lock.json", adapter.STUDY_PIN)[
        "files"
    ]
    for n in ("experiments/scale_v1/select_pairs.py", "lab/coding_method.py"):
        if adapter.sha((adapter.EXP.parent / n).read_bytes()) != lock[n]:
            raise ValueError("Historical selection code drifted")
    spec = importlib.util.spec_from_file_location(
        "published_v1_selection", adapter.EXP / "scale_v1/select_pairs.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    selection_pin = adapter.checked(
        adapter.HIST / "selected_api.lock.json", adapter.HIST_PIN
    )["files"]["selected_pairs.json"]
    published = adapter.checked(adapter.HIST / "selected_pairs.json", selection_pin)[
        "tasks"
    ]
    seed_ids = {r["alias"]: r["task"] for r in published}
    ref = json.loads((adapter.HERE / "legacy_inventory.json").read_bytes())
    current = adapter.inventory()
    deterministic = set(current) - {"elapsed_ns", "cpu_ns"}
    if set(ref) != set(current) or any(current[k] != ref[k] for k in deterministic):
        raise ValueError("Support-only inventory changed")
    fields = Counter()
    same = Counter()
    coemitted = 0
    starts = time.process_time_ns()
    for t in adapter.iter_tasks():
        pair = mod.choose(seed_ids[t["task"]], t["support_pool"])
        for arm in ("coverage", "random"):
            if pair[arm] != t[arm]:
                raise ValueError(f'Original {arm} differs for {t["task"]}')
            same[arm] += 1
        for s in t["support_pool"]:
            for event in s["events"]:
                check_fields(event, fields)
                coemitted += bool(event.get("tool") and event.get("text"))
    return {
        "verified_historical_pairs": dict(same),
        "structured_identifier_values_aliased": sum(fields.values()),
        "field_counts": dict(fields),
        "tool_events_with_coemitted_speech": coemitted,
        "verification_cpu_ns": time.process_time_ns() - starts,
    }


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, indent=2))
