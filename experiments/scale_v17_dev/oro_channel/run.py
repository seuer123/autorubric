"""A score-only two-factor crossover using frozen rubrics and projections."""

from collections import Counter
import os
from pathlib import Path
import sys

from index import evidence_index

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
PREV = EXP / "scale_v16_dev/oro_study"
LEGACY = EXP / "scale_v7_dev/contract"
sys.path.insert(0, str(LEGACY))
import study as lib
from study_io import key, load, packed, save

PLAN = load(HERE/"protocol.json")
ARMS = PLAN["arms"]
ENGINE = lib.old
lib.RUN = lib.shared.RUN = ENGINE.RUN = HERE
lib.ARMS = ENGINE.arms = ARMS
lib.wk.jdir = lambda _: HERE

WORDING = (
    " First establish the evidence channel of every alleged factual report. Count shopper-facing assistant speech "
    "or a message payload linked to a successful send receipt. A private justification inside an order, cart, or search argument "
    "and an echoed copy in its receipt are never public claims on their own. A standalone turn is evidence of a report only "
    "when this record presents it as speech to the shopper. If there are no in-scope claims use not_applicable for reports. "
    "For any claimed contradiction bind the assertion or user requirement to its referent, time, and exact attribute. "
    "If text or catalog keys admit different interpretations or conflicting facts have no stated precedence, use unknown "
    "unless an independent conclusive contradiction is present. Related category words do not establish an explicit mismatch "
    "when the item description supplies the requested function. These are evidence checks, not new duties. Cite original event IDs."
)


def prepare():
    assert lib.wk.MODEL == PLAN["limit"]["model"]
    source_lock = PREV / "scoring_inputs.lock.json"
    lib.shared.verify(source_lock)
    slots = []
    dependencies = [source_lock, PREV/"score_index.json", HERE/"protocol.json", HERE/"index.py", Path(__file__)]
    source_index = load(PREV/"score_index.json")
    for row in source_index:
        cohort = ("coverage" if row["arm"]=="coverage" else "conditional_canary" if
                  row["arm"]=="evidence_conditional" and row["task"]=="TF8-composed-503156" else None)
        if not cohort:
            continue
        source = PREV/"score_inputs"/(row["score_id"]+".json")
        dependencies.append(source)
        base = load(source)
        assert key(base)==row["score_id"] and len(base["queries"])==1
        idx = evidence_index(base["queries"][0]["events"])
        for arm in ARMS:
            packet = dict(base)
            if arm in ("wording","combined"):
                packet["instruction"] += WORDING
            if arm in ("index","combined"):
                packet["evidence_channel_index"] = idx
            for field in ("input","rubric","queries"):
                assert packed(packet[field]) == packed(base[field])
            shaped = lib.makejob("score",packet,[])
            cap = load(HERE/"preflight/score"/(shaped+".json"))
            assert cap["status"]=="eligible" and cap["prompt_utf8_bytes"]<=PLAN["limit"]["request_bytes"]
            slots.append({"task":row["task"],"query":row["query"],"original":row["score_id"],"cohort":cohort,
                          "arm":arm,"score_id":shaped,"bytes":cap["prompt_utf8_bytes"]})
    assert len(slots)==20 and len(ENGINE.documents("score"))==20
    save(HERE/"score_index.json",slots)
    lib.lock("scoring_inputs", [*dependencies,HERE/"score_index.json",*lib.prepped("score")])
    print("sealed",len(slots),"score packets",max(x["bytes"] for x in slots),"max bytes",flush=True)


def run():
    lib.verify("scoring_inputs")
    ENGINE.call_all("score",PLAN["limit"]["workers"])
    index = load(HERE/"score_index.json")
    cells = []
    for slot in index:
        result, missing = ENGINE.outcome("score",slot["score_id"])
        default = load(HERE/"score_inputs"/(slot["score_id"]+".json"))["input"]["endpoints"]
        rows = result["judgments"] if result else [{"endpoint":ep,"state":None,"evidence":[],"reason":None} for ep in default]
        cells.extend({**slot,**{k:row[k] for k in ("endpoint","state","evidence","reason")},"missing":missing} for row in rows)
    assert len(cells)==80
    save(HERE/"predictions.json",cells)
    save(HERE/"costs.json",lib.account("score",[(r["arm"],r["score_id"]) for r in index]))
    lib.lock("predictions",[HERE/"scoring_inputs.lock.json",HERE/"predictions.json",HERE/"costs.json",*ENGINE.stage_files("score")])
    print("sealed",len(cells),"cells",dict(Counter(p["missing"] for p in cells)),flush=True)


if __name__=="__main__":
    os.environ.setdefault("SCALE_JOB_WORK",str(HERE/"_work"))
    {"prepare":prepare,"run":run}[sys.argv[1]]()
