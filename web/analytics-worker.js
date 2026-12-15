// No user inputs are sent to a server. Only fixed build assets are downloaded.
importScripts('pricing.js','runtime/pyodide.js')
const runtime=new URL('runtime/',self.location.href).href
async function resource(path,binary=false){
  const response=await fetch(path)
  if(!response.ok) throw Error('Unable to load '+path)
  return binary?response.arrayBuffer():response.text()
}
const ready=(async()=>{
  const [py,engine,code,data]=await Promise.all([
    loadPyodide({indexURL:runtime}),createPricing(),resource('runtime/models.py.txt'),
    resource('api/model-data.json')])
  self.nativePricing=(...args)=>engine.ccall('analytics','string',
      [...Array(8).fill('number'),'string'],args)
  py.globals.set('market_json',data)
  py.runPython(code)
  return py
})()
let excel
async function processRequest({id,request}){
  try{
    const py=await ready
    if(request.export){
      excel=excel||resource('runtime/xlsx.zip',true).then(buf=>py.unpackArchive(buf,'zip'))
      await excel
    }
    py.globals.set('request_json',JSON.stringify(request))
    if(request.export){
      py.runPython('export_excel(json.loads(request_json))')
      const bytes=py.FS.readFile('/tmp/desk.xlsx')
      py.FS.unlink('/tmp/desk.xlsx')
      postMessage({id,bytes},[bytes.buffer])
    }else{
      const response=py.runPython('respond(request_json)')
      postMessage({id,result:JSON.parse(response)})
    }
  }catch(error){
    postMessage({id,error:String(error.message||error).split('\n').filter(Boolean).pop()})
  }
}
let queue=Promise.resolve()
self.onmessage=e=>{queue=queue.then(()=>processRequest(e.data))}
