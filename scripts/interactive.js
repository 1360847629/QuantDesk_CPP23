 if(name==='BTC')$('.primary').hidden=true
 $('#excel').onclick=download
 ++version
 showResult(snapshots[name])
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
async function recalculate(){
 const id=++version
 clearResults()
 $('#status').textContent='Calculating locally · first use loads the pricing engine'
 try{
  const values=Array.from(document.querySelectorAll('form input'),i=>i.value)
  const result=await runWorker({mode,values})
  if(id===version)showResult(result,true)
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
