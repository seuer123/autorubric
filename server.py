#!/usr/bin/env python3
"""Run with python3 server.py; serves only the local computer."""
import argparse
import json
import mimetypes
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs, unquote
from lab.service import Lab

ROOT=Path(__file__).resolve().parent

def load_local_env():
    path=ROOT/'.env.local'
    if path.exists():
        for line in path.read_text().splitlines():
            line=line.strip()
            if not line or line.startswith('#') or '=' not in line:continue
            key,value=line.split('=',1)
            if key.startswith('RUBRIC_') or key=='OPENAI_API_KEY':
                os.environ.setdefault(key.strip(),value.strip().strip('"').strip("'"))

class Handler(BaseHTTPRequestHandler):
    server_version='RubricLab/0.1'

    def log_message(self,fmt,*args):
        # URL query strings can contain user data. Keep only method and status.
        pass

    def respond(self,value,status=200,content_type='application/json; charset=utf-8',filename=None):
        raw=json.dumps(value,ensure_ascii=False).encode() if content_type.startswith('application/json') else value
        self.send_response(status)
        self.send_header('Content-Type',content_type)
        self.send_header('Content-Length',str(len(raw)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'self'; connect-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'")
        if filename:self.send_header('Content-Disposition','attachment; filename="'+filename+'"')
        self.end_headers();self.wfile.write(raw)

    def valid_host(self):
        h=self.headers.get('Host','')
        port=self.server.server_address[1]
        return h in ('127.0.0.1:'+str(port),'localhost:'+str(port))

    def do_GET(self):
        if not self.valid_host():return self.respond({'error':'invalid_host','message':'仅允许本机访问。'},403)
        url=urlsplit(self.path);path=unquote(url.path);query=parse_qs(url.query)
        lab=self.server.lab
        try:
            if path=='/api/status':
                tasks=lab.list_tasks()
                return self.respond(dict(**lab.model.status(),offline_available=False,task_count=len(tasks),dataset_errors=lab.dataset_errors))
            if path=='/api/tasks':return self.respond({'tasks':lab.list_tasks()})
            if path in ('/api/tau-guide','/api/chinese-case'):
                from lab.pilot_view import read_json
                name='tau_chinese_guide.json' if path=='/api/tau-guide' else 'chinese_case.json'
                result=read_json(ROOT/'research'/name)
                if result is None:return self.respond({'error':'not_ready','message':'中文材料尚未准备完成。'},503)
                return self.respond(result)
            if path=='/api/web-pilot':
                from lab.pilot_view import web_overview
                try:
                    return self.respond(web_overview(ROOT))
                except FileNotFoundError:
                    return self.respond({'error':'not_ready','message':'网页实验材料尚未就绪。'},503)
            if path=='/api/coding-pilot':
                from lab.pilot_view import overview
                return self.respond(overview(ROOT))
            if path.startswith('/api/coding-pilot/tasks/'):
                from lab.pilot_view import task_view
                return self.respond(task_view(ROOT,path[len('/api/coding-pilot/tasks/'):]))
            if path=='/api/research':
                from lab.boundary import research_overview
                result=research_overview(ROOT)
                diagnostics=ROOT/'research/case_diagnostics.json'
                result['diagnostics']=json.loads(diagnostics.read_text(encoding='utf-8')) if diagnostics.exists() else {'cases':[], 'scope':'真实案例诊断尚未整理。'}
                return self.respond(result)
            if path=='/api/experiments':
                from lab.reporting import experiment_progress
                return self.respond(experiment_progress(ROOT,database=lab.store.path,experiment_id=query.get('experiment_id',[None])[0]))
            if path.startswith('/api/tasks/'):
                from lab.engine import selection_material,estimate_tokens
                task=lab.task(path.split('/')[-1])
                base=estimate_tokens(selection_material(task,[]))
                full=estimate_tokens(selection_material(task,[tr['id'] for tr in task['trajectories'] if tr['role']=='support']))
                task['budget_hint']={'context_bytes':base,'full_bytes':full,'suggested_bytes':base+int(.6*(full-base)),'unit':'material_utf8_bytes'}
                return self.respond(task)
            tid=query.get('task_id',[None])[0]
            if path=='/api/rubrics':return self.respond({'rubrics':lab.store.list('rubric',tid)})
            if path=='/api/runs':return self.respond({'runs':lab.store.list('run',tid)})
            if path=='/api/export':return self.respond(lab.export(tid),filename='rubric-lab-export.json')
            static={'/':'index.html','/index.html':'index.html','/app.js':'app.js','/style.css':'style.css'}
            if path in static:
                file=ROOT/'static'/static[path]
                if not file.exists():return self.respond({'error':'not_ready','message':'页面正在构建中。'},503)
                kind=mimetypes.guess_type(str(file))[0] or 'application/octet-stream'
                return self.respond(file.read_bytes(),content_type=kind+'; charset=utf-8')
            self.respond({'error':'not_found','message':'未找到页面。'},404)
        except (ValueError,KeyError,TypeError) as e:self.respond({'error':'invalid_request','message':str(e)},400)
        except Exception:self.respond({'error':'internal_error','message':'服务处理失败，请检查本地数据或重启服务。'},500)

    def do_POST(self):
        if not self.valid_host():return self.respond({'error':'invalid_host','message':'仅允许本机访问。'},403)
        origin=self.headers.get('Origin')
        port=self.server.server_address[1]
        if origin and origin not in ('http://127.0.0.1:'+str(port),'http://localhost:'+str(port)):
            return self.respond({'error':'invalid_origin','message':'禁止跨站请求。'},403)
        if self.headers.get_content_type()!='application/json':
            return self.respond({'error':'invalid_type','message':'请使用 JSON 请求。'},415)
        try:
            length=int(self.headers.get('Content-Length','0'))
            if length<2 or length>25_000_000:raise ValueError('请求内容过大或为空。')
            data=json.loads(self.rfile.read(length))
            if not isinstance(data,dict):raise ValueError('请求必须是 JSON 对象。')
            path=urlsplit(self.path).path;lab=self.server.lab
            if path=='/api/research/probe':
                from lab.boundary import run_boundary_probe
                result=run_boundary_probe(data,ROOT)
            elif path=='/api/import':result=lab.import_data(data)
            elif path=='/api/annotate':result=lab.annotate(data['task_id'])
            elif path=='/api/select':result=lab.select(data['task_id'],data.get('method','relations'),data.get('budget',16000),data.get('seed',0))
            elif path=='/api/rubrics':result=lab.rubric(data['task_id'],data.get('method','relations'),data.get('budget',16000),data.get('seed',0),data.get('mode','live'))
            elif path=='/api/evaluate':result=lab.evaluate(data['task_id'],data['rubric_id'],data['trajectory_id'],data.get('mode','live'))
            else:return self.respond({'error':'not_found','message':'未找到接口。'},404)
            self.respond(result)
        except (ValueError,KeyError,TypeError) as e:self.respond({'error':'invalid_request','message':str(e)},400)
        except Exception:self.respond({'error':'internal_error','message':'操作未完成。请检查数据格式；真实调用费用请查看记录。'},500)

def create_server(port=8765,database=None):
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    server.lab=Lab(ROOT,database)
    server.lab.model.disabled_reason='本轮仅使用 Codex 已保存的实验记录，模型 API 已禁用。'
    return server

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--port',type=int,default=8765)
    args=parser.parse_args()
    httpd=create_server(args.port)
    print('Rubric Lab 已启动：http://127.0.0.1:%s'%args.port,flush=True)
    print('本轮为 Codex 记录回放与本地演示模式，不读取密钥，模型 API 已禁用。按 Ctrl+C 停止。',flush=True)
    try:httpd.serve_forever()
    except KeyboardInterrupt:pass
    finally:httpd.server_close()
