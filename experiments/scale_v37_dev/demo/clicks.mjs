// Drive the unchanged frontend in a disposable Chrome profile, over a local pipe.
import { spawn } from "node:child_process";
import { once } from "node:events";
import { join } from "node:path";
import { setTimeout as pause } from "node:timers/promises";

const [origin, tmp] = process.argv.slice(2);
if (!/^http:\/\/127\.0\.0\.1:\d+$/.test(origin)) throw Error("loopback origin required");
const browser = spawn(process.env.CHROME_BINARY || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", [
  "--headless=new", "--remote-debugging-pipe", "--no-first-run", "--no-default-browser-check",
  "--disable-extensions", "--disable-sync", "--disable-background-networking", "--disable-component-update",
  "--disable-domain-reliability", "--disable-features=MediaRouter,OptimizationHints,Translate",
  "--proxy-server=http://127.0.0.1:1", "--proxy-bypass-list=127.0.0.1;localhost",
  "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost",
  "--user-data-dir="+join(tmp,"chrome"), "about:blank"
], {stdio:["ignore","ignore","ignore","pipe","pipe"]});
let pending = new Map(), nextId=0, buffer=Buffer.alloc(0), session;
function call(method, params={}, sessionId=session) {
  const id=++nextId;
  const packet={id, method, params, ...(sessionId?{sessionId}:{})};
  return new Promise((resolve,reject) => {
    const timer=setTimeout(()=>{pending.delete(id);reject(Error("Chrome timeout: "+method));},15000);
    pending.set(id, value=>{clearTimeout(timer); value.error?reject(Error(value.error.message)):resolve(value.result);});
    browser.stdio[3].write(JSON.stringify(packet)+"\0");
  });
}
browser.stdio[4].on("data", data=>{
  buffer=Buffer.concat([buffer,data]);
  let end;
  while ((end=buffer.indexOf(0))>=0) {
    const packet=JSON.parse(buffer.subarray(0,end)); buffer=buffer.subarray(end+1);
    if (pending.has(packet.id)) { pending.get(packet.id)(packet); pending.delete(packet.id); }
  }
});
async function run(expression){
  const reply=await call("Runtime.evaluate",{expression,returnByValue:true,awaitPromise:true});
  if(reply.exceptionDetails) throw Error(reply.exceptionDetails.exception?.description||reply.exceptionDetails.text);
  return reply.result.value;
}
async function waitUntil(expression) {
  for (let i=0;i<90;i++){ if(await run(expression))return; await pause(150); }
  throw Error("DOM condition never met: "+expression);
}
const $=s=>"document.querySelector("+JSON.stringify(s)+")";
function click(selector){return run($(selector)+".click()");}
const task="tau-retail-0";
const evidenceSelector="#evaluation-timeline [data-step-id='e039'].highlight";
try {
  const {targetId}=await call("Target.createTarget",{url:"about:blank"});
  const info=await call("Target.attachToTarget",{targetId,flatten:true});
  session=info.sessionId;
  await call("Page.navigate",{url:origin});
  await waitUntil("document.querySelector('#task-select option[value=\"tau-retail-0\"]') && !document.querySelector('#task-select').disabled");
  await run(`let menu=document.querySelector('#task-select');menu.value=${JSON.stringify(task)};menu.dispatchEvent(new Event("change",{bubbles:true}));`);
  await waitUntil("document.querySelector('#rubric-detail').textContent.includes('rubric_36d00efac5234e1b') && !document.querySelector('#task-select').disabled");
  await click("#tab-data");
  const roleText=await run($("#task-meta")+".innerText");
  if(!roleText.includes("4 支持") || !roleText.includes("8 被评")) throw Error("Role counts not shown: "+roleText);
  await click("#tab-selection");
  await run(`for(const [id,v] of [["selection-method","coverage"],["selection-budget","122688"],["selection-seed","17"]]){let e=document.getElementById(id);e.value=v;e.dispatchEvent(new Event("change",{bubbles:true}));}`);
  await click("#select-button");
  await waitUntil("document.querySelectorAll('#selection-result .selected-item').length===2");
  const pair=await run("Array.from(document.querySelectorAll('#selection-result .selected-item strong'),e=>e.textContent)");
  if(pair.join(",")!=="tau-retail-0-gpt-4o-trial-0,tau-retail-0-sonnet-35-new-trial-0")throw Error("Wrong selected pair");
  await click("#tab-rubrics");
  await click("#rubric-versions button");
  const criterionCount=await run("document.querySelectorAll('#rubric-detail .criterion-card').length");
  if(criterionCount!==29)throw Error("Expected 29 displayed criteria");
  await run(`document.querySelectorAll('#rubric-detail summary').forEach(e=>{if(e.textContent.includes('本版本选样快照'))e.click()})`);
  await waitUntil("Array.from(document.querySelectorAll('#rubric-detail details[open]')).some(e=>e.textContent.includes('selection_94ecbbaf229848da'))");
  await click("#tab-evaluation");
  await click("#evaluation-history button");
  await waitUntil("document.querySelector('#evaluation-result').textContent.includes('run_51088fc9da7c4caf')");
  await run(`const card=[...document.querySelectorAll('#evaluation-result .judgment-card')].find(c=>c.querySelector('strong').textContent.startsWith('C18 ·'));const e=[...card.querySelectorAll('button.evidence-link')].find(b=>b.textContent==='e039');e.click();`);
  await waitUntil($(evidenceSelector)+"?.textContent.includes('non-delivered order cannot be returned')");
  const result={tabs:["data","selection","rubrics","evaluation"],selected_pair:pair,criteria_rendered:criterionCount,
    judgments_rendered:await run("document.querySelectorAll('#evaluation-result .judgment-card').length"),
    opened_selection_snapshot:true,highlighted_native_event:"e039",native_error_text_rendered:true};
  if(result.judgments_rendered!==29)throw Error("Wrong judgment count");
  console.log(JSON.stringify(result));
} finally {
  try {await call("Browser.close",{},null);} catch {browser.kill();}
  if(browser.exitCode===null&&browser.signalCode===null){await Promise.race([once(browser,"exit"),pause(2000)]);browser.kill();}
}
