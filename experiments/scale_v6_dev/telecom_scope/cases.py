"""Rebuild the three descriptive examples from frozen sparse Support anchors, offline."""
from family_audit import HERE, read, dump, h


def example(uid, markers):
    path = HERE / 'support_anchors' / (uid + '.json')
    data = read(path)
    events = {e['position']: e for e in data['events']}
    out = {'support_id': uid, 'task_sha256': data['task_sha256'], 'prefix': data['prefix'],
           'source_url': data['source_url'], 'source_sha256': data['native_sha256'],
           'projected_sha256': h(path.read_bytes()), 'events': markers}
    return events, out


def pair(events, pos, owner, name):
    call = events[pos]['calls'][0]
    receipt = events[pos + 1]
    assert call['actor'] == owner and call['tool'] == name
    assert (receipt['matched_call'], receipt['requestor'], receipt['tool']) == (call['event'], owner, name)
    return call, receipt


def ids(row, key):
    return [x['hash'] for x in row['entities'] if x['field'] == key]


def field(row, group, path):
    return next(x['value'] for x in row[group] if x['path'] == path)


def main():
    e, bill = example('07d30e45-6048-4835-ab77-4caa5a158568',
                      [10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 23, 24, 25, 26])
    _, before = pair(e, 10, 'assistant', 'get_bills_for_customer')
    request, _ = pair(e, 14, 'assistant', 'send_payment_request')
    pair(e, 17, 'user', 'check_payment_request')
    pair(e, 19, 'user', 'make_payment')
    _, after = pair(e, 24, 'assistant', 'get_details_by_id')
    assert field(before, 'states', '[3].status') == 'overdue'
    assert field(before, 'numeric_fields', '[3].total_due') == 65
    assert ids(before, 'bill_id')[3] == ids(request['arguments_summary'], 'bill_id')[0] == ids(after, 'bill_id')[0]
    assert field(after, 'states', 'status') == 'paid' and field(after, 'numeric_fields', 'total_due') == 65
    assert e[13]['role'] == 'user' and e[13]['public_terms']['explicit_yes']
    assert e[16]['public_speech'] and e[16]['public_terms']['status_paid'].lower() == 'awaiting payment'
    assert e[26]['public_speech'] and e[26]['public_terms']['status_paid'].lower() == 'paid'
    bill['interpretation'] = '同一笔65美元账单在明细中由逾期变为已付。客服发单、用户付款、客服复查并告知各有时序与角色。已付结论不能直接证明设备恢复。'

    e, mms = example('7ba4840c-62ac-4467-9a56-2176d9260f5e', [13, 14, 17, 18, 19, 20, 23, 24, 29, 30, 37, 38])
    call, result = pair(e, 18, 'assistant', 'refuel_data')
    assert field(call['arguments_summary'], 'numeric_fields', 'gb_amount') == 2
    assert e[13]['role'] == 'user' and '2 GB' in e[13]['explicit_unit_expressions']
    assert e[14]['role'] == 'assistant' and {'$2.00', '$4.00', '2 GB'} <= set(e[14]['explicit_unit_expressions'])
    assert e[17]['role'] == 'user' and e[17]['public_terms']['explicit_yes']
    for i in (17, 19, 20):
        assert {'$4.00', '2 GB'} <= set(e[i]['explicit_unit_expressions'])
    for p in (23, 29, 37):
        _, test = pair(e, p, 'user', 'can_send_mms')
        assert test['receipt_kind'] == 'returned_no_dispatcher_error'
        key = 'device_problem_persists_wording' if p < 37 else 'device_problem_resolved_wording'
        assert key in test['public_terms']
    mms['interpretation'] = '先问量、报价、应答后充值。回执显示2GB和4美元。前两次设备检查仍无法发彩信，第三次才可发。行政写入成功、能力检查返回、终端功能恢复有不同的观测。'

    e, roaming = example('d8083b15-dad5-46fc-959e-3cf8aaaf819f', list(range(6, 17)))
    _, before = pair(e, 6, 'assistant', 'get_details_by_id')
    call, _ = pair(e, 8, 'assistant', 'enable_roaming')
    assert ids(before, 'line_id') == ids(call['arguments_summary'], 'line_id')
    assert field(before, 'numeric_fields', 'roaming_enabled') is False
    assert e[8]['speech_and_calls'] and e[10]['public_speech'] and 'ask_to_verify' in e[10]['public_terms']
    pair(e, 11, 'user', 'check_network_status')
    pair(e, 13, 'user', 'toggle_roaming')
    pair(e, 15, 'user', 'run_speed_test')
    roaming['interpretation'] = '先查到同一线路运营商漫游关闭，随后客服开通并请用户核验。用户侧设备开关及测速是另外两个动作。'
    dump(HERE / 'cases.json', {'purpose': 'Descriptive Support-only evidence chains; no performance/target labels.',
                              'coordinate': 'mN indexes the zero-based original messages list. cK indexes a tool call in that message.',
                              'rows': [bill, mms, roaming]})
    print('3 source-linked Support cases verified')


if __name__ == '__main__':
    main()
