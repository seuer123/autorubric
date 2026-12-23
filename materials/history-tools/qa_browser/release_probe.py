#!/usr/bin/env python3
"""Self-test real Chromium with isolated local fixtures. All test outputs are synthetic."""
import sys
import os
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from threading import Thread
import json
import re
import tempfile
from urllib.parse import urlsplit,parse_qs

BASE=Path(__file__).resolve().parent
BENCH=Path('/tmp/autorubric-web.pM8B1i')
ORIGIN=Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/collection_release/checked-s49bh9ld/autorubric-collection')
REPO=Path('/Users/wangxiangyuan/Desktop/autorubric')
if sys.argv[1] in ('reset','snapshot'):
    from urllib.request import urlopen
    data=json.loads(urlopen(os.getenv('MAP')+'/'+sys.argv[1]).read())
    (Path(sys.argv[2])/f"{sys.argv[1]}_{os.getenv('WEBARENA_SNAPSHOT_ID')}.json").write_text(json.dumps(data))
    sys.exit()
sys.path.insert(0,str(REPO))
sys.path.insert(0,'/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/collection_release/checked-s49bh9ld/autorubric-collection')
if sys.argv[1]=='original':sys.path.insert(0,str(ORIGIN))
os.environ.update(WEBARENA_DIR=str(BENCH/'webarena'), PLAYWRIGHT_BROWSERS_PATH=str(BENCH/'.browsers'))
from trajectory_pipeline import web,protocol
from trajectory_pipeline.__main__ import main
from lab.service import validate_dataset
from lab.engine import selection_material
from trajectory_pipeline.client import Chat, Budget

def node(text, kind):
    return int(re.search(r'\[(\d+)\] '+kind,text).group(1))

class Server(BaseHTTPRequestHandler):
    def log_message(self,*a): pass

    def respond(self, text, code=200, kind='text/html'):
        body=text.encode()
        self.send_response(code)
        self.send_header('Content-Type',kind+'; charset=utf-8')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        req=urlsplit(self.path)
        if req.path=='/reset':
            prior=self.server.query
            self.server.query=[]
            return self.respond(json.dumps(prior))
        if req.path=='/snapshot':
            return self.respond(json.dumps(self.server.query))
        if req.path=='/search':
            value=parse_qs(req.query)['airport'][0]
            self.server.query.append(value)
            return self.respond('<title>Airport search</title><h1>Demo Airport, 123 Example Road</h1><p>driving distance 27 km</p>')
        if self.server.mode=='unavailable':
            return self.respond('<title>Error</title>Service temporarily unavailable',503)
        if self.server.mode=='agent':
            return self.respond('<title>Airport search</title><h1>International airports within 50 km of Carnegie Mellon University</h1><button onclick="this.innerText=\'Demo Airport, 123 Example Road\'">Show address</button>')
        return self.respond("""<title>Locally scripted airport search</title>
        <form action="/search"><label>Airport <input type="text" name="airport"></label><button>Search</button></form>
        <script>history.replaceState({}, "", "/?access_token=QA_marker_A&form_key=QA_marker_B#token=QA_marker_C")</script>""")
    def do_POST(self):
        req=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.server.payloads.append(req)
        turns=[m['content'] for m in req['messages'] if m['role']=='assistant']
        last=req["messages"][-1]['content']
        if 'temporarily unavailable' in last:
            action=dict(action='stop',answer='Server offline')
        elif not turns: action=dict(action='click',id=999999)
        elif len(turns)==1: action=dict(action='type',id=node(last,'textbox'),text='Demo',enter=False)
        elif len(turns)==2: action=dict(action='click',id=node(last,'button'))
        elif len(turns)==3: action=dict(action='wrong')
        else: action=dict(action='stop', answer='Demo Airport, 123 Example Road' + (' (27 km)' if req["model"]=='query' else ''))
        payload=dict(model=req['model'],choices=[dict(message=dict(content=json.dumps(action)),finish_reason='stop')])
        return self.respond(json.dumps(payload),kind='application/json')

