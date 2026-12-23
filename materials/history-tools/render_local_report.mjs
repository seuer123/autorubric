import { spawn } from 'node:child_process';
import { mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { setTimeout as delay } from 'node:timers/promises';

const [report, prefix] = process.argv.slice(2);
const profile = await mkdtemp(join(tmpdir(), 'thesis-chrome-'));
const proc = spawn('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', [
  '--headless', '--disable-gpu', '--no-first-run', '--disable-extensions', '--hide-scrollbars',
  '--remote-debugging-port=0', '--user-data-dir=' + profile, 'about:blank'
], {stdio:'ignore'});
try {
  let port;
  for (let i = 0; i < 100 && !port; i++) {
    try {port = (await readFile(join(profile,'DevToolsActivePort'),'utf8')).split('\n')[0];}
    catch {await delay(100);}
  }
  if (!port) throw new Error('No browser debugging port');
  const pages = await (await fetch('http://127.0.0.1:'+port+'/json/list')).json();
  const ws = new WebSocket(pages.find(p => p.type==='page').webSocketDebuggerUrl);
  await new Promise((resolve,reject) => {ws.onopen=resolve; ws.onerror=reject;});
  const pending = new Map();
  let next = 0;
  ws.onmessage = ({data}) => {
    const r=JSON.parse(data);
    if (!pending.has(r.id)) return;
    const [resolve,reject]=pending.get(r.id);pending.delete(r.id);
    if (r.error) reject(new Error(r.error.message)); else resolve(r.result);
  };
  const send=(method,params={})=>new Promise((resolve,reject)=>{
    const id=++next;pending.set(id,[resolve,reject]);ws.send(JSON.stringify({id,method,params}));
  });
  await send('Page.enable');
  for(const [w,h] of [[1100,850],[390,800]]){
    await send('Emulation.setDeviceMetricsOverride',{width:w,height:h,deviceScaleFactor:1,mobile:w<600});
    await send('Page.navigate',{url:pathToFileURL(report).href});
    for(let i=0;i<100;i++){
      const r=await send('Runtime.evaluate',{expression:"document.readyState === 'complete' && !!document.querySelector('main h1')"});
      if (r.result.value) break;
      await delay(40);
    }
    const r=await send('Runtime.evaluate',{expression:"({width:innerWidth,doc:document.documentElement.scrollWidth,main:document.querySelector('main').getBoundingClientRect().width})",returnByValue:true});
    const v=r.result.value;
    if (v.width!==w || v.doc>w || v.main>w) throw new Error('Layout overflow '+JSON.stringify(v));
    const screen=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});
    await writeFile(prefix+'-'+w+'.png',Buffer.from(screen.data,'base64'));
    process.stdout.write(JSON.stringify(v)+'\n');
  }
  ws.close();
} finally {
  proc.kill();
  await new Promise(resolve => {if (proc.exitCode!==null || proc.signalCode!==null) resolve(); else proc.once('exit',resolve);});
  await rm(profile,{recursive:true,force:true,maxRetries:4,retryDelay:120});
}
