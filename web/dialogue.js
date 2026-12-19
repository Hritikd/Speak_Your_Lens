// One opt-in conversation, bounded to 5 minutes. Only loopback PCM, never a browser ASR service.
export const RATE=16000
const MAX=120*RATE
const local={mode:'same-origin',redirect:'error',cache:'no-store',credentials:'omit'}
export const wordsFor = r => {
  if (r.stale || (['ready','held'].includes(r.status) && (!r.quote || !r.counts?.valid))) return ''
  if (r.status==='review') return 'Ready? Say check it or tell me what to change.'
  return (r.reply||'').replaceAll('₹','rupees ').replace('Tue,','Tuesday,').replace('Thu,','Thursday,').replace('Dec.','December.')
}

// No capture until opt-in. Retain the same granted stream, with tracks disabled during replies.
export async function source({signal, sample, push, failed}) {
  if (!globalThis.AudioContext || !globalThis.AudioWorkletNode ||
      (!sample&&!navigator.mediaDevices?.getUserMedia)) throw Error('Audio is unavailable. Please type.')
  const ctx=new AudioContext({sampleRate:RATE})
  let stream, node, input, enabled=false, serial=0
  const mute=()=>{
    enabled=false
    serial++
    stream?.getTracks().forEach(t=>t.enabled=false)
    if(node){node.port.onmessage=null;node.disconnect()}
    input?.disconnect()
    if(sample)try{input?.stop()}catch{}
    input=node=undefined
  }
  const close=()=>{
    mute()
    stream?.getTracks().forEach(t=>t.stop())
    ctx.close().catch(()=>{})
  }
  signal.addEventListener('abort',close,{once:true})
  const resume=ctx.resume()
  resume.catch(()=>{})
  if(ctx.sampleRate!==RATE)throw Error('This browser needs a different sample rate. Type instead.')
  if(!sample){
    stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,channelCount:1},video:false})
    if(signal.aborted){stream.getTracks().forEach(t=>t.stop());return}
    stream.getAudioTracks().forEach(t=>{t.enabled=false;t.onended=failed})
  }
  await Promise.all([resume,ctx.audioWorklet.addModule('/pcm-worklet.js')])
  signal.throwIfAborted()
  return {mute,async arm(index){
    mute()
    const id=serial
    if(sample){
      const r=await fetch('/sample/'+index,{...local,signal})
      if(!r.ok)throw Error('Sample unavailable. Please type.')
      const raw=await r.arrayBuffer()
      if(!raw.byteLength || raw.byteLength>MAX*2 || raw.byteLength%2)throw Error()
      if(signal.aborted||serial!==id)return
      const buffer=ctx.createBuffer(1,raw.byteLength/2+4*RATE,RATE)
      const view=new DataView(raw), floats=buffer.getChannelData(0)
      for(let i=0;i<raw.byteLength/2;i++)floats[i]=view.getInt16(2*i,true)/32768
      input=ctx.createBufferSource()
      input.buffer=buffer
    }else{
      stream.getAudioTracks().forEach(t=>t.enabled=true)
      input=ctx.createMediaStreamSource(stream)
    }
    node=new AudioWorkletNode(ctx,'shopper-pcm',{channelCount:1,channelCountMode:'explicit'})
    node.onprocessorerror=failed
    enabled=true
    node.port.onmessage=({data})=>{
      if(enabled&&serial===id&&!signal.aborted)push(new Float32Array(data))
    }
    input.connect(node).connect(ctx.destination)
    if(sample)input.start()
  }}
}

