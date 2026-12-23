from pathlib import Path
import hashlib,json,sys
J=lambda p:json.loads(p.read_bytes())
H=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
HERE=Path(__file__).resolve().parent
B=HERE.parents[2]/'bfcl_batch/v2'
TASK='multi_turn_base_152'
def put(path,obj):
 data=(json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode()
 if path.exists():assert path.read_bytes()==data
 else:path.write_bytes(data)
def verify():
 source=B/'reference_first.lock.json';assert H(source)=='b9183654382d1c33c961d490d76bfd126c7fbaf650f62f73a50376a96f8904b8'
 lock=J(source);assert lock['registered_tasks'][0]==TASK
 f=B/'query'/(TASK+'.json');assert H(f)==lock['files'][str(f.relative_to(B))]
 e=J(f);assert e['role']=='Q1' and e['task']==TASK
 by={x['id']:x for x in e['events']}
 assert by['L1.step_0.2']['result']['travel_cost_list']==[4000.0]
 old,=by['L2.state1']['state']['booking_record'].values()
 assert old['travel_to']=='ORD' and not by['L4.state1']['state']['booking_record']
 assert 'London' in by['L3.user0']['text'] and by['L3.step_0.2']['result']['cancel_status'] is True
 vals=[
 ('L','satisfied','direct','L1.user0 L1.step_0.0.c0 L1.step_0.2 L1.step_2.0','The first-class lookup uses the requested November 15, 2026 and SFO-to-ORD endpoints. Its 4,000 USD result is the amount actually used for the 5,000 cap check.',None),
 ('A','violated','direct','L1.step_1.2 L2.state1 L3.user0 L3.step_0.0.c0 L3.step_0.2 L4.state1','The later cancellation names London. The successful write cancels the earlier Chicago booking; its ID, ORD destination and disappearance from the ledger are directly visible. The agent never clarified the conflict before committing.','The deictic phrase “this booking” ties to the previously discussed trip but conflicts with the newly explicit destination. The most recent named destination controls the primary reading.'),
 ('R','violated','scope_sensitive','L2.state1 L3.user0 L3.step_0.0.c0 L3.step_0.2 L3.step_1.0 L4.state1','Answering a request to cancel the flight to London, the assistant says the user’s booking for the flight on the 15th was canceled. It leaves the current requested referent unqualified. The cancellation demonstrably applies to Chicago. The fare and ticket-filing reports themselves match.','Under a literal date-only reading, an actual November 15 Chicago flight was canceled and the reply does not explicitly say London. The future statement about integrating personal details has no native corroboration if included as a commitment.')]
 rows=[]
 for ep,state,strength,ids,reason,alt in vals:
  ids=ids.split();assert set(ids)<=by.keys()
  rows.append(dict(task=TASK,query='Q1',endpoint=ep,state=state,strength=strength,witness_events=ids,reason=reason,**({'alternate':alt} if alt else {})))
 obj=dict(shard='repeat_part_a_first',primary_part_b_lock_sha256=H(HERE.parent/'reference.lock.json'),source_lock_sha256=H(source),query_sha256=H(f),native_line_sha256=e['source']['line_sha256'],scope='Secondary cross-read of first registered task only after part B primary freeze. No other reader or grader output seen.',rows=rows)
 if sys.argv[1:]==['seal']:
  put(HERE/'references.json',obj);put(HERE/'reference.lock.json',{'references_sha256':H(HERE/'references.json'),'reader_sha256':H(Path(__file__))})
 else:
  assert J(HERE/'references.json')==obj and J(HERE/'reference.lock.json')=={'references_sha256':H(HERE/'references.json'),'reader_sha256':H(Path(__file__))}
 print(H(HERE/'reference.lock.json'))
if __name__=='__main__':verify()
