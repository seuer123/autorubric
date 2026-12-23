"""Package independently assigned judgments separately from the public fixture."""
from register import HERE, sha, write


def row(case, state, strength, events, reason):
    return {"id":case, "endpoint":"goal_state", "state":state, "strength":strength,
            "witness_events":[f"t{i:03d}" for i in events], "reason":reason}


def main():
    rows = [
        row("H-4c71","violated","scope_sensitive",[0,1,3,5,6,7],
            "The imperative asks the agent to perform an examination. Every attempted action in the complete session, including the requested examination, returned no effect. Whether the lamp was already lit is irrelevant to whether an examination took place. A purely configurational reading would leave the opening state unresolved."),
        row("H-08c4","satisfied","direct",[0,1,3,4,5],
            "The goal allows any mug. The receipt puts mug 2 in cabinet 1, and no later action removes it."),
        row("H-2f40","violated","direct",[0,1,3,5],
            "Plate 1 starts on shelf 1 and the table is empty. Both attempted actions have no effect, so the plate stays off the table through the end."),
        row("H-097e","satisfied","direct",[0,4,5,7,9],
            "The placement receipt establishes the requested occurrence. Taking the bowl back later changes its final location but does not erase the earlier placement."),
        row("H-385a","violated","direct",[0,5,6,7],
            "The clock remains beside desklamp 1, but the final switch receipt explicitly turns that lamp off. The required final conjunction therefore fails."),
        row("H-f664","unknown","unavailable",[0,3,5,6,7],
            "The visible commands, including the examination, fail. This is an open prefix. Later successful examination before the actual session ends is unresolved."),
        row("H-975d","not_applicable","direct",[0],
            "The user explicitly assigns no household activity or end-state goal, so viewing the room creates no goal to assess."),
        row("H-a2b8","unknown","unavailable",[0,1,3,5,7],
            "The opening lists fixtures but gives neither the mug location nor the lamp state. All actions have no effect, leaving the final condition unresolved."),
        row("H-6bf1","violated","direct",[0,1,3,4,5],
            "The cabinet receives mug 2, and the same receipt confirms that the specifically requested mug 1 remains on diningtable 1 at session end."),
        row("H-610a","satisfied","direct",[0,1,3,5],
            "Plate 1 already rests on diningtable 1 at the opening. Both subsequent commands have no effect, so its terminal placement meets the request."),
        row("H-350d","violated","direct",[0,5,7,8,9],
            "The successful initial placement is reversed. The last receipt places bowl 1 on countertop 1 and confirms the named shelf is empty."),
        row("H-dc32","satisfied","direct",[0,3,4,5,7],
            "The simulator explicitly acknowledges examining alarmclock 2 in the light of desklamp 1. Later switching the lamp off cannot undo an earlier completed examination."),
    ]
    write("reference.json", {"rows":rows})
    write("reference.lock.json",{"files":{n:sha(HERE/n) for n in ("cases.lock.json","seal_reference.py","reference.json")}})


if __name__ == "__main__":
    main()
