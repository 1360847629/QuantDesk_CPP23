'use strict'
// All child orders in this module are hypothetical. Prices and fees are cents.
function simulateExecution(quantity,method,side,route){
 if(!Number.isSafeInteger(quantity)||quantity<1||quantity>100000||
    !['TWAP','VWAP','Iceberg'].includes(method)||!['Buy','Sell'].includes(side)||
    !['Best net','Venue A'].includes(route))throw Error('Invalid configuration')
 const direction=side==='Buy'?1:-1
 const forecast=[20,13,9,7,6,8,14,23],volume=[22,11,10,6,5,9,16,21]
 const mid=[10000,10004,10001,9996,10002,10008,10011,10007]
 let filled=0,amount=0,target=0,rows=[]
 for(let i=0;i<mid.length;i++){
  const weight=method==='VWAP'?forecast[i]:12.5
  target+=quantity*weight/100
  let due=method==='Iceberg'?Math.min(250,quantity-filled):Math.round(target)-filled
  const venues=[
   {name:'A',depth:volume[i]*25,price:mid[i]+direction*(i%2?2:1),fee:.3},
   {name:'B',depth:volume[i]*15,price:mid[i]+direction*(i%2?1:2),fee:.1}]
  const net=v=>v.price+direction*v.fee
  if(route==='Venue A')venues.pop()
  else venues.sort((a,b)=>direction*(net(a)-net(b)))
  for(const v of venues){
   if(!due)break
   const size=Math.min(due,v.depth)
   due-=size;filled+=size;amount+=size*net(v)
   rows.push([i+1,v.name,size,v.price/100,v.fee*size/100,quantity-filled])
  }
 }
 const benchmark=mid.reduce((a,m,i)=>a+m*volume[i]/100,0)
 return {rows,filled,avg:amount/filled/100,benchmark:benchmark/100,
         cost:direction*(amount/filled/benchmark-1)*10000}
}
if(typeof module!=='undefined')module.exports=simulateExecution

function executionLab(){
 view.innerHTML='<div class="row"><h2>Execution analysis</h2><small>SIMULATED · TWO VENUES</small></div>'+
 '<div class="grid"><article><h2>Parent order</h2><form id="executionForm" class="group">'+
 picker('execSide','Side',['Buy','Sell'],'Buy')+
 '<label>Shares <input type="number" min="1" max="100000" required value="2000" id="execSize"></label>'+
 picker('execRoute','Routing',['Best net','Venue A'],'Best net')+
 picker('execMethod','Fill detail',['TWAP','VWAP','Iceberg'],'VWAP')+
 '<button>Compare</button></form><div id="comparison"></div></article>'+
 '<article><h2>How to read the results</h2><p>Positive cost means worse execution than the market VWAP after fees. Fill rate matters because the cost excludes unfilled shares.</p>'+
 '<p>Eight synthetic intervals · TWAP targets equal slices. VWAP follows a forecast volume curve. Iceberg reveals up to 250 shares once per interval.</p>'+
 '<p>Best net prioritizes price after fees, then uses the second venue if needed. Unfilled TWAP and VWAP quantities roll forward. No broker connection.</p></article></div>'+
 '<article><div id="fills"></div></article>'
 function update(e){
  e?.preventDefault()
  const q=Number($('#execSize').value)
  if(!$('#executionForm').checkValidity())return
  const methods=['TWAP','VWAP','Iceberg']
  const runs=methods.map(m=>simulateExecution(q,m,$('#execSide').value,$('#execRoute').value))
  const ix=methods.indexOf($('#execMethod').value),selected=runs[ix]
  $('#comparison').innerHTML=cards([['Filled',fmt(selected.filled,0)],['Outstanding',fmt(q-selected.filled,0)],['Market VWAP','$'+fmt(selected.benchmark,4)]])+
   table(['Algorithm','Fill rate','Net price','Cost · bp'],runs.map((r,i)=>[methods[i],fmt(100*r.filled/q,1)+'%',fmt(r.avg,4),signed(r.cost)]))
  $('#fills').innerHTML='<h2>'+methods[ix]+' · child fills</h2>'+table(['Interval','Venue','Shares','Price USD','Fee USD','Remaining'],selected.rows.map(r=>[...r.slice(0,3),fmt(r[3]),fmt(r[4],3),r[5]]))
 }
 $('#executionForm').onsubmit=update
 $('#executionForm').onchange=update
 update()
}

async function showMetrics(element,url,template){
 try{
  const response=await fetch('feeds/'+url,{cache:'no-store'})
  if(!response.ok)throw Error()
  element.innerHTML=template(await response.json())
 }catch{element.textContent='Build metrics unavailable'}
}
function outlook(){
 view.innerHTML='<article id="forecast"></article><article><h2>Model evaluation</h2><p>SPY next-session adjusted close return · ridge regression · 20 features from five assets · regularization 10.</p><p>Each of 60 forecasts trains on earlier observations only. The benchmark predicts zero change. Lower mean absolute error (MAE) is better. Positive predictions are classified as up.</p><p>Research estimate only. The model has no connection to order routing.</p></article>'
 showMetrics($('#forecast'),'outlook.json',d=>'<div class="row"><h2>SPY · return forecast</h2><small>AS OF '+d.asof+'</small></div>'+
 cards([['Next session',signed(100*d.next_return)+'%'],['Model MAE',fmt(d.mae*10000,1)+' bp'],['Zero baseline',fmt(d.baseline*10000,1)+' bp'],['Direction accuracy',fmt(100*d.hit,1)+'%']])+
 '<p>'+(d.mae<d.baseline?'The model reduced':'The model did not reduce')+' mean absolute error versus the zero-return baseline over the last 60 sessions.</p>')
}
