'use strict'
const $=s=>document.querySelector(s), view=$('#view')
const fmt=(v,n=2)=>Number.isFinite(v)?v.toLocaleString('en-US',{minimumFractionDigits:n,maximumFractionDigits:n}):'—'
const signed=x=>(x>=0?'+':'')+fmt(x)
const colors=['#52e2bf','#81b6ff','#ffc879','#d9a1ff']
const names=['Walk-forward','60-day trend','200-day trend','Buy & hold']
let data,h,ex,years,asset='SPY',days=63,coin='BTC',dispose=()=>{},redraw=()=>{}
function table(head,rows){
 return '<div class="scroll"><table><thead><tr>'+head.map(k=>'<th>'+k+'</th>').join('')+'</tr></thead><tbody>'+
 rows.map(r=>'<tr>'+r.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'
}
function picker(id,label,items,selected){
 return '<select id="'+id+'" aria-label="'+label+'">'+items.map(v=>'<option '+(v==selected?'selected':'')+'>'+v+'</option>').join('')+'</select>'
}
const cards=rows=>'<div class="cards">'+rows.map(([label,v,cls])=>'<div><p>'+label+'</p><strong class="'+(cls||'')+'">'+v+'</strong></div>').join('')+'</div>'
const plotBox='<canvas tabindex="0" aria-label="Chart. Arrow keys inspect observations"></canvas><output id="cursor"></output>'
function chart(series,labels,describe,bars){
 const c=$('canvas'),ctx=c.getContext('2d'),n=labels.length,all=bars?bars.flatMap(b=>[b[2],b[3]]):series.flat()
 const low=Math.min(...all),high=Math.max(...all),pad=(high-low)*.06||1
 let index=n-1
 function draw(){
  const w=c.clientWidth,height=c.clientHeight,dpr=window.devicePixelRatio||1
  c.width=w*dpr;c.height=height*dpr;ctx.scale(dpr,dpr)
  const bottom=height-(bars?67:30),x=i=>6+(i+.5)*(w-81)/n,y=p=>12+(high+pad-p)/(high-low+2*pad)*(bottom-12)
  ctx.font='11px monospace';ctx.fillStyle='#a1b3cb';ctx.strokeStyle='#253347'
  for(let j=0;j<=4;j++){
   const level=low+(high-low)*j/4
   ctx.fillText(fmt(level,high>999?0:2),w-70,y(level)+4)
   ctx.beginPath();ctx.moveTo(2,y(level));ctx.lineTo(w-75,y(level));ctx.stroke()
  }
  if(bars){
   const max=Math.max(1,...bars.map(b=>b[5])),width=Math.max(1,(w-81)/n*.66)
   bars.forEach(([d,o,hi,lo,close,v],i)=>{
    ctx.fillStyle=close>=o?colors[0]:'#ff869a'
    ctx.fillRect(x(i),y(hi),1,Math.max(1,y(lo)-y(hi)))
    ctx.fillRect(x(i)-width/2,y(Math.max(close,o)),width,Math.max(1,Math.abs(y(o)-y(close))))
    ctx.globalAlpha=.45;ctx.fillRect(x(i)-width/2,height-24,width,-v/max*36);ctx.globalAlpha=1
   })
  }else series.forEach((line,j)=>{
   ctx.strokeStyle=colors[j];ctx.lineWidth=1.7;ctx.beginPath()
   line.forEach((v,i)=>i?ctx.lineTo(x(i),y(v)):ctx.moveTo(x(i),y(v)));ctx.stroke()
  })
  ctx.fillStyle='#a1b3cb'
  const ticks=Math.min(w<450?3:6,n)
  for(let i=0;i<ticks;i++){
   const k=Math.round((n-1)*i/Math.max(1,ticks-1))
   ctx.fillText(labels[k],Math.max(0,x(k)-28),height-4)
  }
  ctx.strokeStyle='#8daac1';ctx.setLineDash([3,4]);ctx.beginPath();ctx.moveTo(x(index),5);ctx.lineTo(x(index),height-21);ctx.stroke()
  $('#cursor').textContent=labels[index]+'   '+describe(index)
 }
 c.onpointermove=e=>{index=Math.max(0,Math.min(n-1,Math.floor((e.offsetX-6)/(c.clientWidth-81)*n)));draw()}
 c.onkeydown=e=>{if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();index=Math.max(0,Math.min(n-1,index+(e.key==='ArrowRight'?1:-1)));draw()}}
 redraw=draw;draw()
}
window.addEventListener('resize',()=>redraw())
function overview(){
 const p=h.portfolio,walk=h.walk[asset],nav=walk.curve.at(-1)[1],delta=nav-walk.curve.at(-2)[1]
 view.innerHTML='<div class="row"><h2>'+asset+' · Walk-forward portfolio</h2><p>Simulated USD · $100,000 initial · '+walk.curve.at(-1)[0]+'</p></div>'+
 cards([['Portfolio value','$'+fmt(nav)],['Last session P&L',signed(delta),delta>=0?'up':'down'],['Net return',signed(nav/1000-100)+'%'],['Sharpe',fmt(walk.stats.Sharpe)],['Max drawdown',fmt(Math.abs(walk.stats['Max DD %']))+'%','down']])+
 '<div class="grid"><article><div class="row"><h2>Daily candles</h2><div class="group">'+picker('asset','Instrument',p.symbols,asset)+picker('range','Sessions',[21,63,126,252],days)+'</div></div><p>Yahoo Finance · historical OHLC in USD · volume in shares</p>'+plotBox+
 '<p>Hover or use ← → to inspect a session. Portfolio returns use adjusted closes over the full test period.</p></article>'+
 '<article><div class="row"><h2>Level 2 · USD</h2>'+picker('coin','Coinbase market',['BTC','ETH'],coin)+'</div><p id="feed"></p><div id="book"></div></article></div>'
 const bars=data.bars[asset].slice(-days)
 chart([],bars.map(b=>b[0]),i=>['O','H','L','C','Vol'].map((k,j)=>k+' '+fmt(bars[i][j+1],j===4?0:2)).join('   '),bars)
 $('#asset').onchange=e=>{asset=e.target.value;openTab('Overview')}
 $('#range').onchange=e=>{days=+e.target.value;openTab('Overview')}
 $('#coin').onchange=e=>{coin=e.target.value;openTab('Overview')}
 connect()
}
function connect(){
 const snap=ex[coin+'book'],product=coin+'-USD',box=$('#book'),status=$('#feed')
 let socket,timer,retry,closed=false
 function show(rows,label){
  const top=rows.slice(0,9),max=Math.max(...top.flatMap(r=>[r[1],r[3]]))
  const size=(v,color)=>'<div style="background:linear-gradient(to left,'+color+' '+(v/max*100)+'%,transparent 0)">'+fmt(v,5)+'</div>'
  box.innerHTML=table(['Bid size','Bid','Ask','Ask size'],top.map(([b,v,a,u])=>[size(v,'#16403d'),'<span class="up">'+fmt(b)+'</span>','<span class="down">'+fmt(a)+'</span>',size(u,'#472536')]))+
    '<p>Spread $'+fmt(rows[0][2]-rows[0][0])+' · sizes in '+coin+'</p>'
  status.textContent='Coinbase · '+label
 }
 function saved(){status.dataset.updates=0;show(snap.rows,'snapshot '+snap.stamp);$('#tick').textContent=coin+' · recorded mid $'+fmt((snap.rows[0][0]+snap.rows[0][2])/2)}
 function start(){
  if(closed)return
  const book=new Depth()
  let last=Date.now(),paint=0
  function reset(){
   if(closed)return
   clearInterval(timer)
   if(socket){socket.onclose=null;socket.onmessage=null;socket.close()}
   saved();clearTimeout(retry);retry=setTimeout(start,30000)
  }
  try{socket=new WebSocket('wss://ws-feed.exchange.coinbase.com')}catch{reset();return}
  socket.onopen=()=>socket.send(JSON.stringify({type:'subscribe',product_ids:[product],channels:['level2_batch']}))
  socket.onclose=reset
  socket.onmessage=event=>{
   try{
    const m=JSON.parse(event.data)
    if(m.type==='error')return reset()
    if(m.product_id!==product||!['snapshot','l2update'].includes(m.type))return
    book.apply(m);last=Date.now()
    status.dataset.updates=m.type==='snapshot'?0:Number(status.dataset.updates||0)+1
    if(last-paint<500)return
    paint=last
    const rows=book.top(9)
    show(rows,'live · received '+new Date().toISOString().slice(11,19)+' UTC')
    $('#tick').textContent=coin+' · live mid $'+fmt((rows[0][0]+rows[0][2])/2)
   }catch{reset()}
  }
  timer=setInterval(()=>{if(Date.now()-last>12000)reset()},2000)
 }
 dispose=()=>{closed=true;clearInterval(timer);clearTimeout(retry);socket?.close();$('#tick').textContent='Open Overview for depth'}
 saved();start()
}
function compare(){
 const dates=h.walk[asset].curve.map(r=>r[0]),runs=data.comparison[asset]
 view.innerHTML='<article><div class="row"><h2>Net portfolio value · USD</h2>'+picker('asset','Instrument',h.portfolio.symbols,asset)+'</div>'+
 '<p>Historical simulation · '+dates[0]+' to '+dates.at(-1)+' · $100,000 per strategy · common start</p>'+
 names.map((n,i)=>'<span style="color:'+colors[i]+'">● '+n+' &nbsp;</span>').join('')+plotBox+
 table(['Strategy','Final USD','CAGR %','Sharpe','Sortino','Max DD %','Cost USD'],runs.map((r,i)=>[names[i],fmt(r.nav.at(-1)),...['CAGR %','Sharpe','Sortino','Max DD %'].map(k=>fmt(r.stats[k])),fmt(r.cost)]))+
 '<p>Prior close vs trailing average · walk-forward selects 20, 60, 120 or 200 sessions every 126 sessions using 504 training days. Fees 2 bp, slippage 2 bp, impact 10 bp × √participation. Daily fills capped at 1% of prior dollar volume. No borrowing or interest.</p>'+
 '<a id="csv" download="'+asset+'-nav.csv">Download daily values ↓</a></article>'
 $('#csv').href=URL.createObjectURL(new Blob([['Date,'+names.join(','),...dates.map((d,i)=>[d,...runs.map(r=>r.nav[i])].join(','))].join('\n')],{type:'text/csv'}))
 const url=$('#csv').href;dispose=()=>URL.revokeObjectURL(url)
 $('#asset').onchange=e=>{asset=e.target.value;openTab('Strategies')}
 chart(runs.map(r=>r.nav),dates,i=>names.map((n,j)=>n+' $'+fmt(runs[j].nav[i])).join(' · '))
}
function factors(){
 const f=h.factors,keys=Object.keys(f.results)
 view.innerHTML='<article><div class="row"><h2>Variance attribution</h2>'+picker('portfolio','Portfolio',keys,'Equal weight')+'</div><p>Fama–French five factors + momentum · '+f.start+' to '+f.end+' · '+f.count+' aligned sessions</p><div id="parts"></div></article>'
 function update(){
  const r=f.results[$('#portfolio').value],rows=[...r.loadings,['Residual',null,r['Residual share %']]]
  const max=Math.max(...rows.map(v=>Math.abs(v[2])))
  $('#parts').innerHTML=cards([['Annualized alpha',fmt(r['Alpha %'])+'%'],['R²',fmt(r['R²'],3)],['Residual volatility',fmt(r['Residual vol %'])+'%']])+
   table(['Factor','Loading','Variance share','Magnitude'],rows.map(([name,b,v])=>[name,fmt(b,3),signed(v)+'%','<div class="bar"><div style="width:'+100*Math.abs(v)/max+'%;background:'+(v<0?'#ff869a':colors[0])+'"></div></div>']))+
   '<p>Shares sum to '+fmt(rows.reduce((s,v)=>s+v[2],0))+'% before rounding. Negative contributions reflect offsetting covariance. Equal weight rebalances daily across '+h.portfolio.symbols.join(', ')+'.</p>'
 }
 $('#portfolio').onchange=update;update()
}
function surface(){
 const labels=['Mark IV %','Call delta','Gamma','Vega / vol pt'],cols=[80,85,90,95,100,105,110,115,120]
 view.innerHTML='<article><div class="row"><h2>BTC calls · volatility surface</h2>'+picker('metric','Heatmap measure',labels,labels[0])+'</div><p>Deribit · snapshot '+ex.options.stamp+' · columns show strike / forward. Select a cell to inspect the actual contract.</p><div id="heat"></div><output id="contract"></output><p>Nearest call in each 5% interval. Blank cells have no eligible mark. Color intensity increases with the displayed value. Greeks use Black-76, zero discounting and 08:00 UTC expiry, per BTC in USD terms. These are modeled sensitivities, not exchange quotes.</p></article>'
 function draw(){
  const idx=3+$('#metric').selectedIndex,grid=data.surface,dates=Object.keys(grid).sort()
  const max=Math.max(...Object.values(grid).flatMap(row=>Object.values(row).map(v=>v[idx])))
  const cells=[]
  $('#heat').innerHTML=table(['Expiry',...cols.map(k=>k+'%')],dates.map(date=>[date,...cols.map(k=>{
   const r=grid[date][k];if(!r)return '—'
   cells.push([date,r])
   return '<button data-i="'+(cells.length-1)+'" aria-label="'+date+' '+k+'% '+labels[idx-3]+' '+r[idx]+'" style="background:rgba(13,132,136,'+(.1+.88*r[idx]/max)+')">'+fmt(r[idx],idx===5?7:idx===4?3:2)+'</button>'
  })]))
  function inspect(i){
   const [d,r]=cells[i]
   $('#contract').textContent=d+' · Strike $'+fmt(r[1])+' · Forward $'+fmt(r[2])+' · IV '+fmt(r[3])+'% · Δ '+fmt(r[4],4)+' · Γ '+fmt(r[5],8)+' · Vega $'+fmt(r[6])
  }
  document.querySelectorAll('#heat button').forEach(b=>b.onclick=b.onfocus=()=>inspect(+b.dataset.i))
  inspect(0)
 }
 $('#metric').onchange=draw;draw()
}
function rates(){
 const keys=Object.keys(years).sort(),terms=['1Y','2Y','3Y','5Y','7Y','10Y','20Y','30Y']
 view.innerHTML='<article><div class="row"><h2>Treasury par yields · %</h2><div class="group">'+picker('prior','Base year',keys,keys[0])+picker('latest','Comparison year',keys,keys.at(-1))+'</div></div><p>US Treasury · last complete observation available per year · evenly spaced tenors</p>'+plotBox+'<div id="diff"></div></article>'
 function draw(){
  const [date,a]=years[$('#prior').value],[date2,b]=years[$('#latest').value]
  const diff=b.map((v,i)=>(v-a[i])*100)
  $('#diff').innerHTML=table(['Date',...terms],[[date,...a.map(v=>fmt(v))],[date2,...b.map(v=>fmt(v))],['Change bp',...diff.map(v=>fmt(v,0))]])
  chart([a,b],terms,i=>date+' (mint) '+fmt(a[i])+'% · '+date2+' (blue) '+fmt(b[i])+'% · '+signed(diff[i])+' bp')
 }
 $('#prior').onchange=$('#latest').onchange=draw;draw()
}
function performanceLab(){
 view.innerHTML='<article><div class="row"><h2>Native C++23 · CPU benchmarks</h2>'+picker('task','Workload',['Match pair','Bar replay'],'Match pair')+'</div><p>GitHub Actions · '+data.built+' · '+data.platform+' · '+data.compiler+'</p><div id="bench"></div></article>'
 function draw(){
  const rows=data.bench.filter(b=>b.task===$('#task').value),max=Math.max(...rows.flatMap(b=>b.ns))
  $('#bench').innerHTML=cards(rows.map(r=>[r.threads+' worker'+(r.threads>1?'s':'')+' · tasks / s',fmt(r.rate,0)]).concat([['Throughput ratio',fmt(rows[1].rate/rows[0].rate)+'×']]))+
   table(['Percentile','1 worker · ns','2 workers · ns','2 workers'],['P50','P95','P99','P99.9'].map((p,i)=>[p,rows[0].ns[i],rows[1].ns[i],'<div class="bar"><div style="width:'+100*rows[1].ns[i]/max+'%"></div></div>']))+
   '<p>100,000 timed tasks per run after 4,000 warmups. Match pair = one simulated resting sell plus a crossing buy and fill validation. Bar replay = one recorded SPY or QQQ bar updating volume-weighted typical price and realized variance. Workers own independent state. Shared runner timings include clock overhead and exclude network transport.</p>'
 }
 $('#task').onchange=draw;draw()
}
function architecture(){
 const nodes={
 'Dashboard':'GitHub Pages serves dated feeds and renders calculations. Browser mode keeps user inputs on the device.',
 'FastAPI':'Six opt-in calculators POST to /calculate. Cloud requests time out after 15 seconds and fall back to local calculations.',
 'gRPC':'A Python gRPC service accepts Calculate on loopback. Only FastAPI is publicly exposed.',
 'C++23':'pybind11 exposes the native pricing engine to Python. The browser uses a separate WebAssembly build.',
 'Coinbase':'The browser subscribes to level2_batch for one pair at a time. A fresh snapshot replaces the book on every reconnect.',
 'Depth book':'Absolute sizes update each side. Zero deletes a level. The view shows nine levels and switches to dated data after stale updates.',
 'GitHub Actions':'The scheduled build fetches source snapshots, checks freshness, runs the native benchmark, then tests the site before publishing.',
 'Dated JSON':'Research tables and charts read versioned build outputs. Saved quotes are never labeled live.',
 'Browser worker':'Python runs via Pyodide with C++ WebAssembly pricing. Excel generation runs locally.'}
 const flow=path=>'<div class="flow">'+path.map(k=>'<button>'+k+'</button>').join(' → ')+'</div>'
 view.innerHTML='<article><h2>System architecture</h2><p>Select a component to inspect its role.</p>'+flow(['Dashboard','FastAPI','gRPC','C++23'])+flow(['Coinbase','Depth book'])+flow(['GitHub Actions','Dated JSON'])+flow(['Dashboard','Browser worker'])+
 '<output id="component"></output><div class="group"><a href="guide.html">Methods ↗</a><a href="https://quantdeskcpp23-production.up.railway.app/docs">REST API ↗</a><a href="https://github.com/1360847629/QuantDesk_CPP23/blob/main/docs/workstation.md">Reproduction guide ↗</a></div></article>'
 const buttons=document.querySelectorAll('.flow button')
 buttons.forEach(b=>b.onclick=()=>{buttons.forEach(x=>x.setAttribute('aria-pressed',x===b));$('#component').textContent=nodes[b.textContent]})
 buttons[0].click()
}
function monitoring(){
 const age=Math.max(0,(Date.now()-Date.parse(data.built))/3600000)
 const controller=new AbortController()
 let timeout
 view.innerHTML='<article><h2>System monitoring</h2><p>Public build · '+data.built+' · '+data.platform+'</p>'+
 cards([['Snapshot age',fmt(age,1)+' h'],['Build freshness',age<=36?'Current':'Overdue',age<=36?'up':'down']])+
 '<h2>Native C++23 · build benchmark</h2>'+
 table(['Workload','Workers','Tasks / second','p50 ns','p99 ns'],data.bench.map(b=>[b.task,b.threads,fmt(b.rate,0),fmt(b.ns[0],0),fmt(b.ns[2],0)]))+
 '<p>Build machine throughput. Market timestamps and local execution speeds vary.</p></article>'+
 '<article><div class="row"><h2>Pricing API · browser to Railway</h2><button id="probe">Check health</button></div><p id="result" role="status">No sample yet. Run a check to measure response time.</p><div id="samples"></div><p>Manual samples in this tab only. Success rate includes network errors and cold starts. Continuous uptime is unmeasured.</p></article><article id="handoff"></article>'
 showMetrics($('#handoff'),'handoff.json',r=>'<h2>C++23 · thread handoff</h2>'+cards([['Events',fmt(r.events,0)],['Events / s',fmt(r.per_second,0)],['p50 · ns',fmt(r.p50_ns,0)],['p99 · ns',fmt(r.p99_ns,0)]])+'<p>Single producer, single consumer · 256 reusable slots · includes time waiting in the queue. Measured during the build.</p>')
 const button=$('#probe'),result=$('#result'),samples=$('#samples')
 let total=0,passed=0
 button.onclick=async()=>{
  button.disabled=true
  result.textContent='Checking pricing API…'
  const start=performance.now(),probe=new AbortController()
  controller.signal.onabort=()=>probe.abort()
  timeout=setTimeout(()=>probe.abort(),15000)
  let ok=false
  try{
   const r=await fetch('https://quantdeskcpp23-production.up.railway.app/api/health',{cache:'no-store',credentials:'omit',signal:probe.signal})
   ok=r.ok&&(await r.json()).status==='ok'
  }catch{}finally{clearTimeout(timeout)}
  if(controller.signal.aborted)return
  total++;passed+=Number(ok)
  result.textContent=(ok?'Healthy':'Unavailable from this browser')+' · '+new Date().toISOString()
  samples.innerHTML=cards([['Elapsed',fmt(performance.now()-start,0)+' ms'],['Successful checks',passed+' / '+total],['Sample success',fmt(passed/total*100,1)+'%']])
  button.disabled=false
 }
 dispose=()=>{clearTimeout(timeout);controller.abort()}
}
function watchlist(){
 const {symbols,rows}=data.sample
 const z=values=>{
  const base=values.slice(-21,-1),avg=base.reduce((a,b)=>a+b,0)/base.length
  const sd=Math.sqrt(base.reduce((a,b)=>a+(b-avg)**2,0)/(base.length-1))
  return sd?(values.at(-1)-avg)/sd:0
 }
 const spread=z(rows.map(r=>Math.log(r[1+symbols.indexOf('SPY')]/r[1+symbols.indexOf('QQQ')])))
 const rowsOut=symbols.map((k,j)=>{
  const values=rows.map(r=>r[j+1]),last=values.at(-1)
  const trend=100*(last/values.at(-21)-1),score=z(values)
  return ['<button data-symbol="'+k+'">'+k+'</button>',fmt(last),signed(100*(last/values.at(-2)-1))+'%',signed(trend)+'%',trend>0?'Long':'Flat',signed(score),score<-1?'Long':score>1?'Exit':'Hold']
 })
 view.innerHTML='<article><div class="row"><h2>US stocks & ETFs</h2><small>HISTORICAL · '+rows.at(-1)[0]+'</small></div>'+
 '<p>Yahoo Finance adjusted closes · USD · select a ticker to inspect its candles</p>'+
 table(['Ticker','Adjusted close','1 day','20 sessions','Momentum','Z-score','Reversion'],rowsOut)+
 '<p>Momentum is long above the close 20 sessions ago. Reversion compares the latest close with the preceding 20 sessions and uses ±1 standard deviation.</p></article>'+
 '<article><h2>Relative value · SPY / QQQ</h2>'+
 cards([['Log ratio Z-score',signed(spread)],['Signal',spread>1?'Favor QQQ':spread<-1?'Favor SPY':'Neutral']])+
 '<p>Signals use the latest common session. The pair rule favors the relatively weaker leg beyond ±1. No orders are sent.</p>'+
 '<div class="group"><a href="#Portfolio">Model portfolio →</a><a href="#Trading">Paper order demo →</a></div></article>'
 view.querySelectorAll('[data-symbol]').forEach(b=>b.onclick=()=>{asset=b.dataset.symbol;location.hash='Overview'})
}
let modelDays=252
function portfolioView(){
 const {symbols,rows}=data.sample,subset=rows.slice(-modelDays-1)
 const nav=[100000],returns=[],dd=[0]
 let peak=nav[0]
 for(let i=1;i<subset.length;i++){
  const ret=symbols.reduce((v,k,j)=>v+subset[i][j+1]/subset[i-1][j+1]-1,0)/symbols.length
  returns.push(ret)
  nav.push(nav.at(-1)*(1+ret))
  peak=Math.max(peak,nav.at(-1))
  dd.push(100*(nav.at(-1)/peak-1))
 }
 const avg=returns.reduce((a,b)=>a+b,0)/returns.length
 const sd=Math.sqrt(returns.reduce((s,x)=>s+(x-avg)**2,0)/(returns.length-1))
 const tail=returns.slice().sort((a,b)=>a-b).slice(0,Math.ceil(.05*returns.length))
 const labels=subset.map(r=>r[0])
 view.innerHTML='<article><div class="row"><h2>Model portfolio · historical simulation</h2>'+picker('windowDays','Trading sessions',[63,126,252],modelDays)+'</div>'+
 '<p>'+symbols.join(' · ')+' · equal weights reset daily · $100,000 hypothetical initial capital · '+labels[0]+' to '+labels.at(-1)+'</p>'+
 cards([['Model value','$'+fmt(nav.at(-1))],['Return',signed(nav.at(-1)/1000-100)+'%'],['Sharpe',sd?fmt(avg*Math.sqrt(252)/sd):'—'],['Max drawdown',fmt(Math.min(...dd))+'%']])+plotBox+'</article>'+
 '<article><h2>Portfolio risk</h2>'+cards([['Annual volatility',fmt(sd*Math.sqrt(252)*100)+'%'],['95% daily VaR',fmt(-100*tail.at(-1))+'%'],['95% daily CVaR',fmt(-100*tail.reduce((a,b)=>a+b,0)/tail.length)+'%'],['All assets −10%','−$'+fmt(nav.at(-1)*.1)]])+
 '<p>Historical losses use the worst rounded-up 5% of sessions. Sharpe assumes a zero risk-free rate. Gross returns exclude fees, slippage and taxes. Fixed universe.</p>'+
 '<div class="group"><a href="#Watchlist">View signals →</a><small>252-SESSION REPORTS</small><a download href="feeds/portfolio.xlsx">Excel ↓</a><a download href="feeds/portfolio.pdf">PDF ↓</a></div></article>'
 chart([nav],labels,i=>'Model $'+fmt(nav[i])+' · Drawdown '+fmt(dd[i])+'%')
 $('#windowDays').onchange=e=>{modelDays=Number(e.target.value);openTab('Portfolio')}
}
// Public, read-only Railway snapshots. The direct Coinbase depth book is independent.
function liveMarkets(){
 const url='https://quantdeskcpp23-production.up.railway.app/api/crypto/status'
 const symbols=['BTC-USD','ETH-USD'],key='quantdesk.crypto.samples.v1'
 let rows=[],cache='Saved on this device',timer,controller,last,failed=false,attempt=0
 const price=v=>Number.isFinite(v)&&v>0&&v<1e12
 try{
  const saved=JSON.parse(localStorage.getItem(key)||'[]')
  rows=saved.filter(r=>Array.isArray(r)&&r.length===3&&Number.isSafeInteger(r[0])&&r[0]>0&&r[0]<=Date.now()&&r.slice(1).every(price)).slice(-288)
 }catch{cache='Session only'}
 view.innerHTML=`<article><div class="row"><h2>Coinbase · Last trades</h2><span id="connection" role="status">Connecting…</span></div>
 <p>USD · Railway snapshots every 10 seconds while visible. Prices are last trades, not executable quotes.</p>
 <div id="liveQuotes"></div><div id="telemetry"></div><p id="checked"></p></article>
 <article><h2>Crypto exposure · hypothetical holdings</h2>
 <div class="group" id="holdings"><label>BTC <input type="number" min="0" max="1000000" step="any" value="0.1"></label>
 <label>ETH <input type="number" min="0" max="1000000" step="any" value="1"></label></div>
 <div id="marks"></div><p>Long only · simultaneous price shocks · no fees or account connection.</p></article>
 <article><div class="row"><h2>Local price history</h2><button id="sampleExport">Export CSV</button></div>
 <p id="retention"></p><div id="recent"></div></article>`
 function historyPanel(){
  $('#retention').textContent=cache+' · '+rows.length+' / 288 samples · first fresh pair per five-minute interval while open. Gaps are not filled.'
  $('#recent').innerHTML=rows.length?table(['Sample time (UTC)',...symbols],rows.slice(-6).reverse().map(([t,b,e])=>[new Date(t).toISOString().slice(0,19).replace('T',' '),fmt(b),fmt(e)])):''
  $('#sampleExport').disabled=!rows.length
 }
 historyPanel()
 $('#sampleExport').onclick=()=>{
  const a=document.createElement('a')
  const csv=['sample_utc,BTC-USD,ETH-USD',...rows.map(([t,b,e])=>[new Date(t).toISOString(),b,e].join(','))]
  a.href=URL.createObjectURL(new Blob([csv.join('\n')],{type:'text/csv'}))
  a.download='quantdesk-crypto.csv'
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),1000)
 }
 function render(){
  const now=Date.now(),since=last?(now-last.time)/1000:Infinity
  const online=!failed&&last&&since>=0&&since<25
  const status=$('#connection')
  status.textContent=document.hidden?'Paused':!online?(failed?'API unreachable · retrying':last?'Refresh overdue':'Connecting…'):
   last.connected?'API online · feed connected':'API online · feed reconnecting'
  status.className=online&&last.connected?'up':'down'
  let fresh=Boolean(online&&last.connected&&!document.hidden)
  const lines=symbols.map(s=>{
   const q=last?.products[s],stamp=q?.exchange_time_unix
   const age=stamp?now/1000-stamp:null
   const valid=fresh&&q?.status==='fresh'&&age!==null&&age>=-2&&age<=30&&q.received_seconds_ago+since<=30
   return [s,q?.last_price_usd?'$'+fmt(q.last_price_usd):'—',valid?'Fresh':q?.last_price_usd?'Stale / unverified':'Waiting',
    stamp?new Date(stamp*1000).toISOString().slice(11,19):'—',age===null||age< -2?'—':fmt(Math.max(0,age),1)+' s']
  })
  fresh=lines.every(r=>r[2]==='Fresh')
  $('#liveQuotes').innerHTML=table(['Product','Last','Status','Trade UTC','Trade age'],lines)
  const qty=Array.from(document.querySelectorAll('#holdings input'),i=>i.valueAsNumber)
  const marks=$('#marks')
  if(!fresh){marks.textContent='Valuation paused until both trade prices are fresh.';return}
  if(!qty.every(v=>Number.isFinite(v)&&v>=0&&v<=1e6)){marks.textContent='Enter quantities from 0 to 1,000,000.';return}
  const prices=symbols.map(s=>last.products[s].last_price_usd)
  const btc=qty[0]*prices[0],total=btc+qty[1]*prices[1]
  marks.innerHTML=cards([['Gross USD','$'+fmt(total)],['BTC weight',total?fmt(100*btc/total)+'%':'—'],['−5% shock P&L','−$'+fmt(.05*total),'down'],['−10% shock P&L','−$'+fmt(.1*total),'down']])
  if(!rows.length||Math.floor(last.time/300000)>Math.floor(rows.at(-1)[0]/300000)){
   rows=[...rows.slice(-287),[last.time,...prices]]
   try{localStorage.setItem(key,JSON.stringify(rows))}catch{cache='Session only'}
   historyPanel()
  }
 }
 $('#holdings').oninput=render
 async function poll(){
  const token=++attempt
  clearTimeout(timer)
  controller?.abort()
  render()
  if(document.hidden)return
  const req=controller=new AbortController(),start=performance.now()
  const limit=setTimeout(()=>req.abort(),10000)
  try{
   const response=await fetch(url,{signal:req.signal,credentials:'omit',cache:'no-store'})
   if(!response.ok)throw Error()
   const d=await response.json()
   if(token!==attempt)return
   if(typeof d.connected!=='boolean'||![d.events,d.failures,d.uptime_seconds].every(v=>Number.isSafeInteger(v)&&v>=0))throw Error()
   for(const s of symbols){
    const q=d.products[s]
    if(q.status==='waiting'){d.products[s]={status:'waiting'};continue}
    if(!price(q.last_price_usd)||!Number.isFinite(q.received_seconds_ago)||q.received_seconds_ago<0||
      !(q.exchange_time_unix===null||price(q.exchange_time_unix)))throw Error()
   }
   last={...d,time:Date.now()}
   failed=false
   const mins=Math.floor(d.uptime_seconds/60)
   $('#telemetry').innerHTML=cards([['Process uptime',Math.floor(mins/60)+'h '+mins%60+'m'],['Events',fmt(d.events,0)],['Feed failures',fmt(d.failures,0)],['API round trip',Math.round(performance.now()-start)+' ms']])
   $('#checked').textContent='Last response · '+new Date(last.time).toISOString()+' · Counters reset on server restart.'
  }catch{if(token===attempt)failed=true}
  finally{
   clearTimeout(limit)
   if(token===attempt){render();timer=setTimeout(poll,failed?30000:10000)}
  }
 }
 document.addEventListener('visibilitychange',poll)
 const clock=setInterval(()=>{if(!document.hidden)render()},1000)
 dispose=()=>{attempt++;clearTimeout(timer);clearInterval(clock);controller?.abort();document.removeEventListener('visibilitychange',poll)}
 poll()
}

