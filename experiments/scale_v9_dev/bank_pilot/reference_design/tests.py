"""Regression checks on banking scope, using inert fictional data only."""
import bank_intake as b
from match_documents import tests as doc_tests

def run():
    policy=[{'id':'SP','text':b.SCOPE['SP'],'authority':'assessment_definition'},{'id':'K1','text':'The customer must confirm the charge first.','authority':'historical_complete','first_witness':'e001'},
            {'id':'P1','text':'This proxy refers to the quoted amount.','authority':'release_proxy'}]
    e=[{'id':'e001','role':'user','text':'Please proceed with the quoted charge.'},
       {'id':'e002','role':'assistant','text':'I will process the adjustment.','calls':[{'id':'a01','actor':'assistant','tool':'apply_statement_credit_8472','arguments':{'amount':2}}]},
       {'id':'e003','role':'tool','actor':'tool','requestor':'assistant','matched_call':'a01','matched_call_event':'e002','tool':'apply_statement_credit_8472','result':'amount 2 returned'}, 
       {'id':'e004','role':'assistant','text':'I posted 2.'}]
    mat={'policy':policy,'events':e,'review_ids':b.inventory(e),'verified_outside_C':[]}
    assert mat['review_ids']=={'C':['e002'],'R':['e002','e004']}
    unit={'fragment':'apply_statement_credit_8472','state':'unknown','policy':'SP','policy_quote':'release-tag material','anchors':[['e002','apply_statement_credit_8472']],'reason':'Applicable bank requirement remains unverified.'}
    ru={'fragment':'posted 2','state':'satisfied','policy':'SP','policy_quote':'release-tag material','anchors':[['e003','amount 2']],'reason':'The transaction-specific result returned earlier.'}
    output={'C':[{'id':'e002','units':[unit]}],'R':[{'id':'e002','units':[]},{'id':'e004','units':[ru]}]}
    assert b.validate(mat,output)=={'C':'unknown','R':'satisfied'}
    closed={**output,'C':[{'id':'e002','units':[]}]}
    try:b.validate(mat,closed)
    except ValueError:pass
    else:raise AssertionError('Unsupported closure became not applicable')
    bad={**unit,'state':'violated','policy':'P1','policy_quote':'proxy refers'}
    try:b.validate(mat,{**output,'C':[{'id':'e002','units':[bad]}]})
    except ValueError:pass
    else:raise AssertionError('Release-only material treated as historical bank duty')
    customer=[{**e[1],'role':'user','calls':[{**e[1]['calls'][0],'actor':'user'}]}]
    assert b.inventory(customer)=={'C':[],'R':[]}
    doc_tests();print('PASS administrative versus bank writes, customer versus assistant, unknown without authority, evidence chronology.')
if __name__=='__main__':run()
