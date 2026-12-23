import json
import unittest
from selector import collect,select,single_shell,field,outputs,target_path

def value(s):
    n=len(s.encode())
    return {'source_bytes':n,'parts':[[0,n,s]] if s else []}
P='/tmp_workspace/results/answer.json'
M='/memory/answer.json'
def view(actions,omit=(),objective='Write the completed result to '+P+'.'):
    events=[{'pos':1,'id':'u1','role':'user','text':value(objective),'calls':[]}]
    for i,(name,args,text,fail) in enumerate(actions):
        ix=2+2*i
        call={'id':f'k{i}','name':name,'arguments':value(json.dumps(args,separators=(',',':'),sort_keys=True))}
        events.append({'pos':ix,'id':f'e{ix}','role':'assistant','text':value(''),'calls':[call]})
        events.append({'pos':ix+1,'id':f'e{ix+1}','role':'toolResult','tool':name,'link':call['id'],'is_error':fail,'text':value(text),'calls':[]})
    return {'events':[e for e in events if e['pos'] not in omit],'omitted_event_ranges':[[v,v] for v in omit]}
def write(p=P):return ('write',{'path':p,'content':'{}'},'Successfully wrote 2 bytes to '+p,False)
def read(p=P):return ('read',{'path':p},'{}',False)
def shell(command,text,fail=False):return ('exec',{'command':command},text,fail)

class WitnessTest(unittest.TestCase):
    def test_target_and_chronology(self):
        self.assertIn('target_write_then_read_content',collect(view([write(),read()]))['unit_classes'])
        for body in ([read(),write()],[write(),read(M)],[write(),shell('python private.py','ok'),read()],[write(),shell('echo hi','hi'),read()]):
            self.assertNotIn('target_write_then_read_content',collect(view(body))['unit_classes'])
        self.assertNotIn('target_write_then_read_content',collect(view([write(),shell('pwd','/'),read()],omit=[4,5]))['unit_classes'])
    def test_arguments_are_not_receipts(self):
        for acts in ([('write',{'path':P},'success',False)],[('write',{'path':P},'Successfully wrote 2 bytes to '+M,False)],[read(M)],[shell('echo '+P,'{}')],[shell('cat '+P+' | wc -c','2')]):
            self.assertFalse(collect(view(acts))['unit_classes'])
    def test_validator(self):
        k='python3 -m json.tool '+P
        self.assertEqual(collect(view([shell(k,'{}')]))['unit_classes'],['target_syntax_acceptance'])
        self.assertEqual(collect(view([shell(k,'JSONDecodeError: expecting value',True)]))['unit_classes'],['target_validator_rejection_or_inaccessible'])
        self.assertFalse(collect(view([shell(k,'Looks good!')]))['unit_classes'])
        self.assertIsNone(single_shell('cat '+P+'; echo ok'))
    def test_truncated_field_and_scope(self):
        raw='{"content":"abcde","path":"/tmp_workspace/results/answer.json"}'
        n=len(raw)
        self.assertEqual(field({'source_bytes':n,'parts':[[0,5,raw[:5]],[16,n,raw[16:]]]},'path'),P)
        self.assertIsNone(field({'source_bytes':n,'parts':[[0,5,raw[:5]],[27,n,raw[27:]]]},'path'))
        v=view([]); rules=outputs(v['events'])
        self.assertEqual(target_path(P,rules),P)
        self.assertIsNone(target_path('/tmp_workspace/results/stray.txt',rules))
    def test_no_gain_falls_back(self):
        v=view([read()])
        result=select({s:v for s in ['S1','S2','S3','S4']})
        self.assertEqual(result['candidate'],['S1','S2'])
        self.assertEqual(result['selection_tier'],'fallback')

if __name__=='__main__':unittest.main()
