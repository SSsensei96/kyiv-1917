const assert=require('node:assert/strict'),fs=require('fs');
const file=process.argv[2]||'Kyiv_1917_Final/Corpus/Explore.html';
const html=fs.readFileSync(file,'utf8')
let nodes={},checks={papers:[],cats:[]}
function get(id){if(!nodes[id])nodes[id]={id,value:'',textContent:'',add(){},setAttribute(){},remove(){this.textContent=''},querySelectorAll(q){return q==='input:checked'?checks[id].map(value=>({value})):[]},scrollIntoView(){}};return nodes[id]}
for(const k of ['pages','payload']){
 let a=html.indexOf('>',html.indexOf('id="'+k+'"'))+1;get(k).textContent=html.slice(a,html.indexOf('</script>',a))
}
const doc={getElementById:get,querySelector:get,querySelectorAll:()=>[]};
get('method').value='8';get('calendar').value='3';get('sort').value='early'
const src=html.slice(html.lastIndexOf('<script>')+8,html.lastIndexOf('init().catch'));
const tests=String.raw`
await init()
assert.equal(data.length,57573)
assert.equal(byPage.size,3519)
assert.equal(new Set(data.map(issueId)).size,832)
assert.equal(new Set(data.map(x=>x[0])).size,57573)
assert.equal(data.reduce((n,r)=>n+r[7],0),9731349)
assert(data.every(r=>typeof r[1]==='string'&&r[2]&&r[0]&&r[0].startsWith('kyiv1917-')))
checks.cats=['telegram'];$('flags').value='clean';apply()
assert.equal(hits.length,16201)
let exported
document.body={append(){}}
document.createElement=()=>({click(){},remove(){}})
$('out').close=()=>{}
URL.createObjectURL=blob=>{exported=blob;return 'mock'}
const timer=globalThis.setTimeout
globalThis.setTimeout=()=>{}
for(const format of ['csv','jsonl','txt']){
 download(format)
 const str=await exported.text()
 assert(str.includes(hits[0][0])&&str.includes(hits.at(-1)[0]))
 if(format==='jsonl'){
  const lines=str.trimEnd().split('\n')
  assert.equal(lines.length,16201)
  assert.equal(JSON.parse(lines[0]).text,hits[0][2])
 }
}
globalThis.setTimeout=timer
console.log('PASS CSV, JSONL and TXT export payloads')
assert.equal(hits.reduce((n,r)=>n+r[7],0),2200814)
$('flags').value='';checks.cats=['chronicle'];apply();assert.equal(hits.length,10590)
$('method').value='9';apply();assert.equal(hits.length,792)
checks.cats=[];$('method').value='8';$('dating').value='unknown';apply();assert.equal(hits.length,17)
$('dating').value='';checks.papers=['N03'];$('issue').value='87';$('page').value='3'
$('query').value='розгляд бюджету';apply();assert(hits.some(r=>r[0]==='kyiv1917-N03-19170713-i087-p03-a006'))
tab='dip';await show();assert($('body').innerHTML.includes('Diplomatic reading copy'))
tab='pageText';await show();assert($('body').innerHTML.includes('SELECTED'))
$('issue').value='';$('page').value='';$('query').value='';checks.papers=['N01','N02'];apply();assert.equal(hits.length,34664)
checks.papers=[];$('coverage').value='ref';apply();assert.equal(new Set(hits.map(pageId)).size,49)
$('coverage').value='located';apply();assert.equal(new Set(hits.map(pageId)).size,894)
$('coverage').value='';$('lang').value='uk';apply();assert.equal(hits.length,20201)
$('lang').value='';$('edition').value='evening';apply();assert.equal(new Set(hits.map(issueId)).size,41)
$('edition').value='';$('from').value='1917-03-01';$('through').value='1917-03-01';apply();const first=hits.map(r=>r[0]);assert(first.length)
$('calendar').value='4';$('from').value=$('through').value='1917-03-14';apply();assert.deepEqual(first,hits.map(r=>r[0]))
$('from').value=$('through').value='';$('query').value='NO MATCH zzzxxx19171917';apply();assert.equal(hits.length,0)
assert.equal(esc('<script>'),'&lt;script&gt;')
assert.equal(Object.keys(pageMap).length,3519)
for(let r of data)assert(pageMap[pageId(r)])
let slices=0
for(let k in pageMap)slices+=(await inflate(pageMap[k])).length
assert.equal(slices,24079)
console.log('PASS reader: IDs, counts, facets, calendars, search, labels, navigation, all diplomatic pages',slices)
`
new Function('document','Option','assert','checks','innerWidth',src+'\nreturn (async()=>{'+tests+'})()')(doc,function(){},assert,checks,1280).catch(e=>{console.error(e);process.exitCode=1})

