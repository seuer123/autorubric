const fs=require("fs"),{chromium}=require('playwright'),path=require('path'),{pathToFileURL}=require('url'),assert=require('assert/strict');
(async()=>{
 const run=await chromium.launch({executablePath:fs.existsSync(chromium.executablePath())?chromium.executablePath():'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true});
 try{
 const page=await run.newPage({viewport:{width:1170,height:1020},deviceScaleFactor:2});let errors=[],external=[];
 page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(!r.url().startsWith('file:'))external.push(r.url())});
 await page.goto(pathToFileURL(path.resolve(process.argv[2])).href);
 const check=async()=>{assert.equal(await page.locator('#caseTitle').innerText(),'web-320');assert.deepEqual(await page.locator('#metrics strong').allInnerTexts().then(x=>x.slice(0,3)),['3 / 3','4 / 6','未同时找到'])};
 await page.evaluate(()=>document.fonts.ready);await check();
 const area=page.locator('#matrix');
 await area.screenshot({path:'viewer-preview.png',scale:'css'});
 await area.screenshot({path:'viewer.png'});
 await page.screenshot({path:'inspect-view.png',scale:'css',fullPage:true});
 await page.locator('[data-arm="C"]').click();
 assert.deepEqual(await page.locator('#metrics strong').allInnerTexts().then(x=>x.slice(0,3)),['0 / 3','6 / 6','有']);
 await page.locator('[data-arm="A"]').click();
 assert.deepEqual(await page.locator('#metrics strong').allInnerTexts().then(x=>x.slice(0,3)),['3 / 3','6 / 6','有']);
 await page.locator('[data-idx="3"]').click();
 assert.deepEqual(await page.locator('#metrics strong').allInnerTexts().then(x=>x.slice(0,3)),['3 / 3','5 / 6','未同时找到']);
 await page.locator('#area').selectOption({label:'代码'});
 assert.equal(await page.locator('#case option').count(),80);
 await page.locator('#next').click();await page.locator('#prev').click();
 await page.locator('#q').fill('demo-null');
 assert(await page.locator('#empty').isVisible());await page.locator('#restore').click();
 assert.equal(await page.locator('#case option').count(),321);
 const info=await page.evaluate(()=>{
  let failures=[],total=0;
  for(const v of data){ record=v; 
   for(const x of ['D','C','R','M','S','A']){
    for(const k of (['D','C','R'].includes(x)?[2,3,4,5]:[5])){
     const indices=v.sets[(x==='A'?'D':x)+(x==='A'?v.n:k)].split('');
     let [pairs,st]=signals(indices),[p,s]=signals(seq);
     if(pairs>p||st>s||(x==='A'&&(pairs!==p||st!==s)))failures.push(v.id+' '+x);
     total++;
    }
   }
   const w=v.proof;
   const load=seq.map(i=>w.terms.reduce((s,[f,b])=>s+(witness(f).cols.includes(i)?b:0),0));
   if(load.join('')!==w.load||Math.max(...load)>w.cap||w.terms.reduce((s,[f,b])=>s+b,0)!==w.total||Math.max(2,Math.ceil(w.total/w.cap))!==v.n)failures.push('proof '+v.id);
   if(hasGrade&&Object.keys(v.pred).length!==22)failures.push(v.id);
  }
  record=data[0];updateNav();return {hasGrade,total,failures:failures.slice(0,4)}
 });
 assert.deepEqual(info.failures,[]);
 await page.locator('#case').selectOption('tau-retail-17');
 await page.locator('[data-arm="A"]').click();await page.locator('#proof-title').click();
 assert.equal(await page.locator('#proof-body li').count(),5);
 assert((await page.locator('#proof-body').innerText()).includes('各项合计权重为 7'));
 assert.equal(await page.locator('#proof-body li .incorrect').count(),0);
 await page.locator('[data-idx="8"]').click();assert.equal(await page.locator('#proof-body li .incorrect').count(),1);
 await page.locator('#proof-title').click();
 await page.locator('#case').selectOption('web-320');
 if(info.hasGrade){
  await page.locator('#area').selectOption({index:0});
  await page.locator('#overview summary').click();
  assert((await page.locator('#overall-title').innerText()).includes('228 个实例，主方法正确 231 个实例'));
  const hasExtra=await page.evaluate(()=>!!data[0].extra);
  assert.equal(await page.locator('#overall-data tbody tr').count(),hasExtra?27:22);
  await page.locator('#overview summary').click();
  if(hasExtra){
   await page.locator('#filter').selectOption({index:9});assert.equal(await page.locator('#case option').count(),7);
   await page.locator('#filter').selectOption({index:6});assert.equal(await page.locator('#case option').count(),22);
   await page.locator('#filter').selectOption({index:7});assert.equal(await page.locator('#case option').count(),9);
   await page.locator('#filter').selectOption({index:8});assert.equal(await page.locator('#case option').count(),await page.evaluate(()=>data.filter(z=>z.extra.FM!==z.extra.FT).length));
   await page.locator('#filter').selectOption({index:0});await page.locator('#case').selectOption('web-320');
   await page.locator('#supp summary').click();assert.equal(await page.locator('#supp .bullet').count(),5);
   await page.locator('#post-compare summary').click();assert.equal(await page.locator('#post-body ol').count(),2);
   await page.locator('#version').selectOption('FM');assert.equal(await page.locator('#rules ol:first-of-type>li').first().isVisible(),true);
  }
  for(let i=1;i<=5;i++){await page.locator('#filter').selectOption({index:i});if(await page.locator('#case option').count())assert.equal(await page.locator('#more>div').count(),22)}
  await page.locator('#filter').selectOption({index:0});await page.locator('#case').selectOption('web-320');
  await page.locator('#version').selectOption('Dx');await page.locator('#grade summary').first().click();
  assert(await page.locator('#more').isVisible());
 }
 await page.setViewportSize({width:390,height:844});
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=390));
 await page.screenshot({path:'inspect-mobile.png',scale:'css'});
 assert.deepEqual(errors,[]);assert.deepEqual(external,[]);console.log(info,'offline OK')
 }finally{await run.close()}
})().catch(e=>{console.error(e);process.exit(1)});
