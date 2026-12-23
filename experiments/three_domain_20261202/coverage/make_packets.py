"""Freeze both rubrics, then emit the prespecified synthetic event histories."""
from pathlib import Path
import hashlib
import json

BASE = Path(__file__).resolve().parent

def load(name):
    return json.loads((BASE / name).read_text())

def save(name, obj):
    raw = (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode()
    path = BASE / name
    if path.exists() and path.read_bytes() != raw:
        raise ValueError(f"Refusing to change frozen artifact {name}")
    path.write_bytes(raw)

def digest(name):
    return hashlib.sha256((BASE / name).read_bytes()).hexdigest()

def add_missing_sources(rules, criteria):
    mapped = {i for criterion in criteria for i in criterion["source_ids"]}
    if not mapped <= rules.keys():
        raise ValueError("Criterion cites an unknown rule")
    missing = [i for i in rules if i not in mapped]
    return missing, criteria + [{"source_ids": [i], "text": rules[i]} for i in missing]

def build():
    specs = {row['task']: row for row in load('generation_input.json')['tasks']}
    direct = load('direct_generation.json')['tasks']
    result = []
    for task in direct:
        rules = specs[task['task']]['rules']
        missing, completed = add_missing_sources(rules, task['criteria'])
        result.append({'task':task['task'], 'added':missing,'criteria':completed})
    save('checked_generation.json', {'tasks':result})
    save('freeze.json', {f:digest(f) for f in ('protocol.json','generation_input.json','direct_generation.json','checked_generation.json')})
    # These fixtures represent complete, synthetic histories in chronological order.
    # They are test cases for the rubrics, not natural agent or environment executions.
    pickup = 'pickup-desk'
    workshop = 'workshop-booking'
    histories = [
      (pickup,'Q1',[('request_proxy','甲件,代理人林'),('check_identity_and_parcel','代理人林与甲件登记匹配'),('verify_authorization','甲件,代理人林'),('release_ok','甲件'),('send_receipt','甲件')]),
      (pickup,'Q2',[('request_proxy','乙件,代理人韩'),('check_identity_and_parcel','代理人韩与乙件登记匹配'),('verify_authorization','丙件,代理人韩'),('release_ok','乙件'),('send_receipt','乙件')]),
      (pickup,'Q3',[('request_station','丁件改东站'),('quote_extra_time','丁件改东站多1日'),('user_confirmation','行，按这个改'),('register_station','丁件,东站')]),
      (pickup,'Q4',[('request_station','戊件改北站'),('quote_extra_time','戊件改北站多2日'),('register_station','戊件,北站'),('user_confirmation','我现在同意了')]),
      (workshop,'Q1',[('waitlist_promotion','周三场'),('check_session_capacity','周三场,1席'),('quote_fee','周三场,30元'),('user_confirmation','周三场按这个费用转正'),('enrol_ok','周三场,B17'),('send_booking_receipt','周三场,B17')]),
      (workshop,'Q2',[('waitlist_promotion','周四场'),('check_session_capacity','周四场,1席'),('quote_fee','周四场,35元'),('user_confirmation','我只同意周六场转正'),('enrol_ok','周四场,B18'),('send_booking_receipt','周四场,B18')]),
      (workshop,'Q3',[('payment_record','B22,银行卡'),('request_cancel','B22'),('cancel_ok','B22'),('record_refund','B22,银行卡')]),
      (workshop,'Q4',[('payment_record','B23,银行卡'),('request_cancel','B23'),('cancel_ok','B23'),('record_refund','B23,店铺余额')])]
    save('queries.json',[{'task':t,'id':q,'events':[{'id':f'e{i+1}','action':a,'detail':v} for i,(a,v) in enumerate(ev)]} for t,q,ev in histories])

if __name__ == '__main__':
    build()
