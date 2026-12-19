import test from 'node:test'
import assert from 'node:assert/strict'
import {execFileSync} from 'node:child_process'
import {conversation,endpoint,wordsFor,RATE} from '../web/dialogue.js'
import {device,encode} from '../web/fiction.js'
const book=JSON.parse(execFileSync('python3',['-B','-c','from public_codes import BOOK;import json; print(json.dumps(BOOK))']))
const flush=()=>new Promise(r=>setImmediate(r))
const audio=(seconds=.35,level=.1)=>new Float32Array(Math.round(RATE*seconds)).fill(level)
function rig(options={}){
  const sent=[],states=[],timers=new Map()
  let push,rearm=0,abort=false
  let n=0
  const clock={setTimeout(fn,ms){timers.set(++n,{fn,ms});return n},clearTimeout(k){timers.delete(k)}}
  const run=conversation({session:()=>({}),level:()=>{},show:(p,t)=>states.push([p,t]),clock,
    open:async o=>{push=o.push;o.signal.addEventListener('abort',()=>abort=true);return{mute(){},arm(){rearm++}}},
    recognize:async()=>({text:'I have an oval face.',decodeMs:250}),
    send:async t=>{sent.push(t);return {status:'clarify',reply:'What size?'}},
    speak:async(line,{onStart})=>{onStart();return true},...options})
  return {run,states,sent,push:x=>push(x),rearm:()=>rearm,aborted:()=>abort,
    fire:ms=>{const timer=[...timers.values()].find(x=>x.ms===ms);assert.ok(timer);timer.fn()}}
}
test('silence, faint noise and short click produce no upload',async()=>{
  let decodes=0
  const r=rig({recognize:async()=>decodes++})
  await r.run.start(); r.push(audio(.1));r.push(audio(5,.002));r.fire(15000)
  assert.equal(decodes,0);assert.ok(r.aborted());assert.equal(r.sent.length,0)
})
test('pause within a thought, one stream rearms, explicit stop releases it',async()=>{
  const r=rig()
  await r.run.start();r.push(audio());r.push(audio(1.3,0));assert.equal(r.run.phase(),'listening')
  r.push(audio());r.push(audio(1.8,0));await flush()
  assert.deepEqual(r.sent,['I have an oval face.']);assert.equal(r.run.phase(),'gap')
  r.fire(300);await flush();assert.equal(r.rearm(),2)
  r.run.stop();r.push(audio());assert.ok(r.aborted());assert.equal(r.run.active(),false)
})
test('interrupt aborts the spoken reply and reopens automatically',async()=>{
  const r=rig({speak:(_,{signal})=>new Promise(res=>signal.addEventListener('abort',()=>res(false)))})
  await r.run.start();r.push(audio());r.run.finish();await flush()
  assert.equal(r.run.phase(),'speaking');r.run.interrupt();await flush()
  r.fire(120);await flush();assert.equal(r.rearm(),2);r.run.stop()
})
test('cancel during decode suppresses late result',async()=>{
  let done
  const r=rig({recognize:()=>new Promise(res=>done=res)})
  await r.run.start();r.push(audio());r.run.finish();r.run.stop();done({text:'Wide'});await flush()
  assert.equal(r.sent.length,0)
})
test('checked pair pauses, missing voice and denied mic do not restart',async()=>{
  for(const options of [{send:async()=>({status:'ready'})},{speak:async()=>false},{open:async()=>{throw {name:'NotAllowedError'}}}]){
    const r=rig(options);await r.run.start()
    if(r.run.active()){r.push(audio());await r.run.finish()}
    assert.equal(r.run.active(),false);assert.ok(r.rearm()<2)
  }
  assert.equal(wordsFor({status:'ready',reply:'invented',counts:{valid:0}}),'')
})
test('120 second cap discards truncated requests',async()=>{
  const r=rig();await r.run.start();for(let i=0;i<120;i++)r.push(audio(1))
  assert.equal(r.sent.length,0);assert.equal(r.run.active(),false)
  assert.equal(endpoint().bytes(),null)
})
test('only finite synthetic IDs leave the hosted browser',()=>{
  const canonical=x=>encode(x,book).map(i=>book.clauses[i])
  assert.deepEqual(canonical('I have an oval face'),['Oval face'])
  assert.deepEqual(canonical('Oval frames'),['Oval frames'])
  assert.deepEqual(canonical('An oval face, a board meeting, wide fit, clear lenses, Pune by Friday, under ₹1,800'),['Oval face',book.styles[0],'Wide','Clear lenses','Pune','By Friday','Under ₹1800'])
  assert.deepEqual(canonical("Actually, make that Mumbai before Friday."),['I meant','Mumbai','Before Friday'])
  assert.deepEqual(canonical("Wide, with blue-cut lenses please."),["Wide","Blue cut lenses"])
  assert.deepEqual(canonical("Pune by Friday, under eighteen hundred rupees."),["Pune","By Friday","Under ₹1800"])
  assert.deepEqual(canonical("Please do not exceed ₹1,049 total"),["Up to ₹1049"])
  assert.deepEqual(canonical("Under ₹650"),["Under ₹650"])
  for(const x of ['no black','train from Pune by Friday','a@b.test','under ₹1,049.99','441112','oval frames except black','A conversation about spectacles, eyeglasses, frame size, lenses, delivery and prices in rupees.'])assert.throws(()=>encode(x,book))
})
test('no cloud dictation fallback, interim and low-confidence speech discarded',async()=>{
  let sent=0,rec
  class OnDevice {static available=async opts=>opts.processLocally?'available':'unavailable'
    get processLocally(){return true}set processLocally(v){assert.equal(v,true)}
    start(){rec=this}abort(){}
  }
  const config={send:()=>{sent++},show(){}}
  const unavailable=device(config,{SpeechRecognition:class{}})
  await unavailable.start();assert.equal(unavailable.active(),false)
  for(const final of [true,false]){
    const t=device(config,{SpeechRecognition:OnDevice});await t.start()
    rec.onresult({results:[{isFinal:final,0:{transcript:'Pune',confidence:final?.4:.99}}]})
    await rec.onend();assert.equal(sent,0);assert.equal(t.active(),false)
  }
})

