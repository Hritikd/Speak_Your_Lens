// Only synthetic prompts. Report the Web Audio scheduling event, never claim speaker timing.
import {sayLocal} from './dialogue.js'
let ctx
const buffers=new Map()
export function enableAudio(){
  if(!ctx)ctx=new AudioContext()
  ctx.resume().catch(()=>{})
}
export async function playback(line,options){
  const {signal,onStart,result:s}=options
  let key=s.status==='review'?'review':s.question
  if(!['review','clarify'].includes(s.status))return sayLocal(line,options)
  if(key==='wear'&&s.ideas?.length)key=({'Round':'round','Rectangle':'rectangle','Cat Eye':'cat','Square':'square'})[s.ideas[0].shape]
  if(!['review','size_help','heard_lens','lens_help','round','rectangle','cat','square','where','lens','size','city','deadline','budget','ambiguous'].includes(key))return sayLocal(line,options)
  try{
    if(!buffers.has(key)){
      const res=await fetch('/sample/voice-'+key,{signal,mode:'same-origin',credentials:'omit',redirect:'error'})
      if(!res.ok)throw Error()
      const v=new DataView(await res.arrayBuffer())
      const b=ctx.createBuffer(1,v.byteLength/2,16000),data=b.getChannelData(0)
      for(let i=0;i<data.length;i++)data[i]=v.getInt16(i*2,true)/32768
      buffers.set(key,b)
    }
    if(signal.aborted)return false
    if(ctx.state!=='running')return sayLocal(line,options)
    const sound=ctx.createBufferSource()
    sound.buffer=buffers.get(key)
    sound.connect(ctx.destination)
    return new Promise(resolve=>{
      const abort=()=>{try{sound.stop()}catch{};resolve(false)}
      signal.addEventListener('abort',abort,{once:true})
      sound.onended=()=>{signal.removeEventListener('abort',abort);sound.disconnect();resolve(true)}
      sound.start()
      onStart()
    })
  }catch{return signal.aborted?false:sayLocal(line,options)}
}
