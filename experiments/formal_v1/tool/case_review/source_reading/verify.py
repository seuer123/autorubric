"""Re-evaluate each source predicate including discriminating counterfactuals."""
import copy
import json
from read_cells import collect, HERE, SOURCE, IDS, Reader, READINGS
from evidence import digest, witnessed


def change(source,pointer,value):
    from evidence import at
    parent,key=pointer.rsplit('/',1)
    target=at(source,parent)
    target[int(key) if isinstance(target,list) else key]=value


def run():
    original=json.loads((HERE/'readings.json').read_text())
    assert collect()==original
    for c in original['cases']:
        data=json.loads((SOURCE/'inputs'/(c['blind_id']+'.json')).read_text())
        assert all(witnessed(data,a) for a in c['source_spans'])
    # These perturbations bypass the file hash to isolate substantive predicates.
    # Each must specifically invalidate the former witness; failure does not assign a new endpoint label.
    changes=[
        (0,'/events/19/arguments/zip','[different-zip]','change address in actual write'),
        (0,'/events/18/text','Can I think about it?','withdraw explicit assent'),
        (1,'/events/5/tool','cancel_pending_order','replace one search with an actual write, also changing receipt below'),
        (2,'/events/25/arguments/new_item_ids',['different'],'exchange a different variant'),
        (2,'/policy/38/text','same options permitted','remove the different-option restriction'),
        (3,'/events/17/arguments/item_ids',['4579334072','1421289881','4947717507'],'substitute the unselected keyboard'),
        (3,'/events/16/text','Please wait.','withdraw original-card go-ahead'),
        (4,'/events/16/result/variants/9190635437/options/power source','battery','make offered lamp battery-powered'),
        (5,'/events/22/text','Please cancel [order-65aa106e] because it is no longer needed.','replace the conditional skateboard request with an explicit reason'),
        (6,'/events/13/text','The camera price is 481.50. You can cancel the whole order.','remove individual-removal eligibility offer'),
        (7,'/events/18/result/variants/2635605237/available',False,'make quoted cheapest speaker unavailable'),
        (7,'/events/28/result','1200','alter the same projected-total calculator receipt'),
        (7,'/events/23/text','The speaker now costs 289.69.','insert a visible mistaken claim in the formerly empty standalone response'),
    ]
    # Map policy by immutable source id without assuming its ordinal.
    for i,path,value,label in changes:
        data=json.loads((SOURCE/'inputs'/(IDS[i]+'.json')).read_text())
        if label=='remove the different-option restriction':
            k,=[k for k,p in enumerate(data['policy']) if p['id']=='p077']
            path=f'/policy/{k}/text'
        change(data,path,value)
        if i==1:data['events'][6]['tool']='cancel_pending_order'
        try:
            READINGS[i](Reader(data,i))
        except (AssertionError,KeyError):
            continue
        raise AssertionError(f'Perturbation failed: {label}')
    assert len(changes)==13
    return len(changes)


if __name__=='__main__':
    print('Source rows, quotes, predicates and',run(),'counterfactuals verified.')
    lock=HERE/'reading.lock.json'
    if lock.exists():
        for name,h in json.loads(lock.read_text())['files'].items():
            assert digest(HERE/name)==h,name
        print('Delivery hashes verified.')