export function endpoint(pause=1.75) {
  const data=new ArrayBuffer(MAX*2)
  const out=new DataView(data)
  let n=0, speech=0,last=0, start=0, floor=0, count=0
  const recent=[]
  return {add(chunk){
    let energy=0
    for(const v of chunk){
      if(n>=MAX)break
      const x=Math.min(1,Math.max(-1,v))
      energy+=x*x
      out.setInt16(2*n++,Math.round(x*(x<0?32768:32767)),true)
    }
    const rms=Math.sqrt(energy/chunk.length)
    // Estimate sustained room level from recent 8 ms worklet windows.
    // A short trough during a sentence must not end the turn.
    if(chunk.length<=640){
      recent.push(rms)
      if(recent.length>150)recent.shift()
      if(++count%10===0&&recent.length>=40){
        const levels=[...recent].sort((a,b)=>a-b)
        floor=levels[Math.floor(levels.length*.18)]
      }
    }
    const foreground=rms>=Math.max(.010,floor*1.9)
    if(foreground){
      if(!start)start=Math.max(1,n-chunk.length)
      speech+=chunk.length
      last=n
    }
    const spoken=speech>=RATE*.16
    return {rms,spoken,foreground,elapsed:n/RATE,quiet:(n-last)/RATE,done:n>=MAX || (spoken && n-last>=pause*RATE)}
  },bytes(){
    if(speech<RATE*.16||n<RATE*.25)return null
    // Retain onset and a little trailing quiet. Suppress long lead-in and idle room noise.
    return data.slice(2*Math.max(0,start-RATE*.35),2*Math.min(n,last+RATE*.28))
  }}
}

export async function decode(body,{session,version,language},signal) {
  const res=await fetch('/speech',{...local,method:'POST',body,signal,headers:{
    'Content-Type':'application/octet-stream','X-Session':session,'X-Version':version,'X-Language':language
  }})
  const r=await res.json()
  if(res.status===409)throw Object.assign(Error('This session expired before transcription. Start a new search and repeat your last detail.'),{stale:true})
  if(!res.ok||r.error||!r.text?.trim())throw Object.assign(Error(r.error||'Please repeat that or type it.'),{draft:r.draft,reason:r.reason})
  return r
}

export function sayLocal(line,{signal,onStart},synth=globalThis.speechSynthesis) {
  return new Promise(resolve=>{
    const voice=synth?.getVoices().find(v=>v.localService===true&&/^en[-_]/i.test(v.lang))
    if(!line||!voice||!globalThis.SpeechSynthesisUtterance||signal.aborted)return resolve(false)
    const u=new SpeechSynthesisUtterance(line)
    u.voice=voice;u.lang=voice.lang;u.rate=1.07
    let ended=false
    const done=ok=>{
      if(ended)return
      ended=true;clearTimeout(timer)
      u.onstart=u.onboundary=u.onend=u.onerror=null
      signal.removeEventListener('abort',cancel)
      resolve(ok)
    }
    const cancel=()=>{done(false);synth.cancel()}
    const timer=setTimeout(cancel,18000)
    let announced=false
    u.onstart=u.onboundary=()=>{if(!ended&&!announced){announced=true;onStart()}}
    u.onend=()=>done(true)
    u.onerror=()=>done(false)
    signal.addEventListener('abort',cancel,{once:true})
    try{synth.speak(u)}catch{done(false)}
  })
}

