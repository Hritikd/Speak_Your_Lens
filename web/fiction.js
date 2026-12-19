import {wordsFor,sayLocal} from './dialogue.js'
export const consent='Fictional requests only. Voice recognition runs on your device.'
const clean=text=>text.toLowerCase().replaceAll('’',"'").replace(/(\d),(?=\d{3}\b)/g,'$1').replace(/₹/g,'').replace(/[.,?!-](?!\d)/g,' ').replace(/\s+/g,' ').trim()
export function encode(text,book){
  let value=clean(text)
  // Only collapse an explicit positive shape and a different rejected shape.
  // No generic deletion of negations. Unknown residue still fails closed.
  const form=x=>x.startsWith('rect')?'rectangle':x==='circular'?'round':x
  value=value.replace(/\b(round|circular|square|rectangles?|rectangular|cat eye|oval)(?: (?:frames?|glasses|ones?))? (?:but )?(?:not|no|instead of|rather than) (?:the |a |an )?(round|circular|square|rectangles?|rectangular|cat eye|oval)(?: (?:frames?|glasses|ones?))?(?=$| please$)/,(m,a,b)=>form(a)===form(b)?m:form(a)+' frames')
  value=value.replace(/^(?:yes |yeah |okay )?(?:please )?(?:check|verify) (?:that |my |the |this )?(?:pair|details|it|glasses)(?: please)?$/,'check the pair')
  value=value.replace(/\bno later than (?=(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b)/g,'by ')
  value=value.replace(/\bnot a rupee over (?=\d)/g,'up to ')
  value=value.replace(/\bclear(?: lenses)? (?:instead of|rather than) blue cut(?: lenses)?$/,'clear lenses')
  const lens=value.match(/^(?:(?:no )?i (?:want|prefer|need) |(?:please )?(?:switch to |make (?:it|that) )?)(clear|blue cut)(?: lens(?:es)?)?(?: instead)? (?:but )?not (clear|blue cut)(?: lens(?:es)?)?(?: please)?$/)
  if(lens && lens[1]!==lens[2] && !text.includes('?'))value=lens[1]+' lenses'
  else if(/\b(?:clear|blue cut)\b.*\bnot (?:clear|blue cut)\b/.test(value))throw Error('Which lens should I keep? Say “clear lenses” or “blue cut lenses”. Nothing sent.')
  const parts=book.clauses.flatMap((s,i)=>[s,...book.aliases[i]].map(x=>[clean(x),i])).sort((a,b)=>b[0].length-a[0].length)
  const codes=[]
  const fail=()=>{
    const hint=/\b(?:check|pair|yes)\b/.test(value)?'To check a draft, use Confirm details or say “check it”.':
      /\b(?:lens|lenses|cut|vision)\b/.test(value)?'Try “compare lenses”, “clear lenses” or “blue cut”.':
      /\b(?:size|measure|fit)\b/.test(value)?'Say “my first pair” or choose Help with size.':
      /\b(?:frames?|round|rectang\w+|square|shape)\b/.test(value)?'Tell me which shape to keep, such as “round frames”.':
      /\d|₹|budget/.test(value)?'Try one fictional budget, such as “under ₹1,800” or “up to ₹650”.':
      'Try the choices on screen or change just one detail.'
    throw Error('I couldn’t match that to this fictional shop. '+hint+' Nothing sent.')
  }
  while(value){
    const pair=parts.find(([key])=>value===key||value.startsWith(key+' '))
    if(pair){codes.push(pair[1]);value=value.slice(pair[0].length).trim();continue}
    const next=value.replace(/^(?:can you get me some|i need these|i'd prefer|i only want|only|i prefer|stick with|i meant|stylish|sleek|chic|trendy|smart|fashionable|elegant|classy|nice|instead|allow|i have|i want|i need|i wear|i am|i'm looking for|i would like|i'd like|i'm|please|a|an|something|for|glasses that suit|glasses|with|that|but|in|and|size|fit|frame|total|rupees|including delivery|delivery to|to|make it|my size is|my|the)\b\s*/,'')
    if(next===value)fail()
    value=next
  }
  if(!codes.length||codes.length>12||new Set(codes).size!==codes.length||codes.filter(i=>i<book.styles.length).length>1)fail()
  if(codes.length>1&&codes.some(i=>['Yes, check the panel.','Check the pair','My first pair','Compare lenses','Continue without size','Help with size'].includes(book.clauses[i])))fail()
  return codes
}

// The browser may hide an already installed pack from another site. Never infer
// availability from storage, user agent, a previous visit, or the Mac companion.
const packOptions=()=>({langs:['en-US'],processLocally:true})
function engine(root){
  return [root.SpeechRecognition,root.webkitSpeechRecognition].find(C=>
    typeof C?.available==='function' && C.prototype && 'processLocally' in C.prototype)
}
function failure(error){
  return ['NotAllowedError','SecurityError'].includes(error?.name)?'blocked':
    error?.name==='InvalidStateError'?'inactive':'failed'
}
export const setupCopy={
  checking:['Checking English (US)…','The microphone is off.'],
  available:['English (US) is ready','Start conversation to use your microphone. Allow mic access if asked. Speech stays on this device. Only fictional choices go to the shop. The mic resumes after replies. Escape stops voice.'],
  downloadable:['Set up voice for this site','Selecting Set up allows your browser to download and store the English (US) speech pack, or enable it here if already installed. The download may start immediately. Your microphone stays off until you start separately.'],
  installing:['Setting up English (US)…','Follow your browser’s prompt if shown. Closing this panel won’t cancel a browser download. Your mic is off.'],
  downloading:['English (US) is downloading','Your browser is preparing local speech. Check again when it finishes. The microphone is off.'],
  declined:['Setup didn’t finish','The download may have been declined or interrupted. Check again to see whether setup is needed. Your mic is off.'],
  blocked:['Voice setup is blocked','The browser or site policy prevented this check or setup. Open the shop directly in a supported browser and check again. Your mic is off.'],
  inactive:['Return to the shop','Keep this tab open and check again. The mic is off.'],
  unavailable:['English (US) is unavailable','This browser cannot provide local English recognition here. Try another supported browser or choose a look below.'],
  unsupported:['Local speech isn’t supported here','Open this page in a browser with on-device English recognition, or use the shopping buttons. No cloud dictation is used.'],
  noinstall:['This browser can’t set up English here','It can check local speech but offers no installer. Try another supported browser or use the shopping buttons.'],
  insecure:['Voice requires a secure page','Open the shop’s HTTPS link directly. The microphone is off.'],
  failed:['Couldn’t check or set up voice','Check your connection and try again. We won’t switch to online dictation.'],
  timeout:['The browser hasn’t responded','Check again. A browser download may still finish. Your microphone is off.']
}
export async function packStatus(root=globalThis){
  if(root.isSecureContext===false)return 'insecure'
  const C=engine(root)
  if(!C)return 'unsupported'
  try{
    const state=await C.available(packOptions())
    if(state==='downloadable'&&typeof C.install!=='function')return 'noinstall'
    return ['available','downloadable','downloading','unavailable'].includes(state)?state:'failed'
  }catch(e){return failure(e)}
}

// Probe, consent to installation, and microphone start are independent actions.
// A stale promise must never reopen a dismissed panel or start recognition.
export function voiceSetup(render,root=globalThis,clock=globalThis){
  let epoch=0,state='closed',timer
  function show(s){
    state=s
    render(s,...setupCopy[s])
  }
  function close(){epoch++;clock.clearTimeout(timer);state='closed'}
  async function run(install){
    if(install&&state!=='downloadable')return
    if(state==='installing'||state==='checking')return
    const id=++epoch
    show(install?'installing':'checking')
    timer=clock.setTimeout(()=>{
      if(id===epoch){epoch++;show('timeout')}
    },install?120000:6000)
    try{
      if(install){
        // Keep this call synchronous with the explicit setup click.
        const ok=await engine(root).install(packOptions())
        if(id!==epoch)return
        if(ok!==true){show('declined');return}
      }
      const next=await packStatus(root)
      if(id===epoch)show(install&&next==='downloadable'?'declined':next)
    }catch(e){if(id===epoch)show(failure(e))}
    finally{if(id===epoch)clock.clearTimeout(timer)}
  }
  return {check:()=>run(false),install:()=>run(true),close,ready:()=>state==='available'}
}
const recognitionErrors={
  'not-allowed':'Microphone access was denied. Check the site’s microphone permission before trying again.',
  'service-not-allowed':'Local speech is blocked for this site. Open Talk to me to check setup again.',
  'language-not-supported':'English (US) isn’t ready here. Open Talk to me to check setup again.',
  'audio-capture':'No working microphone was found. Check your input device and try again.',
  'no-speech':'I didn’t hear a request. Tap Talk to me to try again.',
  'network':'The browser reported a connection error. No online dictation was requested.'
}

// Explicitly require an installed on-device pack. Never delegate to network-backed recognition.
export function device({show,send,recover=()=>{}},root=globalThis){
  let run
  function stop(msg='Voice off. Type to continue.'){
    const t=run
    if(!t)return
    run=null;clearTimeout(t.life);clearTimeout(t.timer);t.reply?.abort();t.end.abort()
    try{t.rec?.abort()}catch{}
    show('off',msg)
  }
  function phase(t,p,message){t.phase=p;show(p,message)}
  function listen(t){
    if(run!==t)return
    if(t.count>=12)return stop('Paused at 12 turns. You can resume.')
    const rec=t.rec=new t.Service()
    rec.processLocally=true;rec.lang='en-US';rec.interimResults=true;rec.continuous=false
    if(rec.processLocally!==true)return stop('Local speech is unavailable. Please type.')
    const active=()=>run===t&&rec===t.rec&&t.phase==='listening'
    phase(t,'listening','Your turn. Speak a fictional request, then pause.')
    t.timer=setTimeout(()=>{if(active())stop('No completed phrase in 30 seconds. Tap Talk to me to retry.')},30000)
    let text='',draft='',ok=true
    rec.onresult=e=>{
      if(!active())return
      const r=Array.from(e.results)
      draft=r.map(x=>x[0].transcript).join(' ').trim()
      text=r.filter(x=>x.isFinal).map(x=>x[0].transcript).join(' ').trim()
      ok=r.every(x=>x.isFinal && x[0].confidence>=.8)
      show('listening','Draft · '+r.map(x=>x[0].transcript).join(' ').slice(0,180))
    }
    rec.onerror=e=>{if(active())stop(recognitionErrors[e.error]||'Voice stopped. Tap Talk to me to retry. Nothing added.')}
    rec.onend=async()=>{
      if(!active())return
      clearTimeout(t.timer);t.rec=null
      if(!ok||!text){
        if(draft&&/\b(?:frame|frames|lenses|face|fit|wide|pune|mumbai|check)\b/i.test(draft)&&!/conversation about|thank you for|subscribe|subtitles/i.test(draft))recover(draft)
        return stop('I’m unsure what was said. Correct the draft or type one detail. Nothing added.')
      }
      if(/^(?:stop|cancel|stop voice|end conversation|goodbye)[.!? ]*$/i.test(text))return stop()
      try{
        phase(t,'processing','Checking your fictional choices…')
        const result=await send(text,t.end.signal)
        if(t!==run)return
        t.count++;t.reply=new AbortController()
        phase(t,'speaking','ByFriday is speaking · mic off')
        const heard=await sayLocal(wordsFor(result),{signal:t.reply.signal,onStart:()=>{}})
        if(t!==run)return
        if(!heard&&!t.reply.signal.aborted)return stop('No spoken reply was available. Read the result and tap Talk to me to speak again.')
        if(!['clarify','review'].includes(result.status))return stop('Paused for your review.')
        phase(t,'gap','Your turn next…')
        t.timer=setTimeout(()=>{try{listen(t)}catch{stop('Please type instead.')}},350)
      }catch(e){if(t===run)stop(e.message)}
    }
    rec.start()
  }
  return {stop,phase:()=>run?.phase,active:()=>!!run,interrupt:()=>run?.reply?.abort(),finish:()=>{},
    async start(){
      stop()
      const t=run={end:new AbortController(),count:0,Service:engine(root)}
      phase(t,'opening','Checking for on-device speech…')
      t.life=setTimeout(()=>{if(t===run)stop('Voice paused after five minutes.')},300000)
      try{
        t.timer=setTimeout(()=>{if(run===t)stop('The speech check timed out. Open Talk to me to retry.')},6000)
        const state=await packStatus(root)
        clearTimeout(t.timer)
        if(run!==t)return
        if(state!=='available')return stop(setupCopy[state][0]+'. Open Talk to me to check setup.')
        listen(t)
      }catch(e){if(run===t)stop(e.name==='NotAllowedError'?recognitionErrors['not-allowed']:'The browser couldn’t start local speech. Check your microphone and try again.')}
    }}
}
