"""Join the independent trace predicates after the fresh predictions were frozen."""
import sys
from compare import FRESH,BASE,EXP,grid,load,save,sha,prediction,evaluate,check_lock
def main():
    checks=FRESH/'trace_checks'
    check_lock(checks/'trace_checks.lock.json',FRESH)
    events,_=grid(FRESH/'scoring');arms=load(FRESH/'protocol.json')['arms']
    pred=prediction(FRESH/'study',events,arms)
    pairs=[('grounded_ledger','coverage'),('grounded_ledger','grounded_direct'),('grounded_direct','coverage')]
    full=load(FRESH/'joined.json')
    readers={(r['task'],r['query'],r['endpoint']):r for r in full}
    subset={};ranks=[]
    allr=load(checks/'results.json')['rows']
    assert len(allr)==len(readers) and {(r['task'],r['query'],r['endpoint']) for r in allr}==set(readers)
    for row in allr:
        k=(row['task'],row['query'],row['endpoint'])
        if row['coverage']!='whole_endpoint':
            assert row['state'] is None
            continue
        subset[k]=row['state']
        r=readers[k]
        ranks.append({'task':k[0],'query':k[1],'endpoint':k[2],'trace_check':row['state'],'primary':r['primary'],'repeat':r['repeat']})
    summary=evaluate(pred,subset,arms,pairs,'independent-trace-predicates')
    save(FRESH/'check_comparison.json',{'whole_cells':len(subset),'both_readers_match_evidence':sum(r['trace_check']==r['primary']==r['repeat'] for r in ranks),
        'first_matches':sum(r['primary']==r['trace_check'] for r in ranks),'repeat_matches':sum(r['repeat']==r['trace_check'] for r in ranks),
        'comparison':summary,'cases':ranks,'scope':'Secondary localized evidence audit. Distinguish program-checkable anchors and interpretation of their scope; never rewrite locked primary labels.',
        'files':{str(p.relative_to(BASE)):sha(p) for p in [checks/'trace_checks.lock.json',FRESH/'analysis.json',FRESH/'joined.json']}})
if __name__=='__main__':main()