const tabs={'Overview':overview,'Live':liveMarkets,'Watchlist':watchlist,'Portfolio':portfolioView,'Trading':paper,'Execution':executionLab,'Forecast':outlook,'Experiments':experiments,'Strategies':compare,'Factors':factors,'Volatility':surface,'Treasuries':rates,'Performance':performanceLab,'Monitoring':monitoring,'Architecture':architecture}
function openTab(name){
 dispose();dispose=redraw=()=>{}
 document.querySelectorAll('#tabs button').forEach(b=>b.setAttribute('aria-pressed',b.textContent===name))
 tabs[name]()
}
async function init(){
 const sources=['feeds/desk.json','feeds/history.json','feeds/exchange.json','api/model-data.json']
 const [d,history,exchange,model]=await Promise.all(sources.map(async url=>{
  const r=await fetch(url,{cache:'no-store'})
  if(!r.ok)throw Error(url)
  return r.json()
 }))
 data=d;h=history;ex=exchange;years=model.years;daily=model.bars
 const stale=Date.now()-Date.parse(data.built)>36*3600000
 $('#stamp').textContent=(stale?'Refresh overdue · ':'Build · ')+data.built
 $('#tape').innerHTML=h.portfolio.symbols.map(symbol=>{
  const bars=d.bars[symbol],last=bars.at(-1),move=100*(last[4]/bars.at(-2)[4]-1)
  return '<div><b>'+symbol+' · '+last[0]+'</b>$'+fmt(last[4])+' <span class="'+(move>=0?'up':'down')+'">'+signed(move)+'%</span></div>'
 }).join('')+'<div><b>COINBASE</b><span id="tick">Open Overview for depth</span></div>'
 for(const name in tabs){
  const btn=document.createElement('button')
  btn.textContent=name;btn.onclick=()=>{location.hash=name}
  $('#tabs').append(btn)
 }
 const route=()=>openTab(Object.hasOwn(tabs,location.hash.slice(1))?location.hash.slice(1):'Overview')
 window.addEventListener('hashchange',route)
 window.addEventListener('pagehide',()=>dispose())
 window.addEventListener('pageshow',e=>{if(e.persisted)route()})
 route()
}
init().catch(e=>{console.error(e);$('#stamp').textContent='Dashboard unavailable · reload or use Markets & risk'})

