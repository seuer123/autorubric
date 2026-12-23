"""Regenerate physical input bytes, selections, local expert join, and measured costs without any model call."""
from collections import Counter
import json
from run import (ARMS,BOUNDARY,DIRECTION,HERE,TASKS,check_raw,key,load,raw_doc,render,select,
                 sha,spec,verify,wire,w)
from analyze import job_cost,reference


def main():
    for name in ("design","generation","scoring","predictions","analysis_plan","analysis"):
        verify(name)
    sel=load(HERE/"selection.json");gen=load(HERE/"gen_index.json");score=load(HERE/"score_index.json")
    refs,_=reference();r=load(HERE/"results.json");pred=load(HERE/"predictions.json")["rows"]
    for t in TASKS:
        docs={s:raw_doc(t,s) for s in ["S1","S2","S3"]}
        assert select(t,docs)==sel[t]
        q=raw_doc(t,"Q1");src=spec(q["goal"].strip())
        for arm in ARMS:
            pair=sel[t][arm if arm in ("coverage","random") else "evidence"]
            examples=[render(docs[s],"example_"+str(i)) for i,s in enumerate(pair,1)]
            packet={"instruction":w.GEN+" "+(BOUNDARY if arm=="evidence_boundary" else w.VARIANT["direct"]),
                    "input":src,"support":examples}
            g=gen[t][arm]; original=load(HERE/"gen_inputs"/(g+".json"))
            assert key(packet)==g and wire(original)==wire(packet)
            h=score[t][arm]
            if not h:continue
            generated=load(HERE/"gen_outputs"/(g+".json"))["output"]["criteria"]
            pkt={"instruction":w.JUDGE+" "+DIRECTION,"input":src,"rubric":generated,"queries":[render(q,"Q1")]}
            original=load(HERE/"score_inputs"/(h+".json"))
            assert key(pkt)==h and wire(original)==wire(pkt)
    metrics=Counter()
    for cell in r["outcomes"]:
        t,a,ep=cell["task"],cell["arm"],cell["endpoint"]
        assert cell["reference"]==refs[t][ep] and cell["exact"]==(cell["state"]==cell["reference"])
        assert next(z for z in pred if (z["task"],z["arm"],z["endpoint"])==(t,a,ep))["state"]==cell["state"]
        metrics[t,a,ep]+=1
    assert len(metrics)==16 and set(metrics.values())=={1}
    real=load(HERE/"costs.json")
    assert real["gen"]==job_cost("gen",gen) and real["score"]==job_cost("score",score)
    print("Verified 8 logical generator inputs, 8 score positions, 16 endpoint cells, source bindings, and actual native attempt use.")


if __name__=="__main__":main()
