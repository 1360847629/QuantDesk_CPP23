function interactive(parent){
 const block=add(parent,'details')
 add(block,'summary','Order simulator · C++23 / WebAssembly')
 add(block,'p','Local test book, initially empty. Submit a sell limit and a matching buy to see a fill. Amend replaces the remaining quantity. All prices are integer ticks.')
 const form=add(block,'form',undefined,'row')
 function choice(label,options){
  const s=add(add(form,'label',label+' '),'select')
  options.forEach(v=>add(s,'option',v))
  return s
 }
 const action=choice('Action',['Limit GTC','IOC','FOK','Post only','Market','Amend','Cancel','Reset book'])
 const side=choice('Side',['Sell','Buy'])
 function field(label,value){
  const i=add(add(form,'label',label),'input')
  i.type='number';i.min=1;i.max=100000000;i.step=1;i.required=true;i.value=value
  return i
 }
 const id=field('Order ID',1),price=field('Ticks',10000),qty=field('Lots',10)
 const send=add(form,'button','Run locally')
 const log=add(block,'ol')
 let next=1
 function update(){
  const op=action.selectedIndex
  side.disabled=op>=5
  price.disabled=op===4||op>=6
  qty.disabled=op>=6
  id.disabled=op===7
  if(op<5)id.value=next
 }
 action.onchange=update
 let engine
 form.onsubmit=async e=>{
  e.preventDefault()
  const op=action.selectedIndex,key=+id.value,args=[op,side.selectedIndex,key,+price.value,+qty.value]
  const tag=action.value+' #'+key+(op<5?' '+side.value:'')
  send.disabled=true
  try{
   engine=engine||await createMatcher()
   const message=engine.ccall('submit_order','string',Array(5).fill('number'),args)
   if(op===7){next=1;log.replaceChildren()}
   else if(op<5&&!message.startsWith('Rejected'))next=key+1
   const item=add(log,'li',tag+' · '+message)
   log.prepend(item)
   update()
  }catch{add(log,'li','Cannot load the WebAssembly engine. Reload this page.')}
  finally{send.disabled=false}
 }
}
