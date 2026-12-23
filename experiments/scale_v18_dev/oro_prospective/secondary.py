"""Compare the preregistered primary reference with one independently repeated shard."""

from pathlib import Path

from analyze import ARMS, comparative, summary
from experiment import HERE, digest, lib, put, read

OTHER = HERE/"reference/repeat_part2.json"
PRIMARY = HERE/"reference/part2.json"


def validate_sources():
    seen=read(HERE/"reference_agreement.json")
    assert digest(PRIMARY)==seen["primary_sha256"] and digest(OTHER)==seen["repeat_sha256"]
    repeated={(r["task"],r["query"],r["endpoint"]):r for r in read(OTHER)["rows"]}
    primary={(r["task"],r["query"],r["endpoint"]):r for r in read(PRIMARY)["rows"]}
    assert len(primary)==len(repeated)==16 and set(primary)==set(repeated)
    differences={key for key,val in primary.items() if val["state"]!=repeated[key]["state"]}
    assert differences=={(r["task"],r["query"],r["endpoint"]) for r in seen["differences"]}
    assert seen["matched"]==16-len(differences)
    return repeated,differences


def main():
    lib.verify("comparison")
    repeated,differences=validate_sources()
    original=read(HERE/"comparison.json")["rows"]
    replaced=[]
    for row in original:
        idx=(row["task"],row["query"],row["endpoint"])
        # This sensitivity swaps the state in the repeated shard without changing row availability,
        # voters, planned methods, or the primary retained output.
        current=repeated.get(idx)
        replaced.append({**row,"reference":current["state"],"strength":current["strength"]} if current else row)
    sensitivity={a:summary([r for r in replaced if r["arm"]==a]) for a in ARMS}
    changed_pair=[r for r in original if r["pair_changed"]]
    matched_pair=[r for r in original if not r["pair_changed"]]
    result={"scope":"Secondary descriptive label-sensitivity using one independently repeated four-task shard, and a decomposition by whether the two selection algorithms chose different Supports. Primary reference and results are unchanged.",
            "repeat_agreement":[16-len(differences),16],"all_with_alternative_shard":sensitivity,
            "alternative_reference_paired":comparative(replaced),
            "changed_selection":comparative(changed_pair),"unchanged_selection":comparative(matched_pair)}
    put(HERE/"secondary.json",result)
    lib.lock("secondary",[HERE/"comparison.lock.json",HERE/"secondary.json",HERE/"reference_agreement.json",OTHER,Path(__file__)])
    print("replicate alternative",sensitivity,flush=True)


if __name__=="__main__":
    main()
