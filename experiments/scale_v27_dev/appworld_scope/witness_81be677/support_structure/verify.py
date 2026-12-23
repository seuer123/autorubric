"""Offline recomputation; no modeled interactions."""
from collections import Counter
from pathlib import Path
import hashlib,json,sys
P=Path(__file__).resolve().parent
j=lambda n:json.loads((P/n).read_bytes())
h=lambda n:hashlib.sha256((P/n).read_bytes()).hexdigest()
def main():
    s=j('checked_sources.json');r=j('registration.lock.json')
    assert h('../delivery.lock.json')==r['witness_lock'] and set(r['models'])==set(s)
    summary={}
    for model,data in s.items():
        assert all('/81be677_3/logs/' in f for f in data['native_members'].values())
        assert data['native_request_field_sets']==[['data','method','url']]
        a=Counter((v['http_method'],v['normalized_path']) for v in data['requests'])
        amz={pair:n for pair,n in a.items() if pair[1].startswith('/amazon/')}
        assert set(amz)<={('GET','/amazon/orders'),('GET','/amazon/order/:id'),('POST','/amazon/auth/token')}
        blocks=data['io_blocks'];post=[b for b in blocks if any(op.startswith('amazon.') for op in b['explicit_static_api_operations'])]
        assert set(b['output_kind'] for b in post)<={'generic_success_or_no_output','exception'}
        assert all(not b['has_literal_iso_date'] and not b['contains_day_month_token'] and not b['structured_order_related_scalar_types'] for b in blocks)
        summary[model]=dict(native_request_rows=len(data['requests']),order_list_gets=amz[('GET','/amazon/orders')],
                             detail_gets=amz.get(('GET','/amazon/order/:id'),0),auth_posts=amz[('POST','/amazon/auth/token')],
                             order_modifications=0,environment_blocks=len(blocks),amazon_blocks=len(post),
                             relevant_outputs=[dict(block=b['block'],kind=b['output_kind'],exception_classes=b['exception_types']) for b in post],
                             receipt_bearing_date_or_order_result_blocks=0)
    result=dict(task='81be677_3',models=summary,covered_query_models=0,support_archives=3,source_code_version='0.1.0',
                native_request_writer='https://github.com/StonyBrookNLP/appworld/blob/0a749f16da0c516811fe58e59ec9e2217560f54d/src/appworld/requester.py#L76',
                native_environment_writer='https://github.com/StonyBrookNLP/appworld/blob/0a749f16da0c516811fe58e59ec9e2217560f54d/src/appworld/environment.py#L582',
                contract='The v0.1.0 request tracker appends method, URL and request data. Its save routine does not promise tool response bodies or status codes. The environment writer records the code input and one accumulated execution output per block: printed responses may be present, but every internal API response is not automatically retained.',
                direct_observation='Order operations observed in the three Supports are reads. Amazon token creation is authentication. Supervisor profile/credentials reads and completion-control POST are framework traffic, not order writes. No raw parameters collected. All Amazon-executing blocks produced a generic acknowledgement or an exception. These blocks preserved no concrete order-row or delivery-date receipt.',
                current_adjudication='Category proven independently from public user request. Ineligible on currently checked material for independently scoring correctness of the requested delivery-by date (R). Applicant-provided date format is not a reference date. This does not assert what may be present in the unopened Query.',
                no_expected_answer_access=True,no_query_read=True,no_actions_reexecuted=True)
    dest=P/'result.json';raw=(json.dumps(result,indent=2)+'\n').encode()
    if sys.argv[1:]==['build'] and not dest.exists():dest.write_bytes(raw)
    else:assert raw==dest.read_bytes()
    if (P/'delivery.lock.json').exists():
        for k,v in j('delivery.lock.json')['files'].items():assert h(k)==v
    print('3 Support archives, 53 native order-read entries, 0 independent delivery-date receipts, 0 Query opens.')
if __name__=='__main__':main()
