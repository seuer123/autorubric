const fs=require('fs'),assert=require('assert/strict');
const t=fs.readFileSync(process.argv[2],'utf8')
let xs=JSON.parse(t.split('<script id="data" type="application/json">')[1].split('</script>')[0]);
assert.equal(xs.length,321);assert.equal(new Set(xs.map(x=>x.id)).size,321)
const scores=k=>xs.filter(x=>(x.pred[k]??x.extra[k])===x.ref).length
assert.deepEqual(['J','Dg','D','Dx','Jrep','Grep'].map(scores),[228,231,224,241,231,231])
assert(xs.every(z=>z.extra&&Object.keys(z.extra).length===5&&Object.keys(z.pred).length===22));
assert.equal(xs.filter(z=>z.audit).length,7);
const root=process.argv[3];
const previous=fs.readFileSync(root+'/follow_changes.csv','utf-8').split('\n').find(line=>line.startsWith('all,FT,FM,')).split(',');
assert.equal(xs.filter(z=>z.extra.FT!==z.extra.FM).length,Number(previous[6]))
const scoresTable=fs.readFileSync(root+'/follow_scores.csv','utf-8').split('\n').filter(s=>s.startsWith('all,post,'));
assert.equal(scoresTable.length,7);
for(let r of scoresTable){let a=r.split(',');assert.equal(scores(a[2]),Number(a[4]))}
for (const z of xs){
 assert(z.summary.FT.length>=3&&z.summary.FM.length>=3)
 assert(z.defs.length===z.matrix.length&&z.chars.length===9);
 assert.equal(z.pred.Dg,z.gate.accept?z.pred.Dx:z.pred.D)
}
console.log('validated',xs.length,'records. Extra correct', ['FD','FX','FR','FT','FM'].map(scores))
