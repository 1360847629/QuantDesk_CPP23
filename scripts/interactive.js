 if(name==='BTC')$('.primary').hidden=true
 $('#excel').onclick=download
 cancelCloud()
 const enabled=cloudModes.has(name)
 $('#cloud').hidden=!enabled
 $('#cloudInfo').hidden=!enabled
 $('#engine').textContent='Saved snapshot'
 ++version
 showResult(snapshots[name])
}
const cloudModes=new Set(['Bonds','Options','Risk','Curve','Execution','POV'])
let activeCloud
function cancelCloud(){
 activeCloud?.abort()
 activeCloud=null
}
$('#cloud').onclick=()=>{if($('form').reportValidity())recalculate(true)}
const elapsed=start=>Math.round(performance.now()-start)+' ms'
async function remote(request,signal){
 const response=await fetch('https://quantdeskcpp23-production.up.railway.app/calculate',{
  method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(request),
  credentials:'omit',redirect:'error',referrerPolicy:'no-referrer',signal
 })
 if(!response.ok)throw Error('HTTP '+response.status)
 const r=await response.json()
 if(r?.mode!==request.mode||typeof r.source!=='string'||typeof r.axis!=='string'||
    !Array.isArray(r.line)||r.line.length<2||r.line.length>4096||!r.line.every(Number.isFinite)||
    !Array.isArray(r.inputs)||r.inputs.length!==request.values.length||
    !r.metrics||!Object.keys(r.metrics).length||!Object.values(r.metrics).every(Number.isFinite))
    throw Error('Invalid response')
 return {mode:r.mode,inputs:request.values,source:r.source,axis:r.axis,line:r.line,metrics:r.metrics}
}
let worker,serial=0,current
const pending=new Map()
function runWorker(request){
 if(!worker){
  worker=new Worker('./analytics-worker.js')
  worker.onmessage=({data})=>{
   const call=pending.get(data.id)
   if(!call)return
   pending.delete(data.id)
   if(data.error)call.reject(Error(data.error))
   else call.resolve(data.result||data.bytes)
  }
  worker.onerror=()=>{
   for(const call of pending.values())call.reject(Error('Calculation engine failed to load. Refresh to retry.'))
   pending.clear()
   worker.terminate()
   worker=null
  }
 }
 return new Promise((resolve,reject)=>{
  const id=++serial
  pending.set(id,{resolve,reject})
  worker.postMessage({id,request})
 })
}
function clearResults(){
 current=null
 $('#excel').disabled=true
 $('article').replaceChildren()
 $('figure').hidden=true
 $('details').hidden=true
}
async function recalculate(cloud=false){
 cancelCloud()
 const id=++version
 clearResults()
 $('#status').textContent='Calculating locally · first use loads the pricing engine'
 try{
  const values=Array.from(document.querySelectorAll('form input'),i=>i.value)
  const request={mode,values}
  let prefix=''
  if(cloud&&cloudModes.has(mode)){
   const controller=activeCloud=new AbortController()
   const timer=setTimeout(()=>controller.abort(),15000)
   const start=performance.now()
   $('#status').textContent='Calculating on Railway · the service may be waking up'
   $('#engine').textContent='Connecting to FastAPI…'
   try{
    const result=await remote(request,controller.signal)
    if(id!==version)return
    $('#engine').textContent='Railway · FastAPI → gRPC · round trip '+elapsed(start)
    showResult(result,true)
    return
   }catch(error){
    if(id!==version)return
    const reason=controller.signal.aborted?'timeout':/^HTTP |^Invalid response/.test(error.message)?error.message:'network error'
    prefix='Cloud request failed ('+reason+', '+elapsed(start)+') · '
    $('#status').textContent='Calculating in browser · automatic fallback'
   }finally{
    clearTimeout(timer)
    if(activeCloud===controller)activeCloud=null
   }
  }
  $('#engine').textContent=prefix+'Loading browser engine…'
  const start=performance.now()
  try{
   const result=await runWorker(request)
   if(id===version)showResult(result,true)
  }finally{if(id===version)$('#engine').textContent=prefix+'Browser · '+elapsed(start)}
 }catch(error){if(id===version)$('#status').textContent=error.message}
}
async function download(){
 if(!current)return
 const id=++version,out=current
 $('#excel').disabled=true
 $('#status').textContent='Preparing Excel workbook…'
 try{
  const labels=models[mode][1].split('|')
  if(mode==='Treasury')labels.splice(0,1,'Year',...['1','2','3','5','7','10','20','30'].map(t=>t+'Y par %'))
  const bytes=await runWorker({export:out,labels})
  if(id!==version)return
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob([bytes],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}))
  a.download='QuantDesk-'+mode+'.xlsx'
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),30000)
  $('#status').textContent=out.source
 }catch(error){if(id===version)$('#status').textContent=error.message}
 finally{if(id===version)$('#excel').disabled=false}
}
function showResult(result,edited=false){
 clearResults()
 current=result
 $('#excel').disabled=false
 const {metrics,line,source,axis,ledger}=result
 $('#status').textContent=(edited?'Recalculated · ':'')+source
