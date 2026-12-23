from audit import *
from trace_acceptance import full_inputs
from costs import accounting
from evidence import build
from outcomes import results,compare_external

def main():
    jobs,events,policy,pred,bytask=full_inputs()
    accounting(jobs)
    metrics,gate=results(events,policy,pred,bytask)
    build(events,policy)
    linked=compare_external(metrics)
    print('18 tasks, 36 queries, 360 endpoints. Numeric gate:',gate,'Independent estimate matches external analysis:',linked)
    names=['audit.py','static_check.py','trace_acceptance.py','costs.py','outcomes.py','evidence.py','verify.py','protocol.json','acceptance_plan.lock.json','protocol_amendment.json','historical_snapshot.json','static.json','material_reconstruction.json','cost_reconstruction.json','paired_reconstruction.json','paired_cells.json','timing_clarification.json','discrepancy_inventory.json']
    if linked:
        names+=['published_crosscheck.json']
        save('delivery.lock.json',{'files':{n:fsha(ROOT/n) for n in names},'source_predictions_lock':fsha(NEW/'predictions.lock.json')})
if __name__=='__main__':main()
