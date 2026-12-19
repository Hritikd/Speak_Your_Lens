let audioPlayer,setup
import {drawing,comparePair} from './frames.js'
import {conversation} from './dialogue.js'
const el=id=>document.getElementById(id)
const input=el('words')
let draftText='',samplePlayback=false
let state,health={},controls=null,live=false,poll,busy=false,editing=false,hosted
const safe=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const money=n=>'₹'+(n/100).toLocaleString('en-IN')
const labels={size:'Fit',lens:'Lenses',budget:'Total',city:'To',deadline:'Arrival',shape:'Frames',color:'Colour',width:'Width'}
const title={proposed:'Alternative · awaiting your choice',welcome:'Personal eyewear stylist',review:'Check your details',ready:'Checked pair',held:'Demo hold',none:'No pair meets every limit',paused:'Let’s clear that up',clarify:'Finding your pair'}
const act=(id,f)=>el(id).addEventListener('click',f)
const line=(id,text)=>{el(id).textContent=text||''}
const status=t=>line('feedback',t)
const raw=()=>state?{session:state.session,version:state.version}:{}
const button=(parent,text,action,primary=false)=>{
  const btn=document.createElement('button')
  btn.textContent=text
  if(primary)btn.className='primary'
  btn.onclick=action;el(parent).append(btn)
}
function available(){
  el('send').disabled=busy||!state||!input.value.trim()
  el('talk').disabled=busy||!state
  el('reset').disabled=busy
  for(const b of el('buttons').querySelectorAll('button'))b.disabled=busy||!!(state&&input.value.trim()&&state.status!=='held')
}
function waiting(){
  clearTimeout(poll)
  if(state?.thinking||state?.status==='held')poll=setTimeout(()=>doOp('sync'),state.thinking?450:4000)
}
async function doOp(op,params={},signal){
  if(busy){if(signal)throw Error('Please wait for the last change to finish.');return}
  if(!['sync','begin'].includes(op)&&!params.voice){closeSetup();controls?.stop('')}
  busy=true;available()
  try{
    let packet={op,...(op==='begin'?{}:raw()),...params}
    if(['turn','edit'].includes(op)&&hosted){
      packet.codes=hosted.encode(packet.text,health.book)
      delete packet.text
    }
    if(!['sync','begin'].includes(op))status('Checking…')
    const res=await fetch('/api',{method:'POST',mode:'same-origin',cache:'no-store',credentials:'omit',
      redirect:'error',signal:AbortSignal.timeout(['turn','edit'].includes(op)?23000:8500),
      headers:{'Content-Type':'application/json'},body:JSON.stringify(packet)})
    const next=await res.json()
    if(!res.ok||next.error){
      if(res.status===409)expired()
      throw Error(next.error||'Couldn’t check this request.')
    }
    if(op!=='sync'){
      if(['turn','edit'].includes(op)){
        draftText=params.text
        if(!params.voice)input.value=''
      }
      if(op==='restart'||op==='begin'){
        draftText='';input.value='';el('timing').hidden=true;line('measures','')
      }
      if(op==='undo')draftText=''
      if(['turn','edit'].includes(op)&&params.voice&&input.value===params.text)input.value=''
      editing=false
      if(!signal?.aborted)status('')
    }
    next.comparison=comparePair(state,next)
    state=next
    if(!hosted)line('mode','R5.1.3 · Mac · Whisper '+health.asr+' · '+(health.gemma?'Gemma 4 available':'Catalog fallback')+(next.online?' · AWS pilot until 3:57 pm IST':' · Local only'))
    render()
    return next
  }catch(e){
    const msg=e.name==='TimeoutError'?'No response yet. Please refresh before making another change.':
        e instanceof TypeError?'I lost the connection. Please refresh and start a fresh search.':e.message
    if(params.voice&&params.text&&!signal?.aborted&&state&&
        !/conversation about|spectacles eyeglasses|subscribe|thanks for watching|the train|kitchen|television|channel|subtitles/i.test(params.text)&&
        /\b(check|verify|pair|glasses|frames?|lens(?:es)?|wide|narrow|medium|face|pune|mumbai|fit|under|budget)\b/i.test(params.text))recover(params.text)
    status(msg)
    if(op==='begin')line('headline','The demo is unavailable. Refresh to start a new search.')
    if(signal)throw Error(msg)
  }finally{busy=false;available();waiting()}
}
function expired(){
  clearTimeout(poll)
  state=null
  el('compare').hidden=true
  document.body.classList.remove('comparing')
  for(const name of ['buttons','gallery','choices','facts','credit','caution','note'])el(name).replaceChildren()
  for(const name of ['heard','ask','demo','consent'])el(name).hidden=true
  el('reset').hidden=false
  line('step','Draft unavailable')
  line('headline','This session changed. Start a fresh search.')
  button('buttons','Start a fresh search',()=>doOp('begin'),true)
  available()
}
function recover(text){
  if(!text)return
  editing=false
  input.value=text
  input.focus()
  input.select()
  available()
}
function turn(text,voice=false,signal){
  if(!text.trim())return
  return doOp(editing&&!voice?'edit':'turn',{text:text.trim(),voice},signal)
}
function art(q){return `<div class="art">${drawing(q)}</div>`}
function card(q,i,quote){
  const cost=quote?q.total:q.price
  const why=quote?`${q.hub} → ${q.destination} · ${q.arrival}`:q.reason
  const tag=quote?`${q.name} · ${q.size} · ${q.width} mm`:''
  return `<article class="${i?'':'feature'}">${art(q)}
    <div class="price"><h3>${safe(q.color)} ${safe(q.shape.toLowerCase())}</h3><strong>${money(cost)}</strong></div>
    <p>${safe(why)}</p><p>${safe(tag)}</p>
    ${quote&&!i?`<p>Frame ${money(q.price)} + lenses ${money(q.fee)} ${q.discount?'− offer '+money(q.discount):''} + delivery ${money(q.shipping)}</p>
      <p>${q.stock} in stock · ${q.lab} days in lab + ${q.transit+q.delay} in transit</p>`:''}
    ${!quote||i?`<button data-pick="${i}">${quote?'Choose this pair':'Try this style'}</button>`:''}</article>`
}
function renderComparison(change){
  const box=el('compare')
  box.hidden=!change
  box.replaceChildren()
  document.body.classList.toggle('comparing',!!change)
  const anchor=change?box:el('caution')
  if(anchor.nextElementSibling!==el('buttons'))anchor.after(el('buttons'))
  if(!change)return
  const {old,offer,delta,days,sameLook}=change
  const cost=delta===0?'Same total':money(Math.abs(delta))+(delta>0?' more':' less')
  const date=days===0?'Same arrival':Math.abs(days)+(Math.abs(days)===1?' day':' days')+(days>0?' later':' earlier')
  line('headline',old.id===offer.id?'Review the new route':`Replace ${old.name} with ${offer.name}?`)
  line('note',old.id===offer.id?'The original route is unavailable.':sameLook?'The first pair is unavailable. The alternative has the same colour and shape.':'The first pair is unavailable. This alternative changes the look.')
  const item=(q,label)=>`<div class="pair-cell">
    <div class="kicker">${label}</div>
    <strong>${safe(q.name)}</strong>
    <span>${safe(q.color)} ${safe(q.shape.toLowerCase())} · ${safe(q.size)}</span>
    <span>${safe(q.lens)} lenses · ${q.width} mm</span>
    <b>${money(q.total)} delivered</b>
    <span>${money(q.price)} frame · ${q.shipping?money(q.shipping)+' shipping':'Free shipping'}</span>
    <span>${q.fee?'Lenses '+money(q.fee)+(q.discount?' − '+money(q.discount)+' offer':''):'Lenses included'}</span>
    <span>${safe(q.hub)} → ${safe(q.destination)}</span>
    <span>${safe(q.service)} · ${safe(q.arrival)}</span>
  </div>`
  box.innerHTML=`<div class="pair-grid">${item(old,'Previous') }${item(offer,'Proposed')}</div>
    <div class="pair-delta"><strong>${cost} · ${date}</strong><span>Nothing switched or held.</span></div>`
}
function render(){
  const s=state,st=s.status,hold=st==='held',welcome=st==='welcome',paused=st==='paused'
  document.body.classList.toggle('welcome',welcome)
  line('step',title[st])
  line('headline',welcome?'What kind of glasses would you love?':s.reply)
  line('note',welcome&&hosted?'Try a fictional look or occasion. I’ll suggest frames, then check fit, cost and arrival. Only supported choice codes leave this page.':welcome?'Describe a fictional look or occasion. I’ll suggest frames, then check price and delivery. Your words stay on this Mac.'+(health.online?' Only fictional choice codes go to AWS.':''):s.detail)
  renderComparison(s.comparison)
  el('heard').hidden=(!s.heard&&!draftText)||hold||!!s.comparison
  line('last',(s.voiceDraft?'Draft · ':'')+(draftText||s.heard))
  el('undo').hidden=!s.undo||paused
  el('edit').hidden=!s.heard||['size_help','lens_help'].includes(s.question)||/^(?:yes[, .]+)?(?:check|verify)\b/i.test(draftText)
  el('reset').hidden=hold
  el('facts').replaceChildren()
  const tag=t=>{const x=document.createElement('span');x.textContent=t;el('facts').append(x)}
  if(!paused||s.question==='rx'){
    if(s.face)tag('Face · '+s.face)
    if(s.excludeBlue)tag('Exclude · Blue cut')
    if(s.goal)tag('For · '+s.goal)
    Object.entries(s.requirements).forEach(([k,v])=>tag((labels[k]||k)+' · '+v))
  }
  line('caution',paused?'This request is paused. No cart or hold was created.':
    [...s.changes,s.caution?'Some wording was unclear. Check every detail shown before verifying.':s.voiceDraft?'Voice draft · correct anything I misheard.':''].filter(Boolean).join(' · '))
  el('ask').hidden=hold
  input.placeholder=welcome?'I have an oval face and want a quiet look for work…':'Add a detail or change your mind…'
  el('choices').replaceChildren()
  if(hosted&&welcome)input.placeholder='Try “A softer look for my oval face”…'
  const ideas=welcome?['A quiet look for the boardroom','I have an oval face','Give me a retro look for an art opening']:s.choices
  for(const x of ideas)button('choices',x.includes('brief the board')?'A quiet look for the boardroom':x,()=>{editing=false;turn(x)})
  el('buttons').replaceChildren()
  const option=(t,op,v,main=false)=>button('buttons',t,()=>doOp(op,v===undefined?{}:{value:v}),main)
  if(st==='proposed'){
    option('Switch to '+s.proposal.name+' · '+money(s.proposal.total),'accept',undefined,true)
    button('buttons','Change details',()=>{editing=false;input.focus();status('Tell me what to change. Your limits stay in place until you change them.')})
    if(s.comparison)el('headline').scrollIntoView({block:'nearest'})
  }
  if(st==='review')option('Confirm details & check pair','verify',undefined,true)
  if(st==='ready'){
    option('Approve 5-minute demo hold','hold',undefined,true)
    option('Simulate '+s.quote.hub+' stock-out','sold')
    option('Simulate courier delay','delay')
  }
  if(hold)option('Release hold · '+s.remaining+'s left','release',undefined,true)
  if(st==='none')for(const [i,r] of s.relax.entries())option(r.title,'relax',i)
  el('demo').hidden=!welcome||!health.sample||live
  const quote=s.quote||s.proposal
  const alternatives=[]
  if(quote)for(const candidate of s.options||[]){
    if(![quote,...alternatives].some(x=>x.color===candidate.color&&x.shape===candidate.shape))alternatives.push(candidate)
  }
  let cards=quote?[quote,...alternatives.slice(0,2)]:s.ideas
  const gallery=el('gallery')
  if(cards.length){
    gallery.innerHTML=`<div class="wide kicker">${s.proposal?'Suggested switch · no hold':quote?'Checked totals · delivery included':safe(s.mood)+' · frame prices only'}</div>`+
      cards.map((q,i)=>card(q,i,!!quote)).join('')
    for(const btn of gallery.querySelectorAll('button')){
      const q=cards[+btn.dataset.pick]
      btn.onclick=()=>quote?doOp('select',{value:q.id}):turn(q.color+' '+q.shape+' frames')
    }
  }else if(welcome){
    gallery.innerHTML=`<article class="intro"><div class="kicker">From the collection</div>${art({id:'practice-33',shape:'Round',color:'Brown'})}<h2>Warm brown. Soft curves.</h2><p>Round acetate frames · ₹650 before lenses and delivery</p><button id="tryround">Try this look</button></article>`
    act('tryround',()=>turn('Brown round frames'))
  }else gallery.innerHTML=`<article class="intro"><div class="kicker">${st==='none'?'No verified cart':'Let’s get this right'}</div><h2>${st==='none'?'Your limits still apply.':'I’ll wait for that detail.'}</h2><p>${st==='none'?'Change a limit only if it works for you.':'You can edit the last message or tell me what to change.'}</p></article>`
  let credit=s.thinking?'Finding styles with the local model…':s.source
  if(s.counts)credit+=` · ${s.counts.valid} of ${s.counts.routes} routes passed the stock, date and price checks.`
  else if(cards.length)credit+=' · Style suggestions only. Fit, total and delivery still need checking.'
  if(!hosted&&quote)credit+=' · '+({matched:'Initial pair also checked on AWS',different:'AWS did not match this local quote',unavailable:'AWS check unavailable'}[s.crosscheck]||'Local simulation')
  line('credit',welcome?'Illustrations of fictional frames · 180 options in five sizes':credit)
}
function show(phase,text,sample){
  live=phase!=='off';samplePlayback=!!sample&&live
  el('sound').hidden=!live;el('talk').hidden=live
  el('interrupt').hidden=phase!=='speaking'||sample
  el('finish').hidden=phase!=='listening'||sample||!!hosted
  el('meter').hidden=phase!=='listening'||!!hosted
  line('stop',sample?'Stop sample':phase==='listening'&&!hosted?'Cancel voice':'Stop voice')
  el('demo').hidden=live||!health.sample||state?.status!=='welcome'
  line('soundState',text);status(live?'':text)
}
function metrics(r){
  el('timing').hidden=false
  const v=document.createElement('div')
  const ms=x=>x==null?'n/a':Math.round(x)+' ms'
  v.textContent=`Decode ${ms(r.asrMs)} · speech end → draft ${ms(r.eosToDraft)} · playback scheduled ${ms(r.firstVoice)}`
  el('measures').append(v)
}
function closeSetup(){
  setup?.close()
  el('consent').hidden=true
  el('talk').setAttribute('aria-expanded','false')
}
function tapTarget(){
  return document.querySelector('#buttons button:enabled, #choices button:enabled, #gallery button:enabled')
}
function setupPanel(phase,title,body){
  line('setupTitle',title)
  line('disclose',body)
  el('start').hidden=phase!=='available'
  el('setupPack').hidden=phase!=='downloadable'
  el('retryPack').hidden=['available','installing','checking'].includes(phase)
  el('closePack').hidden=false
  el('tapChoices').hidden=!tapTarget()
  el('type').hidden=!['available','unavailable','noinstall','unsupported','failed','blocked','insecure'].includes(phase)
  if(document.activeElement===document.body||document.activeElement.hidden)el('setupTitle').focus()
  el('consent').scrollIntoView({block:'nearest'})
}
act('talk',()=>{
  if(!el('consent').hidden){closeSetup();return}
  status('');el('consent').hidden=false
  el('talk').setAttribute('aria-expanded','true')
  if(hosted){el('setupTitle').focus();setup.check()}
  else {el('start').hidden=false;el('start').focus()}
  el('consent').scrollIntoView({block:'nearest'})
})
act('setupPack',e=>{if(e.isTrusted&&!el('consent').hidden&&!document.hidden)setup?.install()})
act('retryPack',()=>setup?.check())
act('closePack',()=>{closeSetup();el('talk').focus()})
act('tapChoices',()=>{
  closeSetup()
  const target=tapTarget()||el('talk')
  target.focus()
  target.scrollIntoView({block:'nearest'})
})
act('type',()=>{closeSetup();input.focus()})
act('start',()=>{
  if(el('consent').hidden||document.hidden||busy||(hosted&&!setup.ready()))return
  closeSetup();audioPlayer?.enableAudio();controls.start({pause:el('slow').checked?3.2:1.75});el('stop').focus()
})
act('demo',()=>{closeSetup();audioPlayer?.enableAudio();controls.start({sample:true})})
act('stop',()=>controls.stop(samplePlayback?'Sample stopped.':!hosted&&controls.phase()==='listening'?'Mic off. I discarded any unfinished speech. Use Finish thought to send it next time.':'Voice off. You can type or resume.'))
act('interrupt',()=>controls.interrupt())
act('finish',()=>controls.finish())
act('reset',()=>{controls?.stop('');closeSetup();doOp(state?'restart':'begin')})
act('undo',()=>doOp('undo'))
act('edit',()=>{
  closeSetup();controls.stop('');input.value=draftText||state.heard;editing=true;input.focus();input.select()
  available();status('Send to replace the last message. Earlier turns stay.')
})
el('ask').onsubmit=e=>{e.preventDefault();if(!busy)turn(input.value)}
input.addEventListener('input',()=>{closeSetup();controls?.stop('Voice paused while you type.');available()})
input.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();if(!busy)turn(input.value)}}
document.addEventListener('keydown',e=>{
  if(e.key==='Escape'){if(!el('consent').hidden)el('talk').focus();closeSetup();controls?.stop()}
  if(e.code==='Space'&&e.target===document.body&&controls?.phase()==='speaking'){e.preventDefault();controls.interrupt()}
})
document.addEventListener('visibilitychange',()=>{if(document.hidden)controls?.stop()})
window.addEventListener('pagehide',()=>{closeSetup();controls?.stop()})
globalThis.speechSynthesis?.getVoices()
async function init(){
  try{
    health=await (await fetch('/healthz',{signal:AbortSignal.timeout(6500)})).json()
    if(health.hosted){hosted=await import('./fiction.js');setup=hosted.voiceSetup(setupPanel)}
    else audioPlayer=await import('./playback.js')
    const config={show,recover,expired,speak:audioPlayer?.playback,level:(r,spoken,quiet)=>{el('meter').value=r;if(spoken&&!hosted&&!samplePlayback)line('soundState',quiet>.4?'Pausing… keep speaking or wait to send.':'Hearing your voice · pause or Finish thought to send.')},session:raw,metrics,send:(text,signal)=>turn(text,true,signal)}
    controls=hosted?hosted.device(config):conversation(config)
    el('slow').parentElement.hidden=!!hosted
    line('mode',hosted?'R5.1.3 · Fictional choices · '+(health.liveEnabled?'Bounded Bedrock pilot':'Bedrock trial replay'):`Local · Whisper ${health.asr} · ${health.gemma?'Gemma 4 available':'catalog fallback'}`)
    line('disclose',hosted?hosted.consent:'Fictional requests only. This Mac transcribes in memory with Whisper. Your mic mutes during spoken replies and resumes automatically. Escape stops it. Up to 2 minutes per thought, 5 minutes per session.')
    if(!hosted&&health.online)line('disclose','Fictional requests only. Speech and text stay on this Mac. Only fixed fictional choice codes go to AWS. Your mic mutes during replies and resumes automatically. Escape stops it. Two minutes per thought, five minutes total.')
    await doOp('begin')
  }catch{line('headline','The shop didn’t open.');status('Refresh to reconnect. Typing and voice need the shop server.');el('talk').disabled=true;el('reset').onclick=()=>location.reload()}
}
init()
