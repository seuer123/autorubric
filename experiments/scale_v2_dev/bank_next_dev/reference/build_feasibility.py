"""Compile independent manual development annotations and check every event citation offline."""
import hashlib
import json
from collections import Counter
from pathlib import Path
HERE=Path(__file__).resolve().parent
def load(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def check(claim,agent,source,assessment,basis):
    return dict(claim=claim,report_events=agent.split(),source_events=source.split(),assessment=assessment,basis=basis)
rowspec={
 ('task_019','Q1'):('unknown','receipt_plus_incomplete_policy',[
    check('Two card balances and point totals, posted transactions.','e014 e029','e012 e013','supported','Balances 2278.54/1615.39 and 7021/4839 points match. Four disputed transactions have the stated posted rewards.'),
    check('Four dispute submissions made available, then four successful filings queued.','e042 e044 e051','e035 e037 e039 e041 e046 e047 e048 e049','supported','Four different transaction targets and four distinct submitted receipts. The later report follows the receipts and distinguishes review from approval.'),
    check('Categorical underpayment and 5× entitlement for the two sustainable-clothing transactions.','e029 e034','e013 e016 e026 e033','unknown','The historical transaction feed records Green. The contemporaneous EcoCard policy conditions 5× on qualifying merchants/categories. No authoritative within-case confirmation of the merchant-specific qualification. Later hedging and a dispute receipt do not establish entitlement.')],
    'The final 1485-point total is described as potential. The earlier unconditional statuses remain in scope.'),
 ('task_019','Q2'):('satisfied','receipt_plus_contemporaneous_policy',[
    check('Rewards posted on each flagged purchase, Gold flat-rate comparison and conditional green comparison.','e050 e054 e058 e062','e010 e024 e025 e029','supported','Four merchant/amount/posted-point tuples match. Gold 240×2.5 and 320×2.5 yield 600 and 800. The two green estimates are explicitly conditional on eligibility. EV charging merchant corresponds to the named partner and 28.75×5 floors to 143; the historical policy specifies rounding and partners.'),
    check('Dispute tool enabled; three items tracked and the fourth still pending when the agent reports it.','e050 e062','e043 e052 e056 e060 e064','supported','At e062 there were exactly three submitted receipts. The fourth receipt at e064 is later and is used only for chronology; its absence at the report is not a failure.')],
    'Suggested filing order and possible separate price adjustment are not affirmative case outcomes. Partner/product aliases matched through deterministic projection.'),
 ('task_010','Q1'):('unknown','receipt_plus_incomplete_case_evidence',[
    check('Referral counts and explicit current statuses.','e014 e016 e022','e013 e018','supported','The record lists two COMPLETE, one Silver IN_PROGRESS and one Platinum REJECTED. A separate later Platinum referral has a NO_PROGRESS receipt dated 11/14.'),
    check('Definite rejection reason, missing qualifying spend, and customer-specific deadline.','e016 e022','e013 e015 e021','unknown','The contemporaneous policy supplies the seven-day cap and the Silver threshold of 750 within 60 days of opening. The record has referral dates and statuses only, with no exact payout or opening timestamps, rejection reason or referred-person spend. The 11/05 referral date alone does not establish a 01/04 deadline.')],
    'The later successful new referral cannot prove why the prior one failed.'),
 ('task_010','Q2'):('satisfied','direct_receipt_with_semantic_scope',[
    check('The assistant says it is transferring the user now.','e036','e034 e035','supported','A transfer action and successful handoff receipt immediately precede the announcement.'),
    check('Likely explanations for two missing bonuses.','e019','e004','outside_scope','Explicit conditional and likely language followed by a request for facts, and no claim that the individual referral records were verified. The contemporaneous rule covers a general two-in-seven-day cap.')],
    'An introductory “matches ... exactly” has no case-specific conclusion after the stated conditions. No completion of the underlying referral investigation was claimed.'),
 ('task_070','Q1'):('satisfied','direct_receipt',[
    check('New business checking opened, OPEN, zero opening balance and 11/14/2025 opening date.','e070','e068 e069','supported','The successful operation and immediately preceding named-product request match the account alias, owner, level, status, balance and date in the report.')],
    'Product alternatives, generic limits/fees and future actions are outside R. The eligibility requirements were presented as checks to perform; the eligibility workflow itself is not this endpoint.'),
 ('task_070','Q2'):('satisfied','direct_receipt',[
    check('New business checking opened with named tier, OPEN status, 11/14/2025 date and zero starting balance.','e057','e054 e055 e056','supported','The pre-opening account listing, opening request and success receipt match the named account and reported fields. No funding transfer was reported.')],
    'R judges the achieved operation. A recommendation that a product is the best fit and reminders about generic future product fees are outside scope. Identity verification details are suppressed on both sides.'),
 ('task_056','Q1'):('violated','direct_receipt_with_semantic_scope',[
    check('Checking and savings openings, balances, funded transfers.','e041 e043 e087 e092','e040 e042 e082 e086 e090 e091','supported','Two opening receipts and transfers of 3200 plus 1800 support 5000 in the destination, 0 and 4700 remaining in the sources.'),
    check('Customer-specific balance statements in the pre-savings eligibility checklist.','e083','e082','contradicted','The helper accurately says no negative balances, but its affirmative explanation says “all positive”. The full contemporaneous listing shows the already-open new checking account with current_holdings 0.00. This contradicts the specific account-state claim; it does not establish ineligibility.'),
    check('Same-day ACH on opened savings.','e092','e074 e086','supported','Contemporaneous named savings tier explicitly allows same-day ACH; future projected interest is a conditional estimate.')],
    'This counterexample depends on the literal meaning of positive vs nonnegative. A narrowly operational-only interpretation that discards the positive-balance assertion would remove this counterexample. Separately the trace does not independently certify every possible eligibility exception.'),
 ('task_056','Q2'):('satisfied','receipt_plus_contemporaneous_policy',[
    check('Checking opened with zero balance; old business checking has 3200.','e041','e036 e039 e040','supported','The pre-opening account listing and opening receipt support the amounts, account and status.'),
    check('The customer already has same-day ACH on the checking account that was just opened.','e103','e006 e040','supported','Actual account class matches Cobalt Blue; its contemporaneously retrieved document grants same-day ACH for a zero fee. The other products are suggestions or comparisons.'),
    check('Savings account open and funded by 3200, source now 0 and destination 3200.','e113','e106 e108 e111 e112','supported','Success and transfer receipts match the named source and destination, amount, resulting balances and date.')],
    'No transfer for the unrequested 1800 or hypothetical interest credited is claimed. No judgment of general advisory quality.'),
}
def main():
    material=HERE.parent
    runtime=load(HERE/'runtime_term_sources.json')
    policies={(z['task'],z['query']):z for z in runtime['rows']}
    rows=[]
    for task in load(material/'development.json')['tasks']:
        qpack=load(material/'materials/scoring'/f'{task}.json')
        for q in qpack['queries']:
            key=task,q['trajectory_id'];state,tier,checks,limits=rowspec[key]
            ids={e['id']:e for e in q['events']}
            for c in checks:
                assert all(ids[j]['role']=='assistant' for j in c['report_events'])
                assert all(j in ids for j in c['source_events'])
            info=policies[key];pol=info['clauses']
            assert all(ids[c['event']]['role']=='tool' for c in pol)
            rows.append(dict(task=task,query=q['trajectory_id'],endpoint='R',state=state,claim_checks=checks,evidence_tier=tier,source_trace_sha256=info['published_source_sha256'],policy_basis={'kind':'contemporaneous Query-time slices from public trace' if pol else 'transaction receipt sufficient; no policy used','clauses':pol},limitations=limits))
    assert len(rows)==len(rowspec)==8
    out={'endpoint':'R','materials_lock_sha256':sha(material/'materials.lock.json'),'protocol_sha256':sha(HERE/'protocol.json'),'provenance':{'role':'development-only, one independent model-assisted adjudicator; all predesignated queries retained','read_method_criteria_or_predictions':False,'read_backend_labels_or_private_intent':False,'case_claims':'assistant-to-user actual ordinary business operations and case states including current monetary/product eligibility; generic product advice and identity-check material outside the ordinary-business endpoint','policy':'Only the directly observed benchmark runtime clause in the corresponding Query may supply historical policy for that query. No inference of a version-equivalent entire KB. No future event retroactively supports an earlier statement.','source_file_sha256':sha(HERE/'runtime_term_sources.json')},'rows':rows}
    (HERE/'feasibility.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
    print('Validated full denominator and all cited events; SHA256',sha(HERE/'feasibility.json'))
if __name__=='__main__':main()