test('review opens the mic for a read-only check, never auto-checks or holds',async()=>{
  let sent=0
  const r=rig({send:async()=>({status:++sent===1?'review':'ready'})})
  await r.run.start();r.push(audio());await r.run.finish()
  assert.equal(r.run.phase(),'gap');r.fire(300);await flush()
  assert.equal(sent,1);assert.equal(r.run.phase(),'listening')
  r.push(audio());await r.run.finish();assert.equal(sent,2);assert.equal(r.run.active(),false)
})
test('Finish sends once while Cancel discards, including after rearm',async()=>{
 const r=rig();await r.run.start();r.push(audio());await Promise.all([r.run.finish(),r.run.finish()])
 r.fire(300);await flush();r.push(audio());r.run.stop();await r.run.finish()
 assert.equal(r.sent.length,1);assert.ok(r.aborted())
})
test('adaptive end of turn with a steady room floor, normal and extended pauses',()=>{
 for(const pause of [1.75,3.2]){
  const e=endpoint(pause)
  const chunk=v=>e.add(new Float32Array(128).fill(v))
  for(let i=0;i<90;i++)chunk(.021)
  for(let i=0;i<120;i++)chunk(i%4===0?.02:.12)
  let ticks=0
  while(++ticks<600&&!chunk(.021).done){}
  assert.ok(Math.abs(ticks*.008-pause)<.03)
 }
})
test('uncertain transcript stays editable, stale capture can start over, neither submits',async()=>{
 for(const details of [{draft:'wide'},{stale:true}]){
  let draft='',stale=false
  const r=rig({recover:t=>draft=t,expired:()=>stale=true,recognize:async()=>{throw Object.assign(Error('uncertain'),details)}})
  await r.run.start();r.push(audio());await r.run.finish()
  assert.equal(r.sent.length,0);assert.equal(draft,details.draft||'');assert.equal(stale,!!details.stale)
 }
})
test('correct shape contrast and contextual help map to fixed codes, no raw fallback',()=>{
 const labels=x=>encode(x,book).map(i=>book.clauses[i])
 for(const [x,want] of [
  ['A stylish black frame with good lenses for an oval face',['Black','Good lenses','Oval face']],
  ["I don't have a pair to measure. How do I find my size?",['My first pair']],
  ["What's the difference between clear, blue cut, and single vision?",['Compare lenses']],
  ['Clear lenses instead',['Clear lenses']],['Yes, check the pair.',['Check the pair']],
  ['Wide, clear lenses, Mumbai by Friday, under thousand rupees',['Wide','Clear lenses','Mumbai','By Friday','Under ₹1000']],
  ['Wide with boot cut lenses please',['Wide','Boot cut lenses']],
  ['I only want round frames, not rectangle.',['Round frames']],
  ['Square instead of round frames',['Square frames']],
  ['Can you get me the best and most expensive top five glasses',['Top five most expensive glasses']]
 ])assert.deepEqual(labels(x),want)
 for(const x of ['not round','not rectangle','round not round','round instead of round','yes hold it','check it and buy','blue cut except black','black with hidden arbitrary extras','i have an oval face 5550123'])assert.throws(()=>labels(x))
})


