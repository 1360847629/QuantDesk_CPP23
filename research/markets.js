'use strict'
const $=s=>document.querySelector(s), panel=$('section'), controls=$('#controls')
const modes={'Walk-forward':'Out-of-sample performance','Portfolio':'Portfolio risk & stress','Factors':'Six-factor attribution','Macro':'US economic indicators','Depth':'Coinbase · Level 2','Trades':'Coinbase · Trade tape','US options':'US stock & ETF options','Chain':'Bitcoin options','Matching':'Execution engineering'}
let active,token=0,cleanup=()=>{},figureUpdate=()=>{}
function add(parent,tag,text,css){
 const x=document.createElement(tag)
 if(text!==undefined)x.textContent=text
 if(css)x.className=css
 parent.append(x)
 return x
}
const fmt=(v,d=4)=>typeof v==='number'?v.toLocaleString('en-US',{maximumFractionDigits:d}):v??'—'
function cards(data,parent=panel){
 const grid=add(parent,'div',undefined,'grid')
 for(const [name,value] of Object.entries(data))add(add(grid,'div',name),'strong',fmt(value))
}
function table(title,cols,rows,parent=panel){
 if(title)add(parent,'h2',title)
 const box=add(parent,'div',undefined,'scroll')
 const t=add(box,'table'),head=t.createTHead().insertRow()
 cols.forEach(c=>add(head,'th',c))
 const body=t.createTBody()
 for(const row of rows){
  const tr=body.insertRow()
  row.forEach((v,i)=>add(tr,'td',fmt(v,8),cols[i].startsWith('Bid')?'bid':cols[i].startsWith('Ask')?'ask':''))
 }
 return box
}
function select(label,list,change){
 const l=add(controls,'label',label+' ')
 const s=add(l,'select')
 list.forEach(x=>add(s,'option',x))
 s.onchange=()=>change(s.value)
 return s
}
function plot(rows,labels){
 const fig=add(panel,'figure')
 const colors=['#5ce3c1','#a7a4ff']
 labels.forEach((k,i)=>add(fig,'span','● '+k+'  ').style.color=colors[i])
 const c=add(fig,'canvas'),ctx=c.getContext('2d')
 const slider=add(fig,'input'),readout=add(fig,'output')
 slider.type='range';slider.min=0;slider.max=rows.length-1;slider.value=slider.max
 slider.setAttribute('aria-label','Observation')
 const vals=rows.flatMap(r=>r.slice(1)),lo=Math.min(...vals),hi=Math.max(...vals)
 function draw(){
  const w=c.clientWidth,h=c.clientHeight,r=window.devicePixelRatio||1
  c.width=w*r;c.height=h*r;ctx.scale(r,r)
  const x=i=>65+(w-74)*i/Math.max(1,rows.length-1),y=v=>h-20-(h-40)*(v-lo)/(hi-lo||1)
  ctx.font='11px monospace';ctx.fillStyle='#a7b9cc'
  for(let j=0;j<5;j++){
   const v=lo+(hi-lo)*j/4
   ctx.fillText(fmt(v,1),0,y(v)+4)
   ctx.fillStyle='#293e51';ctx.fillRect(65,y(v),w-74,1);ctx.fillStyle='#a7b9cc'
  }
  labels.forEach((_,j)=>{
   ctx.beginPath();ctx.strokeStyle=colors[j];ctx.lineWidth=1.6
   rows.forEach((row,i)=>ctx.lineTo(x(i),y(row[j+1])));ctx.stroke()
  })
  ctx.fillRect(x(+slider.value),8,1,h-16)
  readout.textContent=rows[+slider.value].map(v=>fmt(v,3)).join('  /  ')
 }
 c.onpointermove=e=>{slider.value=Math.round((e.offsetX-65)/(c.clientWidth-74)*(rows.length-1));draw()}
 slider.oninput=draw;figureUpdate=draw;draw()
}
window.addEventListener('resize',()=>figureUpdate())
function walk(data){
 const show=s=>{
  panel.replaceChildren()
  const {curve,stats,folds}=data.walk[s]
  add(panel,'p',s+' · '+curve[0][0]+' – '+curve.at(-1)[0]+' · USD 100,000 starting capital · Yahoo Finance adjusted daily closes')
  cards(stats)
  plot(curve,[s+' strategy USD','SPY buy & hold USD'])
  add(panel,'p','504 sessions of training → 126 out of sample. Long or cash. Signals at the prior close. Costs per fill: 2 bp fee, 2 bp slippage and 10 bp × √participation. Maximum 1% of prior daily dollar volume. Zero risk-free rate.')
  table('Rolling evaluation · latest first',['Train start','Train end','Test start','Test end','SMA days','Net %','Costs USD'],[...folds].reverse())
 }
 const picker=select('Instrument',Object.keys(data.walk),show)
 show(picker.value)
}
function portfolio(data){
 const p=data.portfolio
 add(panel,'p',p.symbols.join(' · ')+' | '+p.dates.join(' – ')+' | '+p.count+' common sessions · Yahoo Finance')
 cards(p.stats)
 add(panel,'p','Equal daily weights, no costs, zero risk-free rate. SPY benchmark. Adjusted returns. No forecast or optimization implied.')
 const box=table('Daily return correlations',['Asset',...p.symbols],p.corr.map(([s,...r])=>[s,...r.map(n=>n.toFixed(3))]))
 box.querySelectorAll('tbody tr').forEach((r,i)=>Array.from(r.cells).slice(1).forEach((cell,j)=>{
  const v=p.corr[i][j+1];cell.style.background='rgba('+(v<0?'255,123,126':'66,207,181')+','+Math.abs(v)*.29+')'
 }))
 table('Historical stress windows',['Window','Start','End','Portfolio %','Drawdown %','SPY %'],p.stress)
}
function macro(data){
 const labels={FEDFUNDS:'Effective federal funds rate · %',CPIAUCSL:'CPI · 1982–84 = 100',GDP:'Nominal GDP · USD bn SAAR',UNRATE:'Unemployment · %'}
 function show(s){
  panel.replaceChildren()
  const rows=data.macro[s],last=rows.at(-1)
  cards(Object.fromEntries(Object.entries(data.macro).map(([k,v])=>[k+' · '+v.at(-1)[0],v.at(-1)[1]])))
  add(panel,'p','FRED · '+labels[s]+' · '+(s==='GDP'?'Quarterly':'Monthly')+' · Dates identify observation periods. Latest revisions, excluded from strategy signals.')
  plot(rows,[s])
  const link=add(panel,'a','View '+s+' at FRED ↗');link.href='https://fred.stlouisfed.org/series/'+s
 }
 show(select('Series',Object.keys(data.macro),show).value)
}
function factors(data){
 const f=data.factors
 const show=k=>{
  panel.replaceChildren()
  const {loadings,...summary}=f.results[k]
  add(panel,'p',f.start+' – '+f.end+' · '+f.count+' aligned daily returns · Kenneth French Data Library · '+Object.keys(f.results).slice(1).join(' / '))
  cards(summary)
  const labels=['Market excess','Size','Value','Profitability','Investment','Momentum']
  const box=table('Variance attribution',['Factor','Style','Exposure β','Variance share %'],loadings.map(([key,b,s],i)=>[key,labels[i],b.toFixed(4),s.toFixed(2)]))
  for(const row of box.querySelectorAll('tbody tr')){
   const cell=row.cells[3],v=Number(cell.textContent)
   cell.style.background='linear-gradient(to right,'+(v<0?'#652e42':'#144c49')+' '+Math.min(100,Math.abs(v))+'%,transparent 0)'
  }
  add(panel,'p','OLS on excess returns. Alpha is annualized arithmetically. Shares include cross-factor covariance and can be negative. Factor shares plus residual sum to 100% before rounding.')
  add(panel,'a','Kenneth French Data Library ↗').href='https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html'
 }
 show(select('Portfolio',Object.keys(f.results),show).value)
}
function listed(data){
 const {stamp,chains}=data.listed
 const symbol=select('Underlying',Object.keys(chains),populate)
 const expiry=select('Expiration',[],show)
 function populate(){
  const rows=chains[symbol.value]
  expiry.replaceChildren()
  for(const d of new Set(rows.map(r=>r[0])))add(expiry,'option',d)
  show()
 }
 function show(){
  panel.replaceChildren()
  const rows=chains[symbol.value].filter(r=>r[0]===expiry.value)
  add(panel,'p','Cboe Options · retrieved '+stamp+' · Reported series only. Quotes may be delayed or missing. This is a venue snapshot, not consolidated NBBO.')
  const strikes=new Map()
  for(const [,strike,side,bid,ask,last,vol] of rows){
   if(!strikes.has(strike))strikes.set(strike,{C:[null,null,null,null],P:[null,null,null,null]})
   strikes.get(strike)[side]=[bid,ask,last,vol]
  }
  const volume=side=>rows.filter(r=>r[2]===side).reduce((a,r)=>a+r[6],0)
  cards({'Strikes':strikes.size,'Call volume':volume('C'),'Put volume':volume('P')})
  table(symbol.value+' · '+expiry.value+' · USD',['Call bid','Call ask','Call last','Call vol','Strike','Put bid','Put ask','Put last','Put vol'],
        Array.from(strikes,([strike,q])=>[...q.C,strike,...q.P]))
  add(panel,'a','Cboe symbol data ↗').href='https://www.cboe.com/us/options/market_statistics/symbol_data/'
 }
 populate()
}
function options(data){
 const chain=data.options
 const show=d=>{
  panel.replaceChildren()
  const rows=chain.rows.filter(r=>r[0]===d)
  add(panel,'p','Deribit · BTC · '+chain.stamp+' · Recorded quotes. Premiums in BTC. Underlying and strike in USD. Missing quotes are blank dashes.')
  table(rows.length+' contracts',['Expiry','Strike','C/P','Bid BTC','Ask BTC','Mark IV %','Open interest','Underlying'],rows)
 }
 show(select('Expiry',[...new Set(chain.rows.map(r=>r[0]))],show).value)
}
function matching(d){
 cards(d.bench)
 add(panel,'p','Measured on the build host. Two C++ workers, independent books, 100,000 insert-and-cross pairs. Timings include clock overhead. No network latency.')
 table('Synthetic limit orders · price-time priority',['Order','Side','Price ticks','Lots'],d.orders.map(([buy,p,q],i)=>[i+1,buy?'Buy':'Sell',p,q]))
 table('Matched at the resting price',['Maker ID','Taker ID','Ticks','Lots'],d.matches)
 table('Order lifecycle · synthetic replay',['Instruction','Filled lots','Queue · ID × remaining lots'],d.trace)
}
function stream(data,depth){
 let socket,timer,retry,generation=0
 function stop(){
  generation++;clearInterval(timer);clearTimeout(retry)
  if(socket){socket.onclose=null;socket.close()}
 }
 cleanup=stop
 function show(symbol){
  stop();panel.replaceChildren()
  const product=symbol+'-USD',g=generation
  const status=add(panel,'p'),summary=add(panel,'div'),body=add(panel,'div')
  const saved=depth?data[symbol+'book']:data[symbol+'tape']
  function draw(rows,label){
   status.textContent=product+' · '+label
   const position=body.querySelector('.scroll')?.scrollTop||0
   summary.replaceChildren();body.replaceChildren()
   if(depth){
    const [bid,,ask]=rows[0],mid=(bid+ask)/2
    const bids=rows.reduce((s,r)=>s+r[1],0),asks=rows.reduce((s,r)=>s+r[3],0)
    cards({'Mid USD':mid,'Spread bp':10000*(ask-bid)/mid,'Bid units':bids,'Ask units':asks,'Imbalance %':100*(bids-asks)/(bids+asks)},summary)
    table('Top '+rows.length+' levels',['Bid USD','Bid size','Ask USD','Ask size'],rows,body).scrollTop=position
   }else{
    const qty=rows.reduce((s,r)=>s+r[2],0)
    cards({'Last USD':rows[0][1],'Volume':qty,'VWAP USD':rows.reduce((s,r)=>s+r[1]*r[2],0)/qty,'Trades':rows.length},summary)
    table('Trade tape · newest first',['UTC','Price USD','Size','Maker side'],rows,body).scrollTop=position
   }
  }
  if(saved)draw(depth?saved.rows:saved,'Recorded · '+(depth?saved.stamp:saved[0][0]))
  else status.textContent='Waiting for exchange data'
  const book=new Depth(),trades=[]
  const native=depth && document.body.hasAttribute('data-native')
  let nativeRows
  let dirty=false,last=Date.now(),stamp='',connected=false
  socket=new WebSocket(native?(location.protocol==='https:'?'wss://':'ws://')+location.host+'/native/'+symbol:'wss://ws-feed.exchange.coinbase.com')
  const ws=socket
  if(!native)ws.onopen=()=>ws.send(JSON.stringify({type:'subscribe',product_ids:[product],channels:[depth?'level2_batch':'matches']}))
  ws.onmessage=e=>{
   if(g!==generation)return
   try{
    const msg=JSON.parse(e.data)
    if(native){
     if(msg.product!==product||!msg.rows.length)throw Error('Invalid native data')
     nativeRows=msg.rows
     last=Date.now();stamp=msg.time||new Date(msg.received).toISOString();dirty=true
     return
    }
    if(msg.type==='error')throw Error(msg.message)
    if(msg.product_id!==product)return
    if(depth&&['snapshot','l2update'].includes(msg.type))book.apply(msg)
    else if(!depth&&msg.type==='match'){
     trades.unshift([msg.time,+msg.price,+msg.size,msg.side])
     if(trades.length>100)trades.pop()
    }else return
    last=Date.now();stamp=msg.time||new Date(last).toISOString()
    dirty=true
   }catch{ws.close()}
  }
  timer=setInterval(()=>{
   if(Date.now()-last>15000){ws.close();return}
   if(!dirty)return
   try{
    const age=Date.now()-Date.parse(stamp)
    draw(native?nativeRows:depth?book.top():trades,(age>=-3000&&age<15000?'Live':'Delayed')+(native?' · C++23 / Coinbase · ':' · Coinbase · ')+stamp)
    connected=true;dirty=false
   }catch{ws.close()}
  },600)
  ws.onclose=()=>{
   if(g!==generation)return
   clearInterval(timer)
   status.textContent=product+' · Disconnected · '+(connected?'Stale '+stamp:saved?'Recorded '+(depth?saved.stamp:saved[0][0]):'No quote')+' · retry in 15 s'
   retry=setTimeout(()=>show(symbol),15000)
  }
 }
 show(select('Product',['BTC','ETH'],show).value)
}
async function openDesk(name){
 cleanup();cleanup=()=>{};figureUpdate=()=>{}
 const id=++token
 active=name;panel.replaceChildren();controls.replaceChildren()
 $('h1').textContent=modes[name]
 document.querySelectorAll('nav button').forEach(b=>b.setAttribute('aria-pressed',b.textContent===name))
 const group=name==='Matching'?'engine':['Depth','Trades','Chain','US options'].includes(name)?'exchange':'history'
 $('#status').textContent='Loading…'
 try{
  const res=await fetch('./feeds/'+group+'.json',{cache:'no-cache'})
  if(!res.ok)throw Error('Source unavailable')
  const data=await res.json()
  if(id!==token)return
  $('#status').textContent=(data.asof?'Snapshot retrieved '+data.asof:'C++23 · measured benchmark')+' '+(data.errors||[]).join(' · ')
  if(data.asof && Date.now()-Date.parse(data.asof)>36*3600000)$('#status').textContent='STALE · '+$('#status').textContent
  const render={'Walk-forward':walk,Portfolio:portfolio,Factors:factors,'US options':listed,Macro:macro,Chain:options,Matching:matching,Depth:d=>stream(d,true),Trades:d=>stream(d,false)}
  render[name](data)
 }catch{
  if(id!==token)return
  $('#status').textContent='Snapshot unavailable. Retry the desk shortly.'
  if(['Depth','Trades'].includes(name))stream({},name==='Depth')
 }
}
for(const name of Object.keys(modes))add($('nav'),'button',name).onclick=()=>openDesk(name)
openDesk('Walk-forward')
window.addEventListener('pagehide',()=>cleanup())
window.addEventListener('pageshow',e=>{if(e.persisted)openDesk(active)})
if(location.hostname.endsWith('github.io')){
 fetch('./feeds/refresh.json',{cache:'no-store'}).then(r=>r.json()).then(r=>{
  const age=Date.now()-Date.parse(r.checked)
  $('#verified').textContent=(age>36*3600000?'Refresh overdue':'Build checks passed')+' · '+r.checked+' · '+r.trigger+' |'
 }).catch(()=>{$('#verified').textContent='Refresh status unavailable |'})
}
