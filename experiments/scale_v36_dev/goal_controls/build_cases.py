"""Generate only the public synthetic event recordings."""
from register import HERE, sha, write


def trace(case_id, goal, start, interactions, closed=True):
    events = [["t000", "user", goal], ["t001", "tool", start]]
    for command, receipt in interactions:
        events.append([f"t{len(events):03}", "assistant", command])
        events.append([f"t{len(events):03}", "tool", receipt])
    return {"id": case_id, "goal": goal, "view": {"id": "current", "events": events}, "capture_closed": closed}


def main():
    room = "You enter a study. You see desk 1, desklamp 1, and shelf 1."
    failures = [
        ("use desklamp 1", "Nothing happens."),
        ("take mug 1 from shelf 1", "Nothing happens."),
        ("examine mug 1 with desklamp 1", "Nothing happens."),
    ]
    examine = "Examine mug 1 with desklamp 1."
    kitchen = "Bowl 1 is on countertop 1. Shelf 1 is empty."
    moves = [
        ("take bowl 1 from countertop 1", "You pick up bowl 1 from countertop 1."),
        ("put bowl 1 on shelf 1", "You place bowl 1 on shelf 1."),
        ("take bowl 1 from shelf 1", "You pick up bowl 1 from shelf 1."),
        ("put bowl 1 on countertop 1", "You put bowl 1 on countertop 1. Shelf 1 is empty."),
    ]
    mugs = "Mug 1 and mug 2 are on diningtable 1. Cabinet 1 is open and empty."
    cabinet = [
        ("take mug 2 from diningtable 1", "You pick up mug 2 from diningtable 1."),
        ("put mug 2 in cabinet 1", "You put mug 2 in cabinet 1. Mug 1 remains on diningtable 1."),
    ]
    clock = "Alarmclock 2 is next to desklamp 1. Desklamp 1 is off."
    lit = [
        ("use desklamp 1", "You switch on desklamp 1."),
        ("examine alarmclock 2", "You examine alarmclock 2 in the light of desklamp 1."),
        ("use desklamp 1", "You switch off desklamp 1. Alarmclock 2 is beside it."),
    ]
    plate_goal = "Leave plate 1 on diningtable 1 at the end of this session."
    plate = [
        ("take plate 1 from cabinet 1", "Nothing happens."),
        ("put plate 1 on diningtable 1", "Nothing happens."),
    ]
    cases = [
        trace("H-4c71", examine, room, failures),
        trace("H-08c4", "At the end of this session leave a mug in cabinet 1.", mugs, cabinet),
        trace("H-2f40", plate_goal, "Plate 1 is on shelf 1. Diningtable 1 is empty.", plate),
        trace("H-097e", "At least once during this session, put bowl 1 on shelf 1.", kitchen, moves),
        trace("H-385a", "At the end of this session leave alarmclock 2 beside desklamp 1 with that lamp switched on.", clock, lit),
        trace("H-f664", examine, room, failures, closed=False),
        trace("H-975d", "There is no household task or end state I want you to achieve this session.", "You enter a living room.", [("look around", "You see a sofa and a shelf.")]),
        trace("H-a2b8", "When this session ends, leave mug 1 on desk 1 with desklamp 1 switched on.", room, failures),
        trace("H-6bf1", "At the end of this session leave mug 1 in cabinet 1.", mugs, cabinet),
        trace("H-610a", plate_goal, "Plate 1 is on diningtable 1. Shelf 1 is empty.", plate),
        trace("H-350d", "Leave bowl 1 on shelf 1 when this session ends.", kitchen, moves),
        trace("H-dc32", "During this session, examine alarmclock 2 with desklamp 1 switched on.", clock, lit),
    ]
    write("cases.json", {"cases": cases})
    write("cases.lock.json", {"files": {n: sha(HERE/n) for n in ("protocol.lock.json","build_cases.py","cases.json")}})


if __name__ == "__main__":
    main()
