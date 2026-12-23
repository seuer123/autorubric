const fs = require("fs"), {chromium} = require("playwright");
const navy="#18334c", green="#007867", grey="#485F72", blue="#315b9f", pale="#d1dfe7", bronze="#975820";
function start(h){
 return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1020 '+h+'" height="'+h+'" width="1020"><style>text{font-family:"PingFang SC","Helvetica Neue",Arial,sans-serif;font-variant-numeric:tabular-nums}</style><rect width="1020" height="'+h+'" fill="white"/><defs><marker id="arr" markerWidth="6" markerHeight="6" refX="5.3" refY="3" orient="auto" markerUnits="strokeWidth"><path d="M0 0 L6 3 L0 6Z" fill="#627a8d"/></marker></defs>'
}
function txt(x,y,t,sz=22,col=navy,bold=500,anchor="middle"){return '<text x="'+x+'" y="'+y+'" font-weight="'+bold+'" fill="'+col+'" text-anchor="'+anchor+'" font-size="'+sz+'">'+t+'</text>'}
function box(x,y,w,h,c="#f5f8fa",edge=pale){return '<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="10" fill="'+c+'" stroke="'+edge+'" stroke-width="1.5"/>'}
function path(d,width=2,color=grey,ex=""){return '<path d="'+d+'" stroke-width="'+width+'" stroke="'+color+'" fill="none" '+ex+'/>'}
function arrow(d){return path(d,2.5,"#627a8d",'marker-end="url(#arr)"')}
const data=JSON.parse(fs.readFileSync('chart-data.json'));
function block(x,y,w,t,body,kind,h=92){
 const colors={plain:['#f5f8fa',pale,navy],blue:['#edf3fc','#99b1d8',blue],mint:['#e9f7f2','#8bbdb1',green],audit:['#fff5e7','#dfc090',bronze]};
 const [bg,edge,fg]=colors[kind];
 return box(x,y,w,h,bg,edge)+txt(x+w/2,y+36,t,24,fg,650)+txt(x+w/2,y+69,body,20,grey);
}
function method(){
 const h=535;let s=start(h)
 s+=txt(16,32,'同一任务实例的九条历史轨迹',24,navy,650,'start')+txt(1000,32,'选择轨迹时隐藏执行结果',21,grey,500,'end')+path('M16 48H1002',2,pale)
 s+=block(16,66,254,'候选判定条件','读取九条无标签摘要','blue')
 s+=arrow('M270 112H313')+block(317,66,316,'构建判定矩阵','通过、未通过或证据不足','blue')
 s+=arrow('M633 112H674')+block(678,66,324,'选择五条历史轨迹','先比较分歧，再比较状态','mint')
 s+=arrow('M836 158V200')+block(678,204,324,'生成初始准则与修订准则','仅在修订时提供历史结果','mint')
 s+=block(16,204,254,'其余四条验证轨迹','独立评判后核对结果','plain')
 s+=arrow('M270 250H313')+arrow('M678 250H637')+block(317,204,316,'基于验证的准则选择','比较两类误判及其总数','mint')
 s+=path('M840 179H143',2.2,'#627a8d')+arrow('M143 179V200')
 s+=path('M16 335H1002',1.6,'#8fabb8','stroke-dasharray="7 7"')+arrow('M475 296V375')
 s+=box(24,313,226,43,'#ffffff','#ffffff')+txt(137,342,'独立评测与验证',23,navy,650)
 s+=block(16,379,254,'独立待评轨迹','仅在最终评判时使用','blue')
 s+=arrow('M270 425H313')+block(317,379,316,'评判同一条待评轨迹','直接评判与准则辅助评判','plain')
 s+=arrow('M633 425H674')+block(678,379,324,'对照独立验证结果','保存判断后再计算准确率','audit')
 s+=txt(510,516,'待评轨迹的独立验证结果不参与准则生成、修订或选择。',22,navy,550)
 return [s+'</svg>',h]
}
function matrix(){
 let s=start(471);
 const X=i=>293+82*i,labels=['甲　最近一笔','乙　多笔或合计','丙　明确任一笔','历史验证结果'],t=data.ex.votes;
 s+=txt(20,33,'候选条件',23,navy,650,'start')+txt(620,32,'按固定顺序排列的九条历史轨迹',23,navy,650);
 s+=path('M17 49H1002',1.7,pale)
 for(let i=0;i<9;i++){
  const j=i+1;
  const chosen=[6,9].includes(j)?green:[3,8].includes(j)?blue:grey
  if(chosen!==grey)s+=box(X(i)-36,58,72,209,chosen===green?'#e4f4ee':'#edf3fc',chosen)
  s+=txt(X(i),87,j,22,chosen,650)
 }
 for(let j=0;j<4;j++){
  let y=132+j*54+(j===3?24:0)
  s+=txt(22,y,labels[j],23,navy,550,'start')
  for(let i=0;i<9;i++){
   const z=t[j][i]
   s+=txt(X(i),y,j===3?(z==='1'?'成功':'失败'):z,j===3?21:24,j===3?(z==='1'?green:bronze):navy,590)
  }
 }
 s+=path('M17 278H1002M17 337H1002',1.7,pale)
 s+=box(17,354,478,103,'#edf3fc','#a9bfe2')+txt(256,394,'状态覆盖选择第 3、8 条',24,blue,650)+txt(256,433,'观察到 6 种状态，区分 0 对条件',22,navy,500)
 s+=box(520,354,482,103,'#e9f7f2','#8bbdb1')+txt(761,394,'分歧选择取第 6、9 条',24,green,650)+txt(761,433,'观察到 4 种状态，区分 3 对条件',22,navy,500)
 return [s+'</svg>',471]
}
function point(x,y,k){
 return k==='D'?'<circle cx="'+x+'" cy="'+y+'" r="6.5" fill="'+green+'"/>':'<rect x="'+(x-6)+'" y="'+(y-6)+'" width="12" height="12" fill="'+blue+'"/>';
}
function budgets(){
 const h=440;let s=start(h)
 for(const [j,k] of ['D','C'].entries()){
  const X=300+235*j,col=k==='D'?green:blue
  s+=path('M'+X+' 24h52',4,col,k==='D'?'':'stroke-dasharray="9 5"')+point(X+26,24,k)+txt(X+67,32,k==='D'?'分歧选择':'状态覆盖',22,navy,600,'start')
 }
 for(const [i,kind] of ['d','h'].entries()){
  const dom=data[kind],left=68+i*514,x=j=>left+44+j*111,y=v=>355-v*2.21;
  s+=txt(left+203,84,dom.name,23,navy,650)
  for(let v of [0,25,50,75,100]){
   s+=path('M'+left+' '+y(v)+'h426',1.5,v?'#dae4eb':'#a9bac7')+txt(left-10,y(v)+6,v+'%',18,grey,500,'end')
  }
  for(let j=0;j<4;j++)s+=txt(x(j),387,j+2,21,navy,520)
  for(let k of ['C','D']){
   let col=k==='D'?green:blue;const vals=dom[k]
   s+=path(vals.map((v,j)=>(j?'L':'M')+x(j)+' '+y(v)).join(' '),4,col,k==='D'?'':'stroke-dasharray="9 6"')
   vals.forEach((v,j)=>{
    let Y=y(v),X=x(j);
    if(kind==='h'&&j>=2)X+=k==='D'?4:-4;
    s+=point(X,Y,k)
    let above=kind==='d'?k==='D':j===3?k==='D':k==='C'
    s+=txt(X,Y+(above?-14:29),v.toFixed(1),20,col,650)
   })
  }
 }
 s+=txt(510,428,'每个实例选择的轨迹数',22,navy,520)
 return [s+'</svg>',h]
}
function intervals(){
 const rr=JSON.parse(fs.readFileSync('outcome-fig.json','utf8'))
 let h=541,s=start(h)
 const limit=Math.max(...rr.flatMap(t=>[Math.abs(t.lo),Math.abs(t.hi)]));
 const step=limit<=7?2:limit<=19?5:limit<=38?10:20
 const extent=Math.max(2,Math.ceil(limit/step+.10))*step,x=v=>486+(v/extent)*210
 const val=z=>(z>0?'+':z===0?'':'−')+Math.abs(z).toFixed(2)
 s+=txt(12,32,'样本范围',22,navy,650,'start')+txt(238,32,'实例数',22,navy,650,'end')+txt(486,32,'配对准确率差（百分点）',22,navy,650)
 s+=txt(785,32,'差值',22,navy,650,'end')+txt(903,32,'95% 区间',22,navy,650)
 s+=path('M12 49H1008',2,'#c6d4df')
 for(let v=-extent;v<=extent;v+=step){
  s+=path('M'+x(v)+' 60V462',v===0?2.7:1.4,v===0?'#7891a4':'#dce6ec',v===0?'':'stroke-dasharray="5 6"');
  s+=txt(x(v),491,(v>0?'+':'')+String(v).replace('-','−'),19,grey,450)
 }
 for(const [i,r] of rr.entries()){
  let y=83+i*50,color=i===0?green:blue,w=i===0?680:510
  if([1,4,7].includes(i))s+=path('M12 '+(y-25)+'H1008',1.6,pale)
  s+=txt(12,y+7,r.name,21,i===0?green:navy,w,'start')+txt(238,y+7,r.n,21,navy,w,'end')
  s+=path('M'+x(0)+' '+y+'H'+x(r.delta),19,i===0?'#acdcd2':'#d1e2f3')
  s+=path('M'+x(r.lo)+' '+y+'H'+x(r.hi)+'M'+x(r.lo)+' '+(y-7)+'v14M'+x(r.hi)+' '+(y-7)+'v14',2.7,color)
  s+='<circle cx="'+x(r.delta)+'" cy="'+y+'" r="6" fill="'+color+'"/>'
  s+=txt(785,y+7,val(r.delta),21,color,640,'end')+txt(1004,y+7,val(r.lo)+' 至 '+val(r.hi),19.5,navy,w,'end')
 }
 s+=txt(485,528,'负值表示直接评判准确率较高，正值表示主方法较高',20,grey,500)
 return [s+'</svg>',h]
}
async function generate(){
 const run=await chromium.launch({executablePath:fs.existsSync(chromium.executablePath())?chromium.executablePath():'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true})
 try{for (let [id,fn] of Object.entries(fs.existsSync('outcome-fig.json')?{method,matrix,budgets,intervals}:{method,matrix,budgets})){
 const [src,h]=fn()
 fs.writeFileSync(id+'.svg',src)
 const page=await run.newPage({viewport:{width:1020,height:h},deviceScaleFactor:2})
 await page.setContent('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><style>body{margin:0}svg{display:block}</style>'+src+'</html>')
 await page.evaluate(()=>document.fonts.ready)
 const outside=await page.evaluate(()=>[...document.querySelectorAll('text')].filter(t=>{let b=t.getBBox();return b.x<0||b.x+b.width>1020||b.y+b.height>innerHeight}).map(t=>t.textContent))
 if(outside.length)throw Error(JSON.stringify(outside))
 await page.screenshot({path:id+'.png'});await page.screenshot({path:id+'-preview.png',scale:'css'});await page.close();
 }}finally{await run.close()}
}
generate().catch(e=>{console.error(e);process.exit(1)})