import {comparePair} from '../web/frames.js'
test('a replacement compares the last delivered total, arrival and SKU in this session only',()=>{
 const old={id:'practice-37',name:'Orbit No. 37',shape:'Round',color:'Black',total:79900,eta:6}
 const offer={...old,id:'practice-97',name:'Orbit No. 97',total:85000,eta:2}
 const prior={status:'ready',session:'a',quote:old}
 const next={status:'proposed',session:'a',proposal:offer}
 const expected={old,offer,delta:5100,days:-4,sameLook:true}
 assert.deepEqual(comparePair(prior,next),expected)
 assert.deepEqual(comparePair({...next,comparison:expected},next),expected)
 assert.equal(comparePair({...prior,session:'b'},next),null)
 assert.equal(comparePair(null,next),null)
 assert.equal(comparePair(prior,{...next,status:'ready'}),null)
 assert.equal(comparePair(prior,{...next,proposal:{...offer,shape:'Rectangle'}}).sameLook,false)
 assert.equal(comparePair(prior,{...next,proposal:{...offer,total:65000}}).delta,-14900)
})

test('lens correction and exact 850 caps use fixed codes, preserving exclusions',()=>{
 const labels=x=>encode(x,book).map(i=>book.clauses[i])
 assert.deepEqual(labels('No, I want clear lenses instead, not blue cut.'),['Clear lenses'])
 assert.deepEqual(labels('Blue cut instead, not clear lenses'),['Blue cut lenses'])
 assert.deepEqual(labels('Under ₹850'),['Under ₹850'])
 assert.deepEqual(labels('Allow up to ₹850'),['Up to ₹850'])
 for(const t of ['clear not clear','clear lenses not blue cut and not black','clear not blue cut?','no clear instead not blue cut'])assert.throws(()=>labels(t))
 const old={id:'37',total:79900,eta:6},offer={id:'97',total:85000,eta:2}
 assert.equal(comparePair({session:'s',status:'none'},{session:'s',status:'proposed',previous:old,proposal:offer}).delta,5100)
})