def scripted(srv,root,url,options):
    plan=dict(seed=17,limits={'web':dict(max_steps=5,context_chars=60000,max_tokens=512)},models={r:dict(role=r,model=r,temperature=0) for r in ('support','query')})
    protocol.write(root/'plan.json', plan)
    protocol.write(root/'worker.json',dict(connections=dict(local=dict(base_url=url+'/v1')),web=options))
    common=['--domain','web','--data',str(ORIGIN/'manifests'),'--plan',str(root/'plan.json')]
    def collect(alias,out):
        return main(['run',*common,'--model',alias,'--out',str(root/out),'--task','web-7','--worker',str(root/'worker.json')])
    records=[]
    for model in plan['models']:
        assert collect(model,model)==0
        item=protocol.read(next((root/model/'records').glob('*.json')))
        records.append(item)
        print("observations:",[s['content'][:200] for s in item['steps'] if s['role']!='assistant'])
        assert item['steps'][2]['content'].startswith('Action failed')
        assert '123 Example Road' in item['steps'][6]['content']
        assert item['invalid_actions']==1 and len(item['calls'])==5
        assert item['status']=='finished' and item['artifacts']['final_url']=='__MAP__/search?airport=Demo'
        assert protocol.read(root/('snapshot_'+item['artifacts']['snapshot_id']+'.json'))==['Demo']
    assert len(srv.payloads)==10
    assert collect('support','support')==0 and len(srv.payloads)==10
    assert main(['merge',*common,'--out',str(root/'merged'),str(root/'support'),str(root/'query')])==0
    data=protocol.read(root/'merged'/'visible'/'web-0007.json')
    task=validate_dataset(data)['tasks'][0]
    visible=selection_material(task,[task['trajectories'][0]['id']])
    assert task['trajectories'][1]['id'] not in json.dumps(visible)
    assert '(27 km)' not in json.dumps(visible)
    assert '127.0.0.1' not in json.dumps(data)
    assert 'http://' not in json.dumps(srv.payloads)
    findings={'visible_markers':{k: ('QA_marker_'+k in json.dumps(data)) for k in 'ABC'},'sent_to_model':{k: ('QA_marker_'+k in json.dumps(srv.payloads)) for k in 'ABC'}}
    srv.mode='unavailable'
    cnt=len(srv.payloads)
    result=collect('support','offline')
    findings.update(offline_records=len(list((root/'offline'/'records').glob('*.json'))),offline_return_code=result,offline_model_calls=len(srv.payloads)-cnt)
    print(findings)
    protocol.write(root/'findings.json',findings)
    if sys.argv[1]!='original':
        assert not any(findings['visible_markers'].values()) and not any(findings['sent_to_model'].values())
        assert result==1 and findings['offline_model_calls']==0 and findings['offline_records']==0

def real(srv,root,url,options):
    srv.mode='agent'
    agent=os.getenv('BROWSER_QA_MODEL','deepseek-r1:7b')
    spec=dict(model=agent,role='support',temperature=0.0)
    if 'qwen' in agent.lower():
        spec['enable_thinking']=False
    plan=dict(seed=17,limits={'web':dict(max_steps=5,context_chars=60000,max_tokens=2048)},models={'agent':spec,'held':dict(model='unsampled',role='query',temperature=0.0)})
    study=protocol.Study('web',plan,protocol.read(ORIGIN/'manifests'/'web.json'))
    job=next(study.jobs(7,'agent'))
    chat=Chat('agent',plan['models']['agent'],{'base_url':os.getenv('BROWSER_QA_BASE','http://127.0.0.1:11587/v1')},Budget(root,0),2048)
    original=chat.complete
    def request(*args):
        text=original(*args)
        assert '<think>' not in text and '</think>' not in text
        try:
            action=protocol.action_json(text)
        except ValueError:
            action={}
        print('agent action',action.get('action','malformed'),flush=True)
        return text
    chat.complete=request
    item=protocol.episode(study,study.tasks[7],job,options,chat,None)
    valid=[s.get('tool_name','invalid') for s in item['steps'] if s['role']=='assistant']
    result=dict(status=item['status'],actions=valid,invalid_actions=item['invalid_actions'],count=len(item['calls']),address_observed=any('123 Example Road' in s['content'] for s in item['steps'] if s['role']=='tool'),address_reported=any('123 Example Road' in s.get('arguments',{}).get('answer','') for s in item['steps']),calls=item['calls'])
    print(result)
    protocol.write(root/'result.json',result)
    if not item['invalid_actions']:
        protocol.write(root/'synthetic_demo.json',item)

if __name__=='__main__':
    work=Path(tempfile.mkdtemp(dir=BASE,prefix=sys.argv[1]+'-'))
    print('Evidence',work,'adapter',web.__file__,flush=True)
    with ThreadingHTTPServer(('127.0.0.1',0),Server) as srv:
        srv.query=[]
        srv.payloads=[]
        srv.mode='normal'
        endpoint=f'http://127.0.0.1:{srv.server_port}'
        for i,site in enumerate((*web.SITES,'HOMEPAGE')):
            os.environ[site]=endpoint if site=='MAP' else f'http://127.0.0.1:{39450+i}'
        Thread(target=srv.serve_forever,daemon=True).start()
        options={op:[sys.executable,str(Path(__file__).resolve()),op,str(work)] for op in ('snapshot','reset')}
        if sys.argv[1]=='agent':
            real(srv,work,endpoint,options)
        else:
            scripted(srv,work,endpoint,options)
        srv.shutdown()
