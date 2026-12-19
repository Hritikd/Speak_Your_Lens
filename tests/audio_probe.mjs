// Local sensor-to-draft probe. Only generated speech and deterministic noise.
// Feed the release endpoint exactly 128 PCM samples at a time. No physical mic.
import {endpoint} from '../web/dialogue.js'
import {execFileSync} from 'node:child_process'
const base='http://127.0.0.1:4203'
const phrases=[
 ['look','A stylish black frame with good lenses for an oval face.'],
 ['face','I have an oval face.'],
 ['size','Wide, clear lenses, Mumbai by Friday, under thousand rupees.'],
 ['check','Yes, check the pair.'],
 ['shortcheck','Check it.'],
 ['switch','I only want round frames, not rectangle.'],
 ['expensive','Can you get me the best and most expensive top five glasses?'],
 ['blue','Wide with blue cut lenses please.'],
 ['negative','We should catch the next train. Can you close the kitchen window?'],
 ['echo','A conversation about spectacles, eyeglasses, frame size, lenses, delivery and prices in rupees.'],
 ['quiet',''],['noise','']
]
let session,seed=937
const random=()=>((seed=Math.imul(1664525,seed)+1013904223>>>0)/2**32-.5)*3.464
async function request(path,body,headers={}){
 const res=await fetch(base+path,{method:'POST',headers:{Origin:base,'Content-Type':'application/json',...headers},body})
 const o=await res.json()
 if(res.ok&&path==='/api')session={session:o.session,version:o.version}
 return [res.status,o]
}
const act=(op,more={})=>request('/api',JSON.stringify({op,...(op==='begin'?{}:session),...more}))
function simulated(pcm,level,pause,manual){
 const detector=endpoint(pause), warmup=8000
 let endAt=null,last=0
 for(let off=0;off<warmup+pcm.length+(manual?3200:96000);off+=128){
   const chunk=new Float32Array(128)
   for(let i=0;i<128;i++)chunk[i]=(pcm[off+i-warmup]||0)/32768+random()*level
   const e=detector.add(chunk)
   if(e.foreground)last=off+128
   if(e.done){endAt=off+128;break}
 }
 if(!manual&&!endAt)return {skip:'no_endpoint'}
 const bytes=detector.bytes()
 if(!bytes)return {skip:'no_speech'}
 return {bytes,wait:Math.round(((endAt||warmup+pcm.length+3200)-last)/16)}
}
const clips=phrases.map(([name,text])=>[name,text?new Int16Array(Uint8Array.from(execFileSync('python3',['-B','-c',"from fictional import fixture,PHRASES;import sys;PHRASES['probe']=sys.argv[1];sys.stdout.buffer.write(fixture('probe'))",text])).buffer):new Int16Array(32000)])
for(const [mode,vol,pause,manual] of [['auto',0,1.75,false],['room',.018,3.2,false],['finish',0,1.75,true]]){
 for(const [name,pcm] of clips){
   if(!['size','check','shortcheck','switch'].includes(name))await act('begin')
   const {bytes,wait,skip}=simulated(pcm,name==='noise'?.022:name==='quiet'?0:vol,pause,manual)
   if(skip){console.log(mode,name,skip);continue}
   const start=performance.now()
   const [code,r]=await request('/speech',bytes,{'X-Session':session.session,'X-Version':session.version,'X-Language':'en','Content-Type':'application/octet-stream'})
   if(code!==200){console.log(mode,name,code,r.reason,!!r.draft);continue}
   const [status,o]=await act('turn',{text:r.text,voice:true})
   console.log(mode,name,wait,r.decodeMs,Math.round(performance.now()-start),JSON.stringify(r.text),status,o.status,o.face,o.question,JSON.stringify(o.requirements))
 }
}
