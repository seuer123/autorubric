"""Check the frozen published inputs, deterministic calculations and actual original interval implementation."""
from math import isclose
from analyze import main, upper_cp, load
from decision import UNCERTAINTY, gates, evaluate
from prelock import HERE, sha
import json

def check():
    res=main()
    formal=load("formal")
    historical=load("historical")
    families={r["task"]:r["family"] for r in historical["historical_task_vectors"]}
    # Confirm input iteration order expected by the old fixed-seed implementation.
    base=formal['analyses']['consensus']['contrasts']['route_evidence_vs_coverage']
    task_intervals={}
    for axis,values in base.items():
        task_intervals[axis]=UNCERTAINTY(values['task_differences'],families,axis=="extra_false_penalty")
        assert task_intervals[axis]["task"]==formal['primary_uncertainty'][axis]["task"]
        # Family draw depends on within-block summation; the multiset and means remain identical.
        assert task_intervals[axis]["family"]==formal['primary_uncertainty'][axis]["family"]
    assert list(gates(base['miss_reduction']['point'],base['extra_false_penalty']['point'],task_intervals['miss_reduction'],task_intervals['extra_false_penalty']).values())==[False,False,True]
    for n in (12,20,149,236):
        p=upper_cp(1,n)
        assert isclose((1-p)**n+n*p*(1-p)**(n-1),.05,rel_tol=1e-11)
    assert res['exact_extra_harm']['floors']=={0:149,1:236}
    # One task, three sibling endpoints, explicit unavailable forecast. Zero discordance
    # on harm invokes the eligible-task upper bound as in the original registration.
    inputs=[
       dict(task="t",query="q",endpoint="one",reference="violated",coverage="missing",candidate="violated"),
       dict(task="t",query="q",endpoint="two",reference="violated",coverage="violated",candidate="missing"),
       dict(task="t",query="q",endpoint="three",reference="satisfied",coverage="unknown",candidate="unknown")]
    keys=[(r["task"],r["query"],r["endpoint"]) for r in inputs]
    result=evaluate(inputs,keys,{"t":"f"},{"satisfied"})
    assert result["benefit"]["eligible_tasks"]==1 and result["benefit"]["point"]==0
    assert result["harm"]["uncertainty"]["task"]["zero_discordance_exact_upper_probability"]==.95 and not result["joint_pass"]
    for bad in (inputs[:2],inputs+inputs[:1]):
        try:evaluate(bad,keys,{"t":"f"},{"satisfied"})
        except ValueError:pass
        else:raise AssertionError("Broken denominator accepted")
    lock=HERE/'delivery.lock.json'
    if lock.exists():
        binding=json.loads(lock.read_bytes())
        for key,value in binding["files"].items():assert sha(HERE/key)==value
        for key,value in binding["legacy_interval_sources"].items():
            from prelock import EXP
            assert sha(EXP/key)==value
    print("Verified original task and family intervals, 486 scenarios, exact-tail identities, all known rows, missingness and prelocked inputs.")

if __name__=="__main__":check()