// Dependencies are injected for deterministic interruption and permission tests.
export function conversation({show,level,send,session,open=source,recognize=decode,speak=sayLocal,
  metrics=()=>{},recover=()=>{},expired=()=>{},clock=globalThis,now=()=>performance.now()}) {
  let run=null
  function stop(note='Voice off. You can type or continue by voice.') {
    const t=run
    if(!t)return
    run=null
    clock.clearTimeout(t.timeout)
    clock.clearTimeout(t.life)
    t.controller.abort()
    t.reply?.abort()
    show('off',note)
  }
  function timeout(t,ms,fn){
    clock.clearTimeout(t.timeout)
    t.timeout=clock.setTimeout(()=>{if(run===t)fn()},ms)
  }
  function status(t,phase,text){
    t.phase=phase
    show(phase,text,t.sample)
  }
  async function listen(t) {
    if(t!==run)return
    if(t.sample&&t.index>=3)return stop('The three fictional turns are complete. Review the details or change anything.')
    if(t.index>=12)return stop('Voice session paused after 12 turns. Your draft is here.')
    t.audio=endpoint(t.pause)
    t.end=null;t.lastMeter=0;t.started=false
    status(t,'listening',t.sample?'Fictional speech · mic off':'Your turn. Pause to send, or tap Finish thought.')
    timeout(t,15000,()=>stop('I didn’t hear a clear voice in 15 seconds. Check the mic level or type one detail.'))
    try{await t.device.arm(t.index)}catch{if(run===t)stop('Audio unavailable. You can keep typing.')}
  }
  async function finish(t) {
    if(t!==run||t.phase!=='listening')return
    t.device.mute()
    if(t.limit)return stop('Two minutes reached. Nothing was submitted. Try a shorter thought or type.')
    const bytes=t.audio.bytes()
    if(!bytes)return stop('I didn’t catch enough voice. Move closer to the mic or type the missing detail. Nothing changed.')
    status(t,'processing','Checking what I heard…')
    timeout(t,30000,()=>stop('That took too long. Check your draft or type instead.'))
    const start=now(),end=t.end??start
    try{
      const r=await recognize(bytes,{...session(),language:t.language},t.controller.signal)
      if(run!==t)return
      const decoded=now()
      if(/^(?:stop|cancel|stop voice|end conversation|stop talking|goodbye)[. !?]*$/i.test(r.text.trim()))return stop()
      const result=await send(r.text,t.controller.signal)
      if(run!==t)return
      t.index++
      const record={eosToDraft:now()-end,asrMs:r.decodeMs,decodeRoundtrip:decoded-start,firstVoice:null}
      const ctl=t.reply=new AbortController()
      status(t,'speaking',t.sample?'Sample · ByFriday is speaking':'ByFriday is speaking · mic muted')
      clock.clearTimeout(t.timeout)
      const ok=await speak(wordsFor(result),{signal:ctl.signal,result,onStart:()=>{record.firstVoice=now()-end}})
      if(run!==t)return
      metrics(record)
      if(!ok&&!ctl.signal.aborted)return stop('No on-device English voice is available. Read the reply and type to continue.')
      if((['paused','held','ready','none','proposed'].includes(result.status)||t.sample&&result.status==='review')&&!ctl.signal.aborted)
        return stop('Voice paused for your review. You can type a change or resume.')
      status(t,'gap','Getting ready for your next thought…')
      timeout(t,ctl.signal.aborted?120:300,()=>listen(t))
    }catch(e){
      if(run===t){
        stop(e.message||'Unable to check speech. Please type.')
        if(e.stale)expired()
        if(e.draft)recover(e.draft)
      }
    }
  }
  async function start({sample=false,language='en',pause=1.75}={}) {
    stop()
    const t=run={controller:new AbortController(),sample,index:0,language,pause}
    t.life=clock.setTimeout(()=>{if(run===t)stop('Voice paused after five minutes.')},300000)
    status(t,'opening',sample?'Preparing fictional speech…':'Allow microphone access to speak.')
    timeout(t,25000,()=>stop('Microphone access timed out. Type instead.'))
    try{
      t.device=await open({sample,signal:t.controller.signal,failed:()=>{if(run===t)stop('Microphone disconnected. Type instead.')},
        push:chunk=>{
          if(run!==t||t.phase!=='listening')return
          const m=t.audio.add(chunk)
          if(m.foreground)t.end=now()
          if(m.elapsed-t.lastMeter>.1){
            t.lastMeter=m.elapsed
            level(m.rms,m.spoken,m.quiet)
          }
          if(m.spoken&&!t.started){
            t.started=true
            timeout(t,120000,()=>stop('Two minutes reached. Nothing was submitted.'))
          }
          if(m.elapsed>=120)t.limit=true
          if(m.done)finish(t)
        }})
      if(run===t)await listen(t)
    }catch(e){
      if(run===t)stop(e.name==='NotAllowedError'?'Microphone access declined. You can still type.':'Audio setup failed. Please type instead.')
    }
  }
  return {
    start,stop,active:()=>!!run,phase:()=>run?.phase,
    interrupt:()=>{if(run?.phase==='speaking')run.reply.abort()},
    finish:()=>{if(run?.phase==='listening')return finish(run)}
  }
}