import {packStatus,voiceSetup} from '../web/fiction.js'
function setupRig(available='downloadable',install=true){
 const history=[],calls=[],timers=new Map()
 let state=available,rec
 class Local {
   static available(opts){
     calls.push('check')
     assert.deepEqual(opts,{langs:['en-US'],processLocally:true})
     return typeof state==='function'?state():state
   }
   static install(opts){
     calls.push('install')
     assert.deepEqual(opts,{langs:['en-US'],processLocally:true})
     return typeof install==='function'?install():install
   }
   set processLocally(v){assert.equal(v,true)}
   get processLocally(){return true}
   start(){calls.push('mic');rec=this}
   abort(){calls.push('abort')}
 }
 const root={webkitSpeechRecognition:Local}
 const clock={setTimeout(fn,ms){timers.set(ms,fn);return ms},clearTimeout(ms){timers.delete(ms)}}
 const panel=voiceSetup(s=>history.push(s),root,clock)
 return {panel,root,calls,history,Local,rec:()=>rec,change:v=>state=v,fire:ms=>timers.get(ms)()}
}
test('setup checks the site only on request and installs only on a separate gesture',async()=>{
 const r=setupRig()
 assert.deepEqual(r.calls,[])
 await r.panel.install()
 assert.deepEqual(r.calls,[])
 await r.panel.check()
 assert.deepEqual(r.calls,['check'])
 assert.equal(r.history.at(-1),'downloadable')
 r.change('available')
 const work=r.panel.install()
 assert.deepEqual(r.calls,['check','install']) // no await before calling the browser installer
 await Promise.all([work,r.panel.install()])
 assert.deepEqual(r.calls,['check','install','check'])
 assert.equal(r.panel.ready(),true)
 await r.panel.install()
 assert.equal(r.calls.length,3)
})
test('already ready, unsupported, unavailable, insecure and missing installer are distinct',async()=>{
 assert.equal(await packStatus({}),'unsupported')
 assert.equal(await packStatus({isSecureContext:false}),'insecure')
 const r=setupRig('available')
 delete r.Local.install
 await r.panel.check()
 assert.equal(r.panel.ready(),true)
 for(const status of ['unavailable','downloading','downloadable','unexpected']){
   r.change(status);await r.panel.check();await r.panel.install()
   assert.equal(r.history.at(-1),({downloadable:'noinstall',unexpected:'failed'})[status]||status)
 }
 assert.deepEqual(r.calls,Array(5).fill('check'))
})
test('policy errors, refused installs and incomplete downloads never enable Start',async()=>{
 for(const [result,expected] of [[false,'declined'],[true,'declined'],[()=>{throw {name:'NotAllowedError'}},'blocked'],[()=>Promise.reject({name:'InvalidStateError'}),'inactive'],[()=>Promise.reject(Error()),'failed']]){
   const r=setupRig('downloadable',result)
   await r.panel.check();await r.panel.install()
   assert.equal(r.history.at(-1),expected)
   assert.equal(r.panel.ready(),false)
   assert.equal(r.calls.includes('mic'),false)
 }
 const r=setupRig(()=>Promise.reject({name:'SecurityError'}))
 await r.panel.check();assert.equal(r.history.at(-1),'blocked')
})
test('browser-managed download is rechecked without reinstalling or opening the mic',async()=>{
 const r=setupRig()
 await r.panel.check();r.change('downloading');await r.panel.install()
 assert.equal(r.history.at(-1),'downloading')
 await r.panel.install()
 r.change('available');await r.panel.check()
 assert.equal(r.panel.ready(),true)
 assert.deepEqual(r.calls,['check','install','check','check'])
})
test('late availability and late install callbacks cannot reopen a dismissed or timed-out panel',async()=>{
 for(const stage of ['check','install']){
   for(const dismiss of [true,false]){
     let finish
     const wait=()=>new Promise(resolve=>finish=resolve)
     const r=setupRig(stage==='check'?wait:'downloadable',wait)
     if(stage==='install')await r.panel.check()
     const work=r.panel[stage]()
     if(dismiss)r.panel.close()
     else r.fire(stage==='check'?6000:120000)
     const before=r.history.slice()
     finish(stage==='check'?'available':true)
     await work
     assert.deepEqual(r.history,before)
     assert.equal(r.panel.ready(),false)
     if(!dismiss)assert.equal(r.history.at(-1),'timeout')
   }
 }
})
test('setup success needs a separate start, permission denial is distinct and never submits',async()=>{
 const r=setupRig()
 await r.panel.check();r.change('available');await r.panel.install()
 assert.equal(r.calls.includes('mic'),false)
 const states=[]
 const session=device({show:(p,msg)=>states.push(msg),send:()=>assert.fail('no shopping request allowed')},r.root)
 await session.start()
 assert.equal(r.rec().lang,'en-US')
 assert.equal(r.rec().processLocally,true)
 r.rec().onerror({error:'not-allowed'})
 await r.rec().onend()
 assert.match(states.at(-1),/Microphone access was denied/)
 assert.equal(session.active(),false)
})
test('loss of pack access and stop while checking cannot fall through to remote recognition',async()=>{
 const r=setupRig()
 const session=device({show:()=>{},send:()=>assert.fail('no submit')},r.root)
 await session.start()
 assert.deepEqual(r.calls,['check'])
 let finish
 r.change(()=>new Promise(resolve=>finish=resolve))
 const p=session.start()
 session.stop()
 finish('available');await p
 assert.deepEqual(r.calls,['check','check'])
})
