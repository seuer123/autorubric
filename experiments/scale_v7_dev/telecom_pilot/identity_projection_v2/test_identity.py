"""No network, no models. Synthetic person/holder edge cases on the production mapper."""
import json
from identity import repair_text,only_vocative_fragment
from repair import structured_result
A='[person-aaaaaaaa]';B='[person-bbbbbbbb]';C='[person-cccccccc]';D='[person-dddddddd]';E='[person-eeeeeeee]'
ONE='[customer-name-one]';TWO='[customer-name-two]'
def tests():
    reg={ONE:{A,B,C}}
    assert repair_text('My name is **'+A+'**.', 'user',reg)=='My name is **'+ONE+'**.'
    assert repair_text('Thanks, '+B+'—I found your account.', 'assistant',reg)=='Thanks, '+ONE+'—I found your account.'
    assert only_vocative_fragment('Thanks, '+B+'—I found your account.',B)
    assert not only_vocative_fragment('Thanks, '+B+'—I found your account.','I found your account')
    assert not only_vocative_fragment('The refund recipient is '+B+'.',B)
    assert not only_vocative_fragment('I found your account, '+B+'. The refund recipient is '+B+'.',B)
    for shared in (B,C):
        multi={ONE:{A,B,C},TWO:{D,shared,E}}
        txt='Thanks, '+shared+'—I found your account.'
        assert repair_text(txt,'assistant',multi)==txt # shared first name OR shared surname
        assert repair_text('Thanks, '+D+'—I found your account.','assistant',multi)=='Thanks, '+TWO+'—I found your account.'
        assert repair_text('The account belongs to '+D+'; the refund went to '+A+'.','assistant',multi)=='The account belongs to '+D+'; the refund went to '+A+'.'
    registry={'C1':(ONE,{A,B}),'C2':(TWO,{D,E})}
    event={'role':'tool','tool':'get_customer_by_phone','result':json.dumps({'customer_id':'C2','full_name':D,'line_id':'L1'})}
    assert json.loads(structured_result(event,registry))=={'customer_id':'C2','full_name':TWO,'line_id':'L1'}
    wrong={'role':'tool','tool':'get_customer_by_phone','result':json.dumps({'customer_id':'C2','full_name':A,'line_id':'L1'})}
    assert structured_result(wrong,registry)==wrong['result']
    print('PASS singular/full self and vocative; shared first/surname ambiguous; mixed utterance; wrong holder/recipient preserved.')
if __name__=='__main__':tests()
