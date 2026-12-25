'use strict'
let daily,streaming=false
async function experiments(){
 view.innerHTML='<article id="runs">Loading experiments…</article>'
 const box=$('#runs')
 try{
  const d=await (await fetch('feeds/experiments.json')).json()
  box.innerHTML='<div class="row"><h2>Strategy selection · historical simulation</h2><a href="feeds/market.duckdb" download>Download DuckDB ↓</a></div>'+
   '<p>'+d.symbols.join(' · ')+' | Adjusted closes · 10 bp per side · next close execution</p>'+
   '<p>Validation from '+d.validationStart+' · held out '+d.start+' to '+d.end+' · ranked by validation return within each strategy</p>'+
   table(['Strategy','Sessions','Validation','Held out','Selection'],d.runs.sort((a,b)=>b.selected-a.selected).map(x=>[x.strategy,x.window,signed(x.validation)+'%',signed(x.holdout)+'%',x.selected?'✓ Selected':'—']))+
   '<p>Ridge forecasts SPY. Relative value trades opposite sides of SPY and QQQ. The factor portfolio holds the strongest volatility-adjusted trend. Returns are cumulative.</p>'+
   '<p>Missing OHLC sessions vs peers since first observation · '+d.missing+' | Dataset SHA-256 · '+d.fingerprint.slice(0,16)+'</p><a href="feeds/experiments.json" download>Export run log ↓</a>'
 }catch{box.textContent='Experiment data unavailable'}
}
function paper(){
 const key='qd.paper.v1.'+(streaming?'stream':'snapshot'),symbols=['BTC','ETH']
 let saved=localStorage.getItem(key),engine=new Paper(crypto.randomUUID(),JSON.parse(saved)),s=engine.s
 let privateView=true,socket,timer,closed=false,replace=null,last={},books={},paint=0
 const minutes={BTC:[],ETH:[]}
 const usd=n=>'$'+fmt(n/100),units=n=>fmt(n/1e6,6)
 const dates=Object.keys(daily['BTC-USD']).filter(t=>daily['ETH-USD'][t]).sort((a,b)=>Number(a)-Number(b))
 const returns=dates.slice(1).map((t,i)=>symbols.map(k=>daily[k+'-USD'][t][1]/daily[k+'-USD'][dates[i]][1]-1))
 view.innerHTML='<div class="row"><h2>Demo paper account · USD</h2><div class="group">'+picker('mode','Market source',['Snapshot replay','Live feed'],streaming?'Live feed':'Snapshot replay')+
 '<button id="pause" class="down"></button><button id="privacy">Show account details</button><button hidden id="save">Export journal ↓</button></div></div>'+
 '<p>Simulated orders stay in this browser profile. Anyone sharing it can see this demo history. · Separate accounts · Long only · 10 bp fee · $50k per asset · $2k daily stop · Orders process only while this tab is active.</p>'+
 '<div id="balances"></div><div class="grid"><article><h2>Watchlist · Coinbase USD</h2><div id="watch"></div><div class="row"><h2>Order ticket</h2>'+picker('pair','Product',symbols,coin)+'</div>'+
 '<form id="ticket" class="group">'+picker('side','Side',['Buy','Sell'],'Buy')+picker('type','Order type',['Market','Limit'],'Market')+
 '<label>Units <input id="qty" type="number" required min="0.000001" step="0.000001" value="0.01"></label><label>Limit USD <input disabled id="price" min="0.01" step="0.01" type="number" required></label>'+
 '<button id="send">Submit paper order</button><button id="clear" type="button" hidden>Discard edit</button></form><output id="notice" role="status"></output>'+
 '<p>Markets sweep visible liquidity and expire. Limits fill when marketable. Amending replaces the remaining quantity and resets priority.</p></article>'+
 '<article><h2 id="depthTitle"></h2><div id="levels"></div></article></div><article id="intraday" hidden></article><article id="risk"></article><article id="open"></article><article id="history"></article>'
 function stop(){
  closed=true;clearInterval(timer);socket?.close()
 }
 dispose=stop
 function commit(){
  if(closed)return
  try{
   if(localStorage.getItem(key)!==saved)throw Error()
   const next=JSON.stringify(s)
   localStorage.setItem(key,next);saved=next
  }catch{
   stop();view.innerHTML='<article>Account changed elsewhere or storage unavailable. Reload before continuing. Unsaved actions discarded.</article>'
  }
 }
 function render(){
  if(closed)return
  const candles=minutes[coin],panel=$('#intraday')
  panel.hidden=!candles.length
  if(candles.length){
   if(!panel.childElementCount)panel.innerHTML='<h2></h2>'+plotBox
   panel.firstChild.textContent=coin+' · 1 min midpoint candles · UTC · bars count sampled quotes'
   const bars=candles.slice(-60)
   chart([],bars.map(b=>b[0].slice(11)),i=>['O','H','L','C','Samples'].map((label,j)=>label+' '+fmt(bars[i][j+1])).join('  '),bars)
  }
  const nav=engine.equity(),gross=nav-s.cash,day=nav-s.opening
  $('#pause').textContent=s.halt?'Resume':'Halt & cancel all'
  $('#pause').disabled=!!s.loss
  $('#send').disabled=s.halt||!engine.books[coin]
  $('#save').hidden=privateView
  $('#privacy').textContent=privateView?'Show account details':'Hide account details'
  $('#balances').innerHTML=privateView?'<p>Balances, P&amp;L and trading history are hidden on this screen.</p>':cards([['Equity',usd(nav)],['Cash',usd(s.cash)],['Buying power',usd(engine.available())],['Today UTC',usd(day)],['Total P&L',usd(nav-1e7)]])
  $('#watch').innerHTML=table(['Pair','Bid','Ask','Source / UTC'],symbols.map(k=>{
   const book=engine.books[k],r=book?.rows[0]
   return [k,r?usd(r[0]):'—',r?usd(r[2]):'—',book?.source||'Offline · last marks']
  }))
  $('#depthTitle').textContent=coin+' · Level 2 · remaining paper liquidity'
  $('#levels').innerHTML=table(['Bid qty','Bid','Ask','Ask qty'],(engine.books[coin]?.rows||[]).slice(0,6).map(([p,q,a,u])=>[units(q),usd(p),usd(a),units(u)]))
  const exposure=symbols.map(k=>Math.round((s.positions[k]?.qty||0)*(s.marks[k]||0)/1e6))
  const losses=returns.map(r=>-r.reduce((a,x,i)=>a+x*exposure[i],0)).sort((a,b)=>b-a)
  const tail=losses.slice(0,Math.ceil(losses.length*.05))
  $('#open').innerHTML='<h2>Open orders</h2>'+table(['ID','Pair','Side','Remaining','Limit','Status','Actions'],engine.active().map(o=>[o.id.slice(0,8),o.symbol,o.buy?'Buy':'Sell',units(o.left),usd(o.limit),o.status,'<button data-edit="'+s.orders.indexOf(o)+'">Edit</button> <button data-cancel="'+s.orders.indexOf(o)+'">Cancel</button>']))
  for(const id of ['#history','#risk']){
   $(id).hidden=privateView
   if(privateView)$(id).replaceChildren()
  }
  if(privateView)return
  $('#risk').innerHTML='<div class="row"><h2>Positions & risk</h2><b class="down">'+(s.loss?'Daily stop reached':s.halt?'Suspended':day<=-150000?'Approaching daily loss limit':Math.max(...exposure)>=4500000?'Position near or above cap':'')+'</b></div>'+
   table(['Asset','Units','Mark','Exposure','% NAV','Realized','Unrealized','P&L contribution'],symbols.map((k,i)=>{
    const p=s.positions[k]||{qty:0,basis:0,realized:0},u=exposure[i]-p.basis
    return [k,units(p.qty),usd(s.marks[k]),usd(exposure[i]),fmt(100*exposure[i]/nav)+'%',usd(p.realized),usd(u),usd(u+p.realized)]
   }))+cards([['Gross = net',usd(gross)],['Crypto / NAV',fmt(gross/nav*100)+'%'],['95% VaR',usd(tail.at(-1))],['95% CVaR',usd(tail.reduce((a,x)=>a+x,0)/tail.length)],['Both −20%',usd(-gross*.2)],['BTC −10%, ETH −25%',usd(-exposure[0]*.1-exposure[1]*.25)]])+
   '<p>One-day historical loss · '+losses.length+' aligned returns · current quantities · stress values show hypothetical P&L</p>'
  $('#history').innerHTML='<h2>Activity · last 40 events</h2>'+table(['UTC','ID','Event','Pair','Units','Price','Cash'],s.events.slice(-40).reverse().map(e=>[new Date(e.at).toISOString(),e.id?.slice(0,8)||'—',e.kind,e.symbol||'—',units(e.q??e.qty??e.remaining),e.price||e.limit?usd(e.price||e.limit):'—',usd(e.cash)]))
 }
 function clearEdit(){replace=null;$('#clear').hidden=true;$('#send').textContent='Submit paper order'}
 $('#privacy').onclick=()=>{privateView=!privateView;render()}
 $('#clear').onclick=clearEdit
 $('#mode').onchange=e=>{streaming=e.target.selectedIndex===1;openTab('Trading')}
 $('#pair').onchange=e=>{coin=e.target.value;clearEdit();render()}
 $('#type').onchange=()=>$('#price').disabled=$('#type').value==='Market'
 $('#pause').onclick=()=>{engine.pause(!s.halt);commit();render()}
 $('#open').onclick=e=>{
  const d=e.target.dataset,o=s.orders[d.edit??d.cancel]
  if(!o)return
  if(d.cancel!=null){engine.cancel(o.id);commit();clearEdit()}
  else{
   replace=o.id;coin=$('#pair').value=o.symbol;$('#side').value=o.buy?'Buy':'Sell'
   $('#type').value='Limit';$('#price').disabled=false;$('#price').value=o.limit/100
   $('#qty').value=o.left/1e6;$('#clear').hidden=false;$('#send').textContent='Replace order';$('#qty').focus()
  }
  render()
 }
 $('#ticket').onsubmit=e=>{
  e.preventDefault()
  if(streaming&&!(Date.now()-last[coin]<5000))return
  const result=engine.submit(crypto.randomUUID(),coin,$('#side').value==='Buy',Math.round(+$('#qty').value*1e6),$('#price').disabled?0:Math.round(+$('#price').value*100),replace)
  $('#notice').textContent=result;clearEdit();commit();render()
 }
 $('#save').onclick=()=>{
  if(privateView)return
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob([saved],{type:'application/json'}));a.download='journal.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)
 }
 if(!streaming){
  for(const k of symbols){
   const snap=ex[k+'book']
   if(s.snapshot?.[k]?.source===snap.stamp)engine.books[k]=s.snapshot[k]
   else engine.quote(k,snap.rows,snap.stamp)
  }
  s.snapshot=engine.books;engine.guard();commit();render()
  timer=setInterval(()=>{if(s.day!==new Date().toISOString().slice(0,10)){engine.guard();commit();render()}},1000)
  return
 }
 function start(){
  books={BTC:new Depth(),ETH:new Depth()}
  socket=new WebSocket('wss://ws-feed.exchange.coinbase.com')
  socket.onopen=()=>socket.send(JSON.stringify({type:'subscribe',product_ids:symbols.map(k=>k+'-USD'),channels:['level2_batch']}))
  socket.onmessage=e=>{
   if(closed||document.hidden)return
   try{
    const m=JSON.parse(e.data),k=m.product_id?.split('-')[0]
    if(!symbols.includes(k)||!['snapshot','l2update'].includes(m.type))return
    books[k].apply(m)
    if(Date.now()-last[k]<300)return
    last[k]=Date.now()
    const before=s.events.length
    engine.quote(k,books[k].top(20),'Live '+new Date().toISOString().slice(11,19))
    const mid=s.marks[k]/100,t=new Date().toISOString().slice(0,16),series=minutes[k],bar=series.at(-1)
    if(bar?.[0]===t){
     bar[2]=Math.max(bar[2],mid);bar[3]=Math.min(bar[3],mid);bar[4]=mid;bar[5]++
    }else{
     series.push([t,mid,mid,mid,mid,1])
     if(series.length>60)series.shift()
    }
    if(s.events.length!==before)commit()
   }catch{socket.close()}
  }
  socket.onclose=()=>{engine.books={};if(!closed)render()}
 }
 render();start()
 timer=setInterval(()=>{
  if(document.hidden){socket.close();return}
  if(socket.readyState===3&&Date.now()-paint>10000){paint=Date.now();last={};start()}
  for(const k of symbols)if(Date.now()-last[k]>5000&&engine.books[k])socket.close()
  const count=s.events.length
  engine.guard();if(count!==s.events.length)commit();render()
 },500)
}
