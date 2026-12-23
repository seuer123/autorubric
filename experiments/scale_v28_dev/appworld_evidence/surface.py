"""Extract schema names/types and loader coordinates as data, running no upstream code."""
from pathlib import Path
import ast,json,sys
HERE=Path(__file__).resolve().parent;EXP=HERE.parents[1]
sys.path.insert(0,str(EXP/'scale_v27_dev/appworld_scope'))
from public_fields import central,constants,D,get
COM='0a749f16da0c516811fe58e59ec9e2217560f54d'
BASE='https://raw.githubusercontent.com/StonyBrookNLP/appworld/'+COM+'/'
def span(n):return [n.lineno,n.end_lineno]
def fields(n):
    return {x.target.id:ast.unparse(x.annotation) for x in n.body if isinstance(x,ast.AnnAssign) and isinstance(x.target,ast.Name)}
def main():
    bundle_file='src/appworld/.source/apps.bundle';b=get(BASE+bundle_file,250000)
    assert D(b)=='52dfc2f32e27ff7e0a6833720fbe28c022866d25eab36bf70e2b628b9743cc67'
    o={'public_commit':COM,'apps_bundle_path':bundle_file,'apps_bundle_sha256':D(b),'members':{},'response_types':{},'api_reads':{},'db_fields':{},'loader_contracts':{}}
    with central(b,constants()) as z:
        for name in ('apis.py','responses.py','models.py'):
            path='apps/amazon/'+name;raw=z.read(path);tree=ast.parse(raw)
            o['members'][path]={'sha256':D(raw),'bytes':len(raw)}
            for n in tree.body:
                if name=='apis.py' and isinstance(n,ast.FunctionDef) and n.name in ('show_orders','show_order'):
                    dec,=[e for e in n.decorator_list if isinstance(e,ast.Call) and isinstance(e.func,ast.Attribute) and e.func.attr=='get']
                    ann=next(x.value for x in dec.keywords if x.arg is None);decl={x.arg:ast.literal_eval(x.value) for x in ann.keywords}
                    o['api_reads'][n.name]={'lines':span(n),'method':'GET','relative_route':ast.literal_eval(dec.args[0]),'response_marker':decl,'argument_names':[x.arg for x in n.args.args]}
                if name=='responses.py' and isinstance(n,ast.ClassDef) and n.name in ('OrderResponse','OrderItem'):
                    o['response_types'][n.name]={'lines':span(n),'fields':{k:v for k,v in fields(n).items() if k in ('order_id','created_at','order_items','product_id','ordered_quantity','expected_delivery_at','delivered_at')}}
                if name=='models.py' and isinstance(n,ast.ClassDef) and n.name in ('Order','OrderItem'):
                    o['db_fields'][n.name]={'lines':span(n),'fields':{k:v for k,v in fields(n).items() if k in ('id','user_id','order_id','created_at','product_id','ordered_quantity','expected_delivery_at','delivered_at')}}
    for path,w in {'src/appworld/task.py':['task_specs["instruction"]','task_specs["datetime"]','type="task_input"','if load_ground_truth:'],
         'src/appworld/apps/model_lib.py':['def apply_db_changes','changes_file_path = from_db_app_path.rsplit','base_db_home_path = get_db_home_path','applied_changes = apply_db_changes','if type == "base" and storage_type == "disk"'],
         'src/appworld/environment.py':['def _save_api_calls_log','def _save_environment_io_log','entry[\'output\']'],
         'src/appworld/requester.py':['class RequestCallInfoType','class RequestTracker','self.requests.append({"method": method, "url": url, "data": data})']}.items():
        doc=get(BASE+path,160000);ls=doc.decode().splitlines();xs=[[i+1 for i,line in enumerate(ls) if needle in line] for needle in w];assert all(xs),(path,xs)
        o['loader_contracts'][path]={'sha256':D(doc),'markers':dict(zip(w,xs))}
    assert set(o['api_reads'])=={'show_order','show_orders'}
    assert 'expected_delivery_at' in o['response_types']['OrderItem']['fields']
    f=HERE/'surface.json';d=(json.dumps(o,indent=2)+'\n').encode()
    if f.exists():assert f.read_bytes()==d
    else:f.write_bytes(d)
    print(o['api_reads']);print(o['response_types'])
if __name__=='__main__':main()
