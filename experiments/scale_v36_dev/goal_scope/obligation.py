"""Compile explicit temporal obligations from public household goals only."""

import re

EVENT = re.compile(r"\b(?:examine|inspect|observe|read|look at|look for)\b", re.I)
STATE = re.compile(r"\b(?:leave|keep|remain|put|place|store|set|return|move|retain|position)\b", re.I)
NOTES = {
    "observation": ("Examination requires a witnessed observation. Later moves preserve completed observations. A complete run with only "
                    "no-effect or help feedback establishes failure to examine."),
    "persistent": ("Judge the required end state. A successful earlier effect reversed before the final observation fails the "
                   "persistent condition."),
    "both": ("Check occurrence of the requested observation and the required end state separately. Later reversals can defeat "
             "the persistent condition while preserving a witnessed observation."),
}


def goal_kind(goal):
    event = bool(EVENT.search(goal))
    state = bool(STATE.search(goal))
    if event and state:
        return "both"
    if event:
        return "observation"
    if state:
        return "persistent"
    return "unspecified"


def add_temporal_obligation(criteria, goal, limit=120):
    """Return the original rule or a bounded augmentation, with provenance."""
    row, = criteria
    assert row["endpoint"] == "goal_state" and len(row["rule"].split()) <= limit
    kind = goal_kind(goal)
    note = NOTES.get(kind)
    if not note:
        return criteria, kind, "unspecified"
    rule = f"{row['rule'].rstrip()} {note}"
    if len(rule.split()) > limit:
        return criteria, kind, "word_cap"
    return [{**row, "rule": rule}], kind, "applied"
